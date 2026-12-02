"""Integration, latency, concurrency, and serialization tests for `dashboard/server.py`."""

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

from dashboard.server import create_server, sanitize_for_json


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


def test_cli_serve_subcommand_defaults() -> None:
    parser = build_parser()
    args = parser.parse_args(["serve"])
    assert args.command == "serve"
    assert args.host == "127.0.0.1"
    assert args.port == 8795
    assert Path(args.db_path) == DUCKDB_PATH


def test_api_meta_contract_and_reference_periods(live_api: str) -> None:
    _get_json(live_api, "/api/meta")
    status, headers, elapsed_ms, data = _get_json(live_api, "/api/meta")

    assert status == 200
    assert headers.get("access-control-allow-origin") == "*"
    assert elapsed_ms < 100.0, f"/api/meta took {elapsed_ms:.2f}ms (>100ms)"

    assert data["years"] == sorted(data["years"], reverse=True)
    assert 2025 in data["years"]
    assert 2026 in data["years"]
    assert data["latest_anomes"] == 202609
    assert data["latest_full_year"] == 2025
    assert data["default_period"] == "2025-12"

    ref_periods = data["reference_periods"]
    assert len(ref_periods) >= 60
    period_ids = {p["period_id"] for p in ref_periods}
    assert {"2026-09", "2026-06", "2025-12", "2025-06", "2024-12", "2024-06"} <= period_ids

    assert len(data["macro_lobs"]) == 22
    assert data["macro_lobs"][0]["code"] == "05"
    assert "Autom" in data["macro_lobs"][0]["name"]

    assert len(data["ramos"]) == 161
    assert {"coramo", "name", "lob_group_code", "lob_group_name"} <= set(data["ramos"][0].keys())

    stats = data["warehouse_stats"]
    assert stats["total_bronze_tables"] == 40
    assert stats["latest_balance_anomes"] == 202609
    assert stats["accounting_balanced_pct"] == pytest.approx(98.9814, abs=0.01)
    assert stats["entities_mapped"] == 771


def test_api_overview_periods_unified_combined_ratio_and_filters(live_api: str) -> None:
    # Default 2025-12 via period param and backward-compatible year param
    _get_json(live_api, "/api/overview?period=2025-12&group_mode=curated")
    status, _, ms_2025, ov_2025 = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=curated",
    )
    assert status == 200
    assert ms_2025 < 100.0, f"/api/overview 2025-12 took {ms_2025:.2f}ms (>100ms)"

    kpis = ov_2025["kpis"]
    required_kpi_keys = {
        "period_id",
        "period_type",
        "period_label",
        "year",
        "is_ytd",
        "max_anomes",
        "entity_count",
        "group_count",
        "issued_premium",
        "yoy_growth_pct",
        "earned_premium",
        "retained_premiums",
        "total_revenues",
        "incurred_claims",
        "commission_expense",
        "reinsurance_expense",
        "reinsurance_revenue",
        "reinsurance_net_result",
        "other_expenses",
        "total_expenses",
        "underwriting_result",
        "underwriting_result_yoy_pct",
        "loss_ratio_pct",
        "commercial_expense_ratio_pct",
        "expense_ratio_pct",
        "other_expense_ratio_pct",
        "combined_ratio_pct",
        "technical_margin_pct",
        "hhi_entities",
        "top5_share_pct",
        "total_assets",
        "total_equity",
        "net_income",
        "solvency_pla",
        "solvency_cmr",
        "solvency_ratio_pct",
    }
    assert required_kpi_keys <= set(kpis.keys())
    assert kpis["period_id"] == "2025-12"
    assert kpis["period_type"] == "DEC_12M"
    assert kpis["year"] == 2025
    assert kpis["is_ytd"] is False
    assert kpis["max_anomes"] == 202512
    assert kpis["issued_premium"] > 200_000_000_000.0
    assert kpis["combined_ratio_pct"] == pytest.approx(74.91, abs=0.05)
    assert kpis["technical_margin_pct"] == pytest.approx(25.09, abs=0.05)
    assert kpis["combined_ratio_pct"] + kpis["technical_margin_pct"] == pytest.approx(100.0, abs=0.05)
    assert kpis["solvency_ratio_pct"] > 100.0

    # Backward compatibility: ?year=2025 equals ?period=2025-12
    _, _, _, ov_year = _get_json(live_api, "/api/overview?year=2025&group_mode=curated")
    assert ov_year["kpis"]["period_id"] == "2025-12"
    assert ov_year["kpis"]["issued_premium"] == ov_2025["kpis"]["issued_premium"]

    # June 6m reference period (2026-06 vs 2025-06 apples-to-apples)
    _, _, ms_jun_cold, ov_jun = _get_json(live_api, "/api/overview?period=2026-06&group_mode=curated")
    assert ms_jun_cold < 250.0
    _, _, ms_jun_warm, _ = _get_json(live_api, "/api/overview?period=2026-06&group_mode=curated")
    assert ms_jun_warm < 100.0
    assert ov_jun["kpis"]["period_id"] == "2026-06"
    assert ov_jun["kpis"]["period_type"] == "JUN_6M"
    assert ov_jun["kpis"]["max_anomes"] == 202606
    assert ov_jun["kpis"]["yoy_comparison_label"] == "2026-06 vs 2025-06"
    assert ov_jun["kpis"]["combined_ratio_pct"] == pytest.approx(75.14, abs=0.05)
    assert ov_jun["kpis"]["technical_margin_pct"] == pytest.approx(24.86, abs=0.05)

    # Compare curated vs as_reported group resolution
    _, _, ms_rep_cold, ov_rep = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=as_reported",
    )
    assert ms_rep_cold < 250.0
    _, _, ms_rep_warm, _ = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=as_reported",
    )
    assert ms_rep_warm < 100.0
    assert ov_rep["kpis"]["group_count"] != ov_2025["kpis"]["group_count"]

    # 2026 YTD (2026-09) with LoB filter
    _, _, ms_2026_cold, ov_2026 = _get_json(
        live_api,
        "/api/overview?period=2026-09&group_mode=curated&lob_group=05",
    )
    assert ms_2026_cold < 250.0
    _, _, ms_2026_warm, _ = _get_json(
        live_api,
        "/api/overview?period=2026-09&group_mode=curated&lob_group=05",
    )
    assert ms_2026_warm < 100.0
    assert ov_2026["kpis"]["is_ytd"] is True
    assert ov_2026["kpis"]["max_anomes"] == 202609
    assert all(r["lob_group_code"] == "05" for r in ov_2026["by_ramo"])


