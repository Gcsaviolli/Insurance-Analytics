"""Integration, latency, concurrency, and Phase 4 analytical tests for `dashboard/server.py`."""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest

from etl.cli import build_parser
from etl.config import DUCKDB_PATH, PROJECT_ROOT

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.server import _pure_basis_and_bridge, create_server, sanitize_for_json


@pytest.fixture(scope="module")
def live_api(tmp_path_factory: pytest.TempPathFactory):
    """Spin up `InsuranceAnalyticsHTTPServer` on an ephemeral port backed by real DuckDB."""
    assert DUCKDB_PATH.exists(), f"Warehouse missing at {DUCKDB_PATH}"
    static_dir = tmp_path_factory.mktemp("static_test")
    (static_dir / "index.html").write_text(
        "<!doctype html><title>Insurance Analytics</title>",
        encoding="utf-8",
    )
    (static_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    server = create_server(host="127.0.0.1", port=0, db_path=DUCKDB_PATH, static_dir=static_dir)
    host, port = server.server_address[:2]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _get_json(base_url: str, path: str) -> tuple[int, dict[str, Any], float, Any]:
    t0 = time.perf_counter()
    req = urllib.request.Request(f"{base_url}{path}", method="GET")
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw = resp.read().decode("utf-8")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        headers = {k.lower(): v for k, v in resp.headers.items()}
        parsed = json.loads(
            raw,
            parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"Forbidden JSON token: {c}")),
        )
        return resp.status, headers, elapsed_ms, parsed


def test_sanitize_for_json_handles_decimals_and_non_finite() -> None:
    payload = {
        "dec": Decimal("1234.56"),
        "dec_nan": Decimal("NaN"),
        "nan": float("nan"),
        "pos_inf": float("inf"),
        "neg_inf": float("-inf"),
        "dt": datetime(2026, 9, 30, 12, 0, 0),
        "d": date(2026, 9, 30),
        "nested": [Decimal("1.0"), float("nan")],
    }
    cleaned = sanitize_for_json(payload)
    encoded = json.dumps(cleaned, allow_nan=False)
    decoded = json.loads(encoded)
    assert decoded["dec"] == 1234.56
    assert decoded["dec_nan"] is None
    assert decoded["nan"] is None
    assert decoded["pos_inf"] is None
    assert decoded["neg_inf"] is None
    assert decoded["d"] == "2026-09-30"
    assert decoded["nested"] == [1.0, None]


def test_bridge_net_acquisition_follows_reinsurance_commission() -> None:
    """Aquisição retida = bruta - comissão de resseguro, tirada da identidade da margem retida."""
    # Bruto: ganho 1000, sinistros 500, aquisição 200, outras 10 -> margem 290.
    # Resseguro: despesa líquida 100 + comissão 30 (cessão 130), recuperação 80 -> margem retida 270.
    kwargs: dict[str, float] = {
        "gross_issued": 1100.0, "ceded_prem": 150.0, "retained_issued": 950.0,
        "gross_earned": 1000.0, "ceded_earned_exp": 130.0, "net_earned": 870.0,
        "gross_claims": 500.0, "ceded_claims_rec": 80.0, "net_claims": 420.0,
        "commission": 200.0, "gross_other_cap_net": 10.0, "gross_cm": 290.0,
        "reins_impact": -20.0, "net_cm": 270.0,
    }
    gross = _pure_basis_and_bridge(basis="gross", **kwargs)
    net = _pure_basis_and_bridge(basis="net", **kwargs)
    assert gross["commission_expense"] == pytest.approx(200.0)
    assert net["commission_expense"] == pytest.approx(170.0)
    assert net["reinsurance_bridge"]["reinsurance_commission_recovered"] == pytest.approx(30.0)
    assert net["commercial_expense_ratio_pct"] == pytest.approx(170.0 / 870.0 * 100.0, abs=0.01)
    assert net["combined_ratio_pct"] == pytest.approx((420.0 + 170.0 + 10.0) / 870.0 * 100.0, abs=0.01)
    # Sem comissão (dados antigos), a aquisição retida continua igual à bruta.
    no_comm = {**kwargs, "ceded_earned_exp": 100.0, "net_earned": 900.0}
    assert _pure_basis_and_bridge(basis="net", **no_comm)["commission_expense"] == pytest.approx(200.0)


def test_cli_serve_subcommand_defaults() -> None:
    parser = build_parser()
    args = parser.parse_args(["serve"])
    assert args.command == "serve"
    assert args.host == "127.0.0.1"
    assert args.port == 8795
    assert Path(args.db_path) == DUCKDB_PATH


