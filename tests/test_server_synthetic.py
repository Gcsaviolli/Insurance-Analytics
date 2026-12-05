"""Servidor de ponta a ponta sobre o armazém sintético dos testes de ETL (sem dados reais da SUSEP)."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.server import ReadOnlyWarehouse
from etl.accounting import run_accounting_validation
from etl.groups import run_groups_pipeline
from etl.ingest import ingest_bronze_layer
from etl.models import build_gold_models
from tests.test_etl_core import _create_synthetic_susep_csvs


@pytest.fixture()
def synthetic_warehouse(tmp_path: Path) -> ReadOnlyWarehouse:
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    with (extract_dir / "SES_Balanco.csv").open("a", encoding="cp1252") as fh:
        # Quadro 23, conta 11324 (comissão de resseguro), acumulado no ano
        fh.write("00001;202601;11324;10,00;5;23\n")
        fh.write("00001;202602;11324;25,00;5;23\n")
    with (extract_dir / "ses_gruposramos.csv").open("a", encoding="cp1252") as fh:
        # Macro-ramo sem nenhum prêmio em nenhuma data-base (como Saúde)
        fh.write("19;Saúde;19\n")
    with (extract_dir / "Ses_ramos.csv").open("a", encoding="cp1252") as fh:
        fh.write("1985      ;1985 - Saúde - Resseguro\n")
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
    return ReadOnlyWarehouse(db_path, exports_dir=tmp_path / "exports")


def test_meta_drops_macro_lobs_without_premium(synthetic_warehouse: ReadOnlyWarehouse) -> None:
    meta = synthetic_warehouse.get_meta()
    codes = [m["code"] for m in meta["macro_lobs"]]
    assert "05" in codes
    assert "19" not in codes
    assert all(r["lob_group_code"] != "19" for r in meta["ramos"])


def test_overview_net_acquisition_and_technical_opening(synthetic_warehouse: ReadOnlyWarehouse) -> None:
    gross = synthetic_warehouse.get_overview(period="2026-02", basis="gross")
    net = synthetic_warehouse.get_overview(period="2026-02", basis="net")
    bridge = net["kpis"]["reinsurance_bridge"]
    assert bridge["reinsurance_commission_recovered"] == pytest.approx(25.0)
    assert bridge["net_commission_expense"] == pytest.approx(bridge["gross_commission_expense"] - 25.0)
    assert gross["kpis"]["commission_expense"] == pytest.approx(bridge["gross_commission_expense"])
    assert net["kpis"]["commission_expense"] == pytest.approx(bridge["net_commission_expense"])
    # Margem retida não muda com a reclassificação da comissão.
    assert net["kpis"]["reinsurance_bridge"]["net_contribution_margin"] == pytest.approx(
        gross["kpis"]["reinsurance_bridge"]["net_contribution_margin"]
    )
    k = gross["kpis"]
    # Abertura do resultado técnico fecha com o total.
    assert (
        k["q23_seg_earned_premium"] + k["q23_seg_claims"] + k["q23_seg_acquisition"]
        + k["q23_seg_reinsurance_net"] + k["dre_technical_other"]
    ) == pytest.approx(k["dre_technical_result"])
    # Escopo seguros de danos e pessoas: a DRE de mercado soma só quem tem prêmio no SES.
    active = {r["coenti"] for r in gross["ranking_entities"]}
    assert k["cias_count"] <= len(active)


def test_linkedin_carousel_follows_summary_sections(synthetic_warehouse: ReadOnlyWarehouse, tmp_path: Path) -> None:
    from etl.social import SUMMARY_SECTIONS, build_linkedin_kit

    db_path = synthetic_warehouse.db_path
    synthetic_warehouse.close()
    result = build_linkedin_kit(period="2026-02", output_dir=tmp_path / "kit", db_path=db_path, render=False)
    stems = sorted(p.stem for p in (tmp_path / "kit" / "2026-02" / "slides").glob("*.html"))
    # capa + um card por quadro do Summary + metodologia
    assert result["slides"] == len(SUMMARY_SECTIONS) + 2
    assert stems[0] == "00_capa" and stems[-1] == "99_metodologia"
    post = (tmp_path / "kit" / "2026-02" / "post.md").read_text(encoding="utf-8")
    assert post.startswith("Insurance Analytics - Brasil")
