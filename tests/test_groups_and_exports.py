"""Unit and integration tests for etl.groups and etl.exports using synthetic DuckDB fixtures."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import duckdb
import pytest

from etl.exports import LOB_CSV_COLUMNS, run_exports_pipeline
from etl.groups import AUDIT_COLUMNS, run_groups_pipeline


def _build_synthetic_warehouse(db_path: Path) -> None:
    conn = duckdb.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE ses_cias (
                coenti VARCHAR,
                noenti VARCHAR,
                cnpj VARCHAR
            );
            INSERT INTO ses_cias VALUES
                ('05185', 'LIBERTY SEGUROS S.A.', '61550141000172'),
                ('06572', 'HDI SEGUROS S.A.', '29980158000157'),
                ('01007', 'SABEMI SEGURADORA S.A.', '87163234000138'),
                ('02461', 'AUSTRAL SEGURADORA S.A.', '11521976000126'),
                ('05886', 'PORTO SEGURO COMPANHIA DE SEGUROS GERAIS', '61198164000160');
            """
        )
        conn.execute(
            """
            CREATE TABLE ses_grupos_economicos (
                damesano VARCHAR,
                coenti VARCHAR,
                cogrupo VARCHAR,
                nogrupo VARCHAR
            );
            INSERT INTO ses_grupos_economicos VALUES
                ('202509', '05185', '00111', 'LIBERTY MUTUAL'),
                ('202509', '06572', '00222', 'HDI'),
                ('202509', '01007', '01225', 'INDEPENDENTES'),
                ('202509', '02461', '99999', 'OUTROS'),
                ('202509', '05886', '00333', 'PORTO SEGURO');
            """
        )
        conn.execute(
            """
            CREATE TABLE gold_balance_sheet (
                reference_month VARCHAR,
                coenti VARCHAR,
                total_assets DOUBLE,
                total_liabilities DOUBLE,
                total_equity DOUBLE
            );
            INSERT INTO gold_balance_sheet VALUES
                ('202508', '05185', 1000.0, 700.0, 300.0),
                ('202509', '05185', 1200.0, 800.0, 400.0),
                ('202509', '06572', 1800.0, 1200.0, 600.0),
                ('202509', '01007', 500.0, 350.0, 150.0),
                ('202509', '02461', 400.0, 290.0, 100.0),
                ('202509', '05886', 2500.0, 1500.0, 1000.0);
            """
        )
        conn.execute(
            """
            CREATE TABLE gold_income_statement (
                reference_month VARCHAR,
                coenti VARCHAR,
                net_income_monthly DOUBLE,
                net_income_ytd DOUBLE
            );
            INSERT INTO gold_income_statement VALUES
                ('202509', '05185', 50.0, 250.0),
                ('202509', '06572', 80.0, 400.0),
                ('202509', '01007', 15.0, 90.0),
                ('202509', '02461', 10.0, 60.0),
                ('202509', '05886', 120.0, 700.0);
            """
        )
        conn.execute(
            """
            CREATE TABLE gold_solvency (
                reference_month VARCHAR,
                coenti VARCHAR,
                pla DOUBLE,
                cmr DOUBLE
            );
            INSERT INTO gold_solvency VALUES
                ('202509', '05185', 380.0, 200.0),
                ('202509', '06572', 590.0, 300.0),
                ('202509', '01007', 140.0, 100.0),
                ('202509', '02461', 80.0, 100.0),
                ('202509', '05886', 980.0, 400.0);
            """
        )
        conn.execute(
            """
            CREATE TABLE gold_insurance_operations (
                reference_month VARCHAR,
                coenti VARCHAR,
                coramo VARCHAR,
                line_of_business_name VARCHAR,
                lob_group_code VARCHAR,
                lob_group_name VARCHAR,
                direct_premiums DOUBLE,
                earned_premiums DOUBLE,
                incurred_claims DOUBLE,
                commission_expense DOUBLE
            );
            INSERT INTO gold_insurance_operations VALUES
                ('202509', '05185', '0531', 'Automovel - Casco', '05', 'Automovel', 600.0, 500.0, 300.0, 100.0),
                ('202509', '06572', '0531', 'Automovel - Casco', '05', 'Automovel', 900.0, 800.0, 480.0, 160.0),
                ('202509', '01007', '0993', 'Vida Individual', '09', 'Pessoas', 200.0, 180.0, 90.0, 36.0),
                ('202509', '02461', '0118', 'Compreensivo Empresarial', '01', 'Patrimonial', 150.0, 100.0, 40.0, 20.0),
                ('202509', '05886', '0531', 'Automovel - Casco', '05', 'Automovel', 1400.0, 1200.0, 660.0, 240.0);
            """
        )
        conn.execute(
            """
            CREATE TABLE gold_lob_yearly (
                ref_year VARCHAR,
                coenti VARCHAR,
                coramo VARCHAR,
                line_of_business_name VARCHAR,
                lob_group_code VARCHAR,
                lob_group_name VARCHAR,
                issued_premium DOUBLE,
                retained_issued_premium DOUBLE,
                ceded_reinsurance_premium DOUBLE,
                earned_premium DOUBLE,
                net_earned_premium DOUBLE,
                total_revenues DOUBLE,
                incurred_claims DOUBLE,
                net_incurred_claims DOUBLE,
                commercial_expenses DOUBLE,
                other_expenses DOUBLE,
                incurred_claims_cap DOUBLE,
                claims_recovery_cap DOUBLE,
                total_expenses DOUBLE,
                technical_result DOUBLE
            );
            INSERT INTO gold_lob_yearly VALUES
                ('2025', '05185', '0531', 'Automovel - Casco', '05', 'Automovel', 600.0, 540.0, 60.0, 500.0, 460.0, 520.0, 300.0, 260.0, 100.0, 20.0, 0.0, 0.0, 420.0, 100.0),
                ('2025', '06572', '0531', 'Automovel - Casco', '05', 'Automovel', 900.0, 810.0, 90.0, 800.0, 720.0, 820.0, 480.0, 400.0, 160.0, 20.0, 0.0, 0.0, 660.0, 160.0),
                ('2025', '01007', '0993', 'Vida Individual', '09', 'Pessoas', 200.0, 180.0, 20.0, 180.0, 166.0, 190.0, 90.0, 70.0, 36.0, 4.0, 0.0, 0.0, 130.0, 60.0),
                ('2025', '02461', '0118', 'Compreensivo Empresarial', '01', 'Patrimonial', 150.0, 90.0, 60.0, 100.0, 85.0, 110.0, 40.0, 20.0, 20.0, 5.0, 0.0, 0.0, 65.0, 45.0),
                ('2025', '05886', '0531', 'Automovel - Casco', '05', 'Automovel', 1400.0, 1260.0, 140.0, 1200.0, 1100.0, 1250.0, 660.0, 540.0, 240.0, 30.0, 0.0, 0.0, 930.0, 320.0);
            """
        )
    finally:
        conn.close()