def test_api_meta_181_periods_and_audit_flags(live_api: str) -> None:
    _get_json(live_api, "/api/meta")
    status, headers, elapsed_ms, data = _get_json(live_api, "/api/meta")

    assert status == 200
    assert headers.get("access-control-allow-origin") == "*"
    assert elapsed_ms < 100.0, f"/api/meta took {elapsed_ms:.2f}ms (>100ms)"

    assert data["default_period"] == "2025-12"
    ref_periods = data["reference_periods"]
    assert len(ref_periods) >= 180
    by_id = {p["period_id"]: p for p in ref_periods}
    assert by_id["2025-12"]["is_df_audit_base"] is True
    assert by_id["2026-06"]["is_df_audit_base"] is True
    assert by_id["2026-09"]["is_df_audit_base"] is False
    assert by_id["2026-05"]["is_df_audit_base"] is False
    assert "months_included" in by_id["2025-12"]

    # Sem macro-ramos e ramos sem prêmio (Saúde, VGBL) nem os de run-off 04 Cascos e 08 Crédito (PR #1 a #3)
    assert len(data["macro_lobs"]) == 15
    assert len(data["ramos"]) == 123
    assert len(data["entities"]) >= 180


def test_api_overview_pure_basis_dre_ladder_and_roi(live_api: str) -> None:
    _get_json(live_api, "/api/overview?period=2025-12&group_mode=curated&basis=gross")
    status, _, ms_gross, ov_gross = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=curated&basis=gross",
    )
    assert status == 200
    assert ms_gross < 100.0

    kg = ov_gross["kpis"]
    assert kg["basis"] == "gross"
    assert kg["dre_scope_applicable"] is True
    assert kg["is_df_audit_base"] is True

    # Pure Gross rule: Gross Contribution Margin = 59.49B (30.67%), Gross Combined = 69.33%
    assert kg["issued_premium"] == pytest.approx(223_547_912_109.15, rel=1e-4)  # com prêmio em capitalização sem VGBL (Nota 2026-12)
    assert kg["contribution_margin"] == pytest.approx(59_490_000_000.0, rel=2e-3)
    assert kg["contribution_margin_pct"] == pytest.approx(30.67, abs=0.05)
    assert kg["combined_ratio_pct"] == pytest.approx(69.33, abs=0.05)
    assert kg["combined_ratio_pct"] + kg["contribution_margin_pct"] == pytest.approx(
        100.0,
        abs=0.05,
    )

    # Individual DRE Ladder & Annualized ROI in KPIs
    # DRE só das companhias do mercado de danos e pessoas (escopo do PR #1, sem EAPC e resseguradores)
    assert kg["dre_technical_result"] == pytest.approx(62_389_289_453.58, rel=2e-3)
    assert kg["dre_operating_result"] == pytest.approx(50_520_621_949.0, rel=2e-3)
    assert kg["dre_net_income"] == pytest.approx(33_877_521_024.32, rel=2e-3)
    assert kg["roi_annualized_pct"] == pytest.approx(30.52, abs=0.1)
    assert "reinsurance_bridge" in kg
    assert "dre_ladder" in kg

    # Pure Net rule: Net Contribution Margin = 48.67B (30.30%), Net Combined = 69.70%.
    # A comissão de resseguro (Quadro 23, conta 11324) entra na cessão desde o PR #1.
    _, _, ms_net_cold, ov_net = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=curated&basis=net",
    )
    assert ms_net_cold < 250.0
    _, _, ms_net_warm, _ = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=curated&basis=net",
    )
    assert ms_net_warm < 100.0

    kn = ov_net["kpis"]
    assert kn["basis"] == "net"
    assert kn["issued_premium"] == pytest.approx(194_335_637_917.55, rel=5e-3)
    assert kn["contribution_margin"] == pytest.approx(48_670_000_000.0, rel=2e-3)
    assert kn["contribution_margin_pct"] == pytest.approx(30.30, abs=0.05)
    assert kn["combined_ratio_pct"] == pytest.approx(69.70, abs=0.05)
    assert kn["loss_ratio_pct"] == pytest.approx(39.39, abs=0.05)

    # Ranking entities & groups carry reinsurance_bridge, dre_ladder, and roi_annualized_pct
    ent0 = ov_gross["ranking_entities"][0]
    grp0 = ov_gross["ranking_groups"][0]
    assert "reinsurance_bridge" in ent0
    assert "roi_annualized_pct" in ent0
    assert "dre_technical_result" in ent0
    assert "reinsurance_bridge" in grp0
    assert grp0["roi_annualized_pct"] is not None

    # LoB filter marks dre_scope_applicable = False
    _, _, _, ov_lob = _get_json(
        live_api,
        "/api/overview?period=2026-09&group_mode=curated&lob_group=05",
    )
    assert ov_lob["kpis"]["dre_scope_applicable"] is False
    assert ov_lob["kpis"]["is_df_audit_base"] is False