def test_api_gross_vs_net_reinsurance_basis(live_api: str) -> None:
    # Gross (default) vs Net of Ceded Reinsurance for Dez/2025
    _, _, _, ov_gross = _get_json(
        live_api,
        "/api/overview?period=2025-12&group_mode=curated&basis=gross",
    )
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

    kg = ov_gross["kpis"]
    kn = ov_net["kpis"]
    assert kg["basis"] == "gross"
    assert kn["basis"] == "net"
    assert ov_net["filters"]["basis"] == "net"

    # Comparative fields present on BOTH gross and net responses
    comp_keys = {
        "basis",
        "gross_issued_premium",
        "retained_issued_premium",
        "ceded_reinsurance_premium",
        "retention_ratio_pct",
        "gross_loss_ratio_pct",
        "net_loss_ratio_pct",
        "gross_combined_ratio_pct",
        "net_combined_ratio_pct",
    }
    assert comp_keys <= set(kg.keys())
    assert comp_keys <= set(kn.keys())
    assert comp_keys <= set(ov_net["by_macro_lob"][0].keys())
    assert comp_keys <= set(ov_net["by_ramo"][0].keys())
    assert comp_keys <= set(ov_net["ranking_entities"][0].keys())
    assert comp_keys <= set(ov_net["ranking_groups"][0].keys())

    # Exact Dez/2025 Gross vs Net benchmarks matching gold.gold_lob_reference_periods
    assert kg["issued_premium"] == pytest.approx(204_983_798_989.90, rel=1e-4)
    assert kn["issued_premium"] == pytest.approx(175_770_000_000.0, rel=5e-3)
    assert kn["issued_premium"] == kn["retained_issued_premium"]
    assert kg["retention_ratio_pct"] == pytest.approx(85.75, abs=0.1)
    assert kn["retention_ratio_pct"] == kg["retention_ratio_pct"]
    assert kg["loss_ratio_pct"] == pytest.approx(40.82, abs=0.05)
    assert kn["loss_ratio_pct"] == pytest.approx(37.83, abs=0.05)
    assert kn["combined_ratio_pct"] == pytest.approx(70.90, abs=0.05)
    assert kn["technical_margin_pct"] == pytest.approx(29.10, abs=0.05)
    assert kn["combined_ratio_pct"] + kn["technical_margin_pct"] == pytest.approx(100.0, abs=0.05)

    # Entity X-Ray supports basis=net with summary & comparative fields
    _, _, _, ent_net = _get_json(live_api, "/api/entity?coenti=05886&period=2025-12&basis=net")
    assert ent_net["basis"] == "net"
    assert comp_keys <= set(ent_net["summary"].keys())
    assert comp_keys <= set(ent_net["lob_breakdown"][0].keys())
    assert ent_net["summary"]["issued_premium"] == ent_net["summary"]["retained_issued_premium"]
    assert ent_net["summary"]["retention_ratio_pct"] is not None


