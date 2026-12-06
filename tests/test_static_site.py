"""Tests for the public (static) version of the dashboard."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from etl.accounting import run_accounting_validation
from etl.groups import run_groups_pipeline
from etl.ingest import ingest_bronze_layer
from etl.models import build_gold_models
from etl.segments import build_segment_models
from etl.static_site import (
    build_public_site,
    choose_periods,
    find_private_text,
    prior_period,
    static_key,
)
from tests.test_etl_core import _create_synthetic_susep_csvs
from tests.test_market import _add_market_csvs
from tests.test_segments import _add_segment_csvs, _write


def test_static_key_matches_frontend_rule() -> None:
    # Same rule as keyFor() in dashboard/static/static-api.js
    assert static_key("/api/meta") == "meta/index.json.gz"
    assert (
        static_key("/api/overview?period=2025-12&year=2025&basis=gross&group_mode=curated&lob_group=09")
        == "overview/basis-gross__group_mode-curated__lob_group-09__period-2025-12.json.gz"
    )
    assert (
        static_key("/api/overview?period=2026-09&year=2026&basis=net&group_mode=curated&lob_group=DANOS&window=12m")
        == "overview/basis-net__group_mode-curated__lob_group-DANOS__period-2026-09__window-12m.json.gz"
    )
    # empty values are dropped and parameter order does not matter
    assert static_key("/api/entity?basis=net&period=2026-09&coenti=05886&year=2026&lob_group=") == static_key(
        "/api/entity?coenti=05886&period=2026-09&basis=net"
    )
    # without a period, the year is part of the name
    assert static_key("/api/validations?year=2025") == "validations/year-2025.json.gz"


def test_choose_periods_all_2026_all_2025_and_prior_decembers() -> None:
    periods_2026 = [f"2026-{m:02d}" for m in range(9, 0, -1)]
    periods_2025 = [f"2025-{m:02d}" for m in range(12, 0, -1)]
    older = [
        f"{yr}-{m:02d}"
        for yr in range(2024, 2018, -1)
        for m in range(12, 0, -1)
    ]
    refs = [{"period_id": p} for p in [*periods_2026, *periods_2025, *older]]

    chosen = choose_periods(refs)  # default decembers=5 before 2025
    assert len(chosen) == 26
    assert chosen == [
        *periods_2026,
        *periods_2025,
        "2024-12",
        "2023-12",
        "2022-12",
        "2021-12",
        "2020-12",
    ]

    # Priors that are not themselves in `chosen`: 2024-01..2024-11 and 2019-12
    known = {r["period_id"] for r in refs}
    priors = [prior_period(p) for p in chosen if prior_period(p) in known and prior_period(p) not in chosen]
    assert sorted(priors) == ["2019-12", *(f"2024-{m:02d}" for m in range(1, 12))]

    # Fewer Decembers via argument, and automatic inclusion of future 2026 months up to 2026-12
    refs_with_dec_2026 = [{"period_id": "2026-12"}, {"period_id": "2026-11"}, {"period_id": "2026-10"}, *refs]
    chosen_2 = choose_periods(refs_with_dec_2026, decembers=2)
    assert len(chosen_2) == 12 + 12 + 2
    assert chosen_2[:3] == ["2026-12", "2026-11", "2026-10"]
    assert chosen_2[-2:] == ["2024-12", "2023-12"]


def test_privacy_scan_catches_personal_text() -> None:
    assert find_private_text("Contato: alguem@exemplo.com") == ["e-mail"]
    assert "caminho do computador" in find_private_text(r"C:\Users\fulano\pasta")
    assert find_private_text("ZURICH MINAS BRASIL SEGUROS S.A. · prêmio R$ 1,2 bi") == []


def test_build_public_site_zero_validation_and_3_windows_entities(tmp_path: Path) -> None:
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    _add_segment_csvs(extract_dir)
    _add_market_csvs(extract_dir)
    _write(
        extract_dir / "ses_uf2.csv",
        "coenti;damesano;ramos;uf;premio_dir;premio_ret;sin_dir",
        [
            "00001;202412;0531;SP;500,00;400,00;200,00",
            "00001;202601;0531;SP;600,00;500,00;250,00",
            "00001;202602;0531;SP;800,00;700,00;300,00",
        ],
    )
    _write(
        extract_dir / "ses_pgbl_uf.csv",
        "coenti;damesano;uf;contrib",
        ["00001;202602;SP;30,00"],
    )
    _write(
        extract_dir / "ses_prev_uf.csv",
        "coenti;damesano;uf;contrib",
        ["00002;202602;RJ;20,00"],
    )
    _write(
        extract_dir / "ses_cap_uf.csv",
        "coenti;damesano;uf;premio;resgate;sorteio",
        ["00009;202602;SP;200,00;0;0"],
    )

    db_path = tmp_path / "warehouse" / "test.duckdb"
    parquet_dir = tmp_path / "warehouse" / "parquet"
    ingest_bronze_layer(extract_dir=extract_dir, db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)
    build_gold_models(db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)
    run_groups_pipeline(
        db_path,
        audit_csv_path=tmp_path / "groups_audit.csv",
        cache_path=tmp_path / "cnpj_cache.json",
        enrich_cnpj=False,
    )
    run_accounting_validation(db_path)

    site_dir = tmp_path / "site_out"
    report = build_public_site(
        output_dir=site_dir,
        db_path=db_path,
        periods=["2026-02", "2025-12"],
        include_entities=True,
        log=lambda _: None,
    )

    assert report.periods == ["2026-02", "2025-12"]
    assert report.missing == []
    assert report.files > 0

    data_dir = site_dir / "data"
    # Strictly ZERO validation or audit directories or files in the public build
    forbidden = {"validations", "audit_dfs", "groups_audit", "notes"}
    subdirs = {p.name for p in data_dir.iterdir() if p.is_dir()}
    assert forbidden.isdisjoint(subdirs)
    for gz in data_dir.rglob("*.json.gz"):
        rel = gz.relative_to(data_dir).as_posix()
        assert not any(rel.startswith(f"{bad}/") for bad in forbidden), f"Unexpected public file: {rel}"

    # DANOS and PESSOAS cuts saved across all 3 windows (ytd, month, 12m)
    for lob in ("DANOS", "PESSOAS"):
        for win in ("", "month", "12m"):
            key = static_key(
                f"/api/overview?period=2026-02&year=2026&basis=gross&group_mode=curated&lob_group={lob}"
                + (f"&window={win}" if win else "")
            )
            assert (data_dir / key).exists(), f"Missing {key}"

    # 2026-02 entities have all 3 windows ("", "month", "12m"); 2024-12 entities have only YTD ("")
    for win in ("", "month", "12m"):
        key_2026 = static_key(
            f"/api/entity?coenti=00001&year=2026&period=2026-02&basis=gross"
            + (f"&window={win}" if win else "")
        )
        assert (data_dir / key_2026).exists(), f"Missing 2026 entity window file: {key_2026}"

    # 2025 inteiro também tem as 3 janelas (Mês, Acumulado no ano e Últimos 12 meses)
    assert (
        data_dir / static_key("/api/entity?coenti=00001&year=2025&period=2025-12&basis=gross&window=month")
    ).exists()

    # Decompress meta and check public_build
    meta_payload = json.loads(gzip.decompress((data_dir / "meta" / "index.json.gz").read_bytes()).decode("utf-8"))
    assert meta_payload["public_build"]["periods"] == ["2026-02", "2025-12"]

    # Check index.html asset cache version bump and IA_STATIC injection
    index_html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "window.IA_STATIC =" in index_html
    assert "?v=2026-12-06a" in index_html
    assert "?v=2026-12-05j" not in index_html