def test_groups_three_layer_resolution_and_audit(tmp_path: Path) -> None:
    db_path = tmp_path / "test_warehouse.duckdb"
    _build_synthetic_warehouse(db_path)

    overrides_path = tmp_path / "group_overrides.yaml"
    overrides_path.write_text(
        """
schema_version: "1.0"
generic_buckets:
  codes: ["01225", "99999"]
  names: ["INDEPENDENTES", "OUTROS"]
overrides:
  - coenti: "05185"
    resolved_group_id: "GRP_HDI_TALANX"
    resolved_group_name: "HDI / TALANX"
    effective_from: "2023-11-01"
    effective_to: null
    reason: "Aquisicao Liberty pela HDI/Talanx"
    evidence: "CADE 2023"
  - coenti: "06572"
    resolved_group_id: "GRP_HDI_TALANX"
    resolved_group_name: "HDI / TALANX"
    effective_from: "2023-11-01"
    effective_to: null
    reason: "Consolidacao HDI/Talanx"
    evidence: "Estrutura societaria Talanx"
""",
        encoding="utf-8",
    )

    cache_path = tmp_path / "cnpj_qsa_cache.json"
    audit_csv_path = tmp_path / "economic_groups_audit.csv"

    def fake_fetcher(cnpj: str) -> dict | None:
        if cnpj == "11521976000126":
            return {
                "razao_social": "AUSTRAL SEGURADORA S.A.",
                "qsa": [
                    {
                        "nome_socio": "AUSTRAL HOLDING PARTICIPACOES S.A.",
                        "cnpj_cpf_do_socio": "12345678000199",
                        "qualificacao_socio": "Socio Controlador",
                        "identificador_de_socio": 1,
                    }
                ],
            }
        return {"razao_social": "SABEMI SEGURADORA S.A.", "qsa": []}

    result = run_groups_pipeline(
        db_path=db_path,
        overrides_path=overrides_path,
        cache_path=cache_path,
        audit_csv_path=audit_csv_path,
        reference_date="2025-09-01",
        enrich_cnpj=True,
        max_api_lookups=10,
        rate_limit_seconds=0.0,
        cnpj_fetcher=fake_fetcher,
    )

    assert result["total_entities"] == 5
    assert result["counts_by_source_rule"] == {
        "susep_official": 1,
        "independent_split": 1,
        "cnpj_qsa_controller": 1,
        "manual_override": 2,
    }
    assert result["distinct_groups_as_reported"] == 5
    assert result["distinct_groups_curated"] == 4
    assert cache_path.exists()
    assert audit_csv_path.exists()

    with audit_csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == AUDIT_COLUMNS
        rows = list(reader)
        assert len(rows) == 5
        by_coenti = {r["coenti"]: r for r in rows}
        for row in rows:
            assert row["source_rule"] in {
                "susep_official",
                "independent_split",
                "cnpj_qsa_controller",
                "manual_override",
            }
            assert row["reason"].strip() != ""
            assert row["evidence"].strip() != ""

        assert by_coenti["05185"]["resolved_group_id"] == "GRP_HDI_TALANX"
        assert by_coenti["05185"]["official_cogrupo"] == "00111"
        assert by_coenti["01007"]["resolved_group_id"] == "IND_01007"
        assert by_coenti["02461"]["resolved_group_id"] == "QSA_12345678"
        assert by_coenti["05886"]["resolved_group_id"] == "SUSEP_00333"

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        dim_cnt = conn.execute("SELECT COUNT(*) FROM dim_economic_groups").fetchone()[0]
        audit_cnt = conn.execute("SELECT COUNT(*) FROM audit_economic_groups").fetchone()[0]
        assert dim_cnt == 5
        assert audit_cnt == 5
    finally:
        conn.close()