def test_api_entity_xray_periods_and_404(live_api: str) -> None:
    _get_json(live_api, "/api/entity?coenti=05886&period=2025-12")
    status, _, elapsed_ms, data = _get_json(live_api, "/api/entity?coenti=5886&period=2025-12")
    assert status == 200
    assert elapsed_ms < 100.0, f"/api/entity took {elapsed_ms:.2f}ms (>100ms)"

    assert data["period_id"] == "2025-12"
    prof = data["profile"]
    assert prof["coenti"] == "05886"
    assert "PORTO SEGURO" in prof["entity_name"]

    acct = data["accounting"]
    assert acct["anomes"] == 202512
    assert acct["is_balanced"] is True
    assert acct["balance_diff"] == pytest.approx(0.0, abs=1.0)
    assert acct["solvency_ratio_pct"] > 100.0

    lobs = data["lob_breakdown"]
    assert len(lobs) > 10
    assert "technical_margin_pct" in lobs[0]
    assert "other_expense_ratio_pct" in lobs[0]
    weights_sum = sum(r["portfolio_weight_pct"] or 0.0 for r in lobs)
    assert weights_sum == pytest.approx(100.0, abs=0.2)

    # June 6m period entity snapshot should cap accounting at <= 202606
    _, _, _, data_jun = _get_json(live_api, "/api/entity?coenti=05886&period=2026-06")
    assert data_jun["period_id"] == "2026-06"
    assert data_jun["accounting"]["anomes"] == 202606

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        _get_json(live_api, "/api/entity?coenti=99998&period=2025-12")
    assert exc_info.value.code == 404


def test_api_groups_audit_notes_and_audit_dfs(live_api: str) -> None:
    _get_json(live_api, "/api/groups_audit")
    status, _, elapsed_ms, data = _get_json(live_api, "/api/groups_audit")
    assert status == 200
    assert elapsed_ms < 100.0, f"/api/groups_audit took {elapsed_ms:.2f}ms (>100ms)"

    summary = data["summary_by_rule"]
    assert sum(summary.values()) == 771
    assert len(data["rows"]) == 771
    assert data["rows"][0]["issued_premium_2025"] >= data["rows"][1]["issued_premium_2025"]

    _, _, _, filtered = _get_json(live_api, "/api/groups_audit?rule=manual_override")
    assert len(filtered["rows"]) == summary["manual_override"]
    assert all(r["source_rule"] == "manual_override" for r in filtered["rows"])

    # New Phase 2 endpoints: /api/notes and /api/audit_dfs
    st_notes, _, _, notes = _get_json(live_api, "/api/notes")
    assert st_notes == 200
    assert isinstance(notes, dict)

    st_dfs, _, _, audit_dfs = _get_json(live_api, "/api/audit_dfs")
    assert st_dfs == 200
    assert isinstance(audit_dfs, dict)


def test_zero_lock_concurrent_requests_and_static_security(live_api: str) -> None:
    endpoints = [
        "/api/meta",
        "/api/overview?period=2025-12&group_mode=curated",
        "/api/overview?period=2026-06&group_mode=as_reported&lob_group=09",
        "/api/entity?coenti=05886&period=2025-12",
        "/api/groups_audit?q=seguro",
        "/api/notes",
        "/api/audit_dfs",
    ]

    with (
        duckdb.connect(str(DUCKDB_PATH), read_only=True) as ext_con,
        ThreadPoolExecutor(max_workers=8) as pool,
    ):
        futures = [
            pool.submit(_get_json, live_api, endpoints[i % len(endpoints)]) for i in range(15)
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