def test_api_entity_head_to_head_compare_and_roi_card(live_api: str) -> None:
    _get_json(live_api, "/api/entity?coenti=05886&compare_coenti=05312&period=2025-12&basis=gross")
    status, _, elapsed_ms, data = _get_json(
        live_api,
        "/api/entity?coenti=5886&compare_coenti=5312&period=2025-12&basis=gross",
    )
    assert status == 200
    assert elapsed_ms < 100.0

    assert data["profile"]["coenti"] == "05886"
    assert "reinsurance_bridge" in data
    assert "dre_ladder" in data
    assert "roi_card" in data
    assert data["roi_card"]["roi_annualized_pct"] is not None
    assert data["roi_card"]["avg_equity"] > 0
    assert data["dre_ladder"]["dre_net_income"] is not None

    cmp_ent = data["compare_entity"]
    assert cmp_ent is not None
    assert cmp_ent["profile"]["coenti"] == "05312"
    assert cmp_ent["roi_card"]["roi_annualized_pct"] is not None
    assert cmp_ent["dre_ladder"]["dre_technical_result"] is not None

    # Ponte da DRE na Entity Analytics: a abertura do técnico (Quadro 23) vem para as duas companhias
    for lad in (data["dre_ladder"], cmp_ent["dre_ladder"]):
        for key in ("q23_seg_issued_premium", "q23_seg_earned_premium", "q23_seg_claims", "q23_seg_acquisition"):
            assert key in lad
        assert lad["dre_net_income"] is not None

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        _get_json(live_api, "/api/entity?coenti=99998&period=2025-12")
    assert exc_info.value.code == 404


def test_api_validations_df_base_vs_intermediate_month(live_api: str) -> None:
    st_dec, _, _, val_dec = _get_json(live_api, "/api/validations?period=2025-12")
    assert st_dec == 200
    assert val_dec["is_df_audit_base"] is True
    assert val_dec["df_audit_status"]["banner_type"] == "applicable"
    summary_all = val_dec["cross_table_reconciliation"]["summary_all_periods"]
    assert summary_all["total_periods"] >= 180
    assert summary_all["unreconciled_periods"] == 0
    assert summary_all["zero_false_differences"] is True
    assert val_dec["dre_ladder_audit"]["is_exact"] is True

    # Conferência externa com o Painel de Inteligência da SUSEP (config/susep_painel_inteligencia.json)
    sp = val_dec["susep_panel_check"]
    assert sp["has_current_period"] is True
    assert len(sp["rows"]) >= 12
    assert sp["all_ok"] is True

    st_sep, _, _, val_sep = _get_json(live_api, "/api/validations?period=2026-09")
    assert st_sep == 200
    assert val_sep["is_df_audit_base"] is False
    assert val_sep["df_audit_status"]["banner_type"] == "informational_intermediate_month"
    assert "junho" in val_sep["df_audit_status"]["message"].lower()
    assert "—" not in val_sep["df_audit_status"]["message"]


def test_zero_lock_concurrent_requests_and_static_security(live_api: str) -> None:
    endpoints = [
        "/api/meta",
        "/api/overview?period=2025-12&group_mode=curated&basis=gross",
        "/api/overview?period=2026-06&group_mode=as_reported&basis=net",
        "/api/entity?coenti=05886&compare_coenti=06785&period=2025-12",
        "/api/validations?period=2026-09",
        "/api/groups_audit?q=seguro",
        "/api/notes",
        "/api/audit_dfs",
    ]

    with (
        duckdb.connect(str(DUCKDB_PATH), read_only=True) as ext_con,
        ThreadPoolExecutor(max_workers=8) as pool,
    ):
        futures = [
            pool.submit(_get_json, live_api, endpoints[i % len(endpoints)]) for i in range(16)
        ]
        ext_count = ext_con.execute("SELECT COUNT(*) FROM gold.dim_entities").fetchone()[0]
        assert ext_count > 0
        results = [f.result() for f in futures]

    assert all(r[0] == 200 for r in results)

    with urllib.request.urlopen(f"{live_api}/", timeout=5) as resp:
        assert resp.status == 200
        assert "Insurance Analytics" in resp.read().decode("utf-8")

    with urllib.request.urlopen(f"{live_api}/static/app.js", timeout=5) as resp:
        assert resp.status == 200
        assert "javascript" in resp.headers.get("Content-Type", "")

    opt_req = urllib.request.Request(f"{live_api}/api/meta", method="OPTIONS")
    with urllib.request.urlopen(opt_req, timeout=5) as resp:
        assert resp.status == 204
        assert resp.headers.get("Access-Control-Allow-Origin") == "*"

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{live_api}/../pyproject.toml", timeout=5)
    assert exc_info.value.code == 404