def test_groups_override_respects_effective_dates(tmp_path: Path) -> None:
    db_path = tmp_path / "test_dates.duckdb"
    _build_synthetic_warehouse(db_path)

    overrides_path = tmp_path / "overrides.yaml"
    overrides_path.write_text(
        """
overrides:
  - coenti: "05185"
    resolved_group_id: "GRP_HDI_TALANX"
    resolved_group_name: "HDI / TALANX"
    effective_from: "2023-11-01"
    effective_to: null
    reason: "Post-merger"
    evidence: "CADE"
""",
        encoding="utf-8",
    )

    res_before = run_groups_pipeline(
        db_path=db_path,
        overrides_path=overrides_path,
        cache_path=tmp_path / "cache.json",
        audit_csv_path=tmp_path / "audit_before.csv",
        reference_date="2023-06-01",
        enrich_cnpj=False,
    )
    assert res_before["counts_by_source_rule"]["manual_override"] == 0


def test_exports_pipeline_generates_valid_jsons_and_lob_analytics(tmp_path: Path) -> None:
    db_path = tmp_path / "test_exports.duckdb"
    _build_synthetic_warehouse(db_path)

    overrides_path = tmp_path / "overrides.yaml"
    overrides_path.write_text(
        """
overrides:
  - coenti: "05185"
    resolved_group_id: "GRP_HDI_TALANX"
    resolved_group_name: "HDI / TALANX"
    effective_from: "2023-11-01"
    effective_to: null
    reason: "Aquisicao"
    evidence: "CADE"
  - coenti: "06572"
    resolved_group_id: "GRP_HDI_TALANX"
    resolved_group_name: "HDI / TALANX"
    effective_from: "2023-11-01"
    effective_to: null
    reason: "Consolidacao"
    evidence: "Talanx"
""",
        encoding="utf-8",
    )

    run_groups_pipeline(
        db_path=db_path,
        overrides_path=overrides_path,
        cache_path=tmp_path / "cache.json",
        audit_csv_path=tmp_path / "economic_groups_audit.csv",
        reference_date="2025-09-01",
        enrich_cnpj=False,
    )

    exports_dir = tmp_path / "exports"
    export_res = run_exports_pipeline(db_path=db_path, exports_dir=exports_dir, top_n=10)
    assert export_res["latest_reference_month"] == "202509"
    assert export_res["latest_annual_lob_year"] == "2025"
    assert export_res["active_entities_ranked"] == 5
    assert export_res["lob_csv_rows"] == 5

    market = json.loads((exports_dir / "market_summary.json").read_text(encoding="utf-8"))
    rankings = json.loads((exports_dir / "rankings_latest.json").read_text(encoding="utf-8"))
    audit = json.loads((exports_dir / "accounting_audit_summary.json").read_text(encoding="utf-8"))
    lob_json = json.loads((exports_dir / "lob_analytics_yearly.json").read_text(encoding="utf-8"))

    # Verify market summary
    assert market["metadata"]["latest_reference_month"] == "202509"
    assert len(market["monthly_totals"]) == 2
    assert market["latest_month_snapshot"]["total_assets"] == pytest.approx(6400.0)
    assert market["latest_month_snapshot"]["direct_premiums"] == pytest.approx(3250.0)

    # Verify rankings: curated GRP_HDI_TALANX consolidates 05185 (600) + 06572 (900) = 1500
    top_as_reported = rankings["by_group_as_reported"]["annual_issued_premium"][0]
    top_curated = rankings["by_group_curated"]["annual_issued_premium"][0]
    assert top_as_reported["group_name"] == "PORTO SEGURO"
    assert top_as_reported["annual_issued_premium"] == pytest.approx(1400.0)
    assert top_curated["group_id"] == "GRP_HDI_TALANX"
    assert top_curated["annual_issued_premium"] == pytest.approx(1500.0)
    assert top_curated["entity_count"] == 2
    assert top_curated["market_share_pct"] == pytest.approx((1500.0 / 3250.0) * 100.0, rel=1e-3)
    assert top_curated["loss_ratio_pct"] == pytest.approx((780.0 / 1300.0) * 100.0, rel=1e-3)

    # Verify LoB yearly analytics JSON
    yr2025 = lob_json["years"]["2025"]
    assert yr2025["market_totals"]["issued_premium"] == pytest.approx(3250.0)
    assert yr2025["market_totals"]["market_share_sum_pct"] == pytest.approx(100.0)
    assert yr2025["market_totals"]["total_revenues"] == pytest.approx(2890.0)
    assert yr2025["market_totals"]["total_expenses"] == pytest.approx(2205.0)
    assert yr2025["market_totals"]["technical_result"] == pytest.approx(685.0)
    assert yr2025["market_totals"]["combined_ratio_pct"] == pytest.approx(
        ((1570.0 + 556.0 + 79.0) / 2780.0) * 100.0, rel=1e-2
    )
    assert yr2025["market_totals"]["technical_margin_pct"] == pytest.approx(
        (685.0 / 2780.0) * 100.0, rel=1e-2
    )
    assert yr2025["market_totals"]["retained_issued_premium"] == pytest.approx(2880.0)
    assert yr2025["market_totals"]["ceded_reinsurance_premium"] == pytest.approx(370.0)
    assert yr2025["market_totals"]["retention_ratio_pct"] == pytest.approx(
        (2880.0 / 3250.0) * 100.0, rel=1e-2
    )
    assert yr2025["market_totals"]["net_earned_premium"] == pytest.approx(2531.0)
    assert yr2025["market_totals"]["net_incurred_claims"] == pytest.approx(1290.0)
    assert yr2025["market_totals"]["net_loss_ratio_pct"] == pytest.approx(
        (1290.0 / 2531.0) * 100.0, rel=1e-2
    )
    assert yr2025["market_totals"]["net_combined_ratio_pct"] == pytest.approx(
        ((1290.0 + 556.0) / 2531.0) * 100.0, rel=1e-2
    )
    assert yr2025["market_totals"]["net_market_share_sum_pct"] == pytest.approx(100.0)
    assert top_curated["retained_issued_premium"] == pytest.approx(1350.0)
    assert top_curated["retention_ratio_pct"] == pytest.approx(90.0)
    assert rankings["by_group_curated"]["retained_issued_premium"][0]["group_id"] == "GRP_HDI_TALANX"
    assert yr2025["by_macro_lob"][0]["lob_group_name"] == "Automovel"
    assert yr2025["by_macro_lob"][0]["issued_premium"] == pytest.approx(2900.0)
    assert yr2025["by_macro_lob"][0]["top_groups_curated"][0]["group_id"] == "GRP_HDI_TALANX"

    # Verify LoB CSV export
    with (exports_dir / "ranking_premio_lob_anual.csv").open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == LOB_CSV_COLUMNS
        csv_rows = list(reader)
        assert len(csv_rows) == 5
        auto_share_sum = sum(
            float(r["market_share_lob_pct"]) for r in csv_rows if r["coramo"] == "0531"
        )
        assert auto_share_sum == pytest.approx(100.0, abs=0.05)

    # Verify accounting audit caught the synthetic mismatch on 02461 (400 != 290 + 100)
    bs_check = audit["balance_sheet_equation_check"]
    assert bs_check["total_entity_months_checked"] == 6
    assert bs_check["balanced_count"] == 5
    assert bs_check["mismatch_count"] == 1
    assert bs_check["top_mismatches"][0]["coenti"] == "02461"
    assert bs_check["top_mismatches"][0]["diff"] == pytest.approx(10.0)
    assert audit["solvency_completeness"]["below_100pct_solvency_count"] == 1


def test_production_group_overrides_yaml_valid() -> None:
    from etl.groups import DEFAULT_OVERRIDES_PATH, load_overrides_config

    generic_codes, generic_names, overrides = load_overrides_config(DEFAULT_OVERRIDES_PATH)
    assert "01225" in generic_codes
    assert "99999" in generic_codes
    assert "INDEPENDENTE" in generic_names
    assert len(overrides) >= 25
    seen_coentis: set[str] = set()
    for ov in overrides:
        coenti = str(ov.get("coenti", "")).strip()
        assert coenti and coenti not in seen_coentis
        seen_coentis.add(coenti)
        assert str(ov.get("resolved_group_id", "")).strip()
        assert str(ov.get("resolved_group_name", "")).strip()
        assert str(ov.get("effective_from", "")).strip()
        assert str(ov.get("reason", "")).strip()
        assert str(ov.get("evidence", "")).strip()

