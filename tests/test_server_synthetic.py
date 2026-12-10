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
        fh.write("1391      ;1391 - Vida Individual\n")
        fh.write("1392      ;1392 - VGBL\n")
        fh.write("0435      ;0435 - Cascos Marítimos\n")
    with (extract_dir / "ses_gruposramos.csv").open("a", encoding="cp1252") as fh:
        fh.write("13;Pessoas Individual;13\n")
        fh.write("4;Cascos;04\n")
    zeros = ";".join(["0"] * 3)
    with (extract_dir / "Ses_seguros.csv").open("a", encoding="cp1252") as fh:
        # Vida individual em capitalização: entra no prêmio de pessoas.
        fh.write(f"202602;00001;01001;1391;0;0;0;0,00;0;0;0;0,00;300,00;0,00;0,00;0,00;0;0;{zeros}\n")
        # Companhia só de VGBL (1392): o prêmio de seguros é zero, então fica fora do escopo.
        fh.write(f"202602;00099;00099;1392;0;0;0;0,00;0;0;0;0,00;1000,00;0,00;0,00;0,00;0;0;{zeros}\n")
        # Macro-ramo de run-off (04 Cascos): só prêmio antigo, de 2022. Sai do filtro.
        fh.write(f"202212;00001;01001;0435;8,00;8,00;0;0,00;0;0;0;8,00;0,00;0,00;0,00;0,00;0;0;{zeros}\n")
        # Antes de 201312 o VGBL vinha em premio_de_seguros: também fica fora.
        fh.write(f"201212;00099;00099;1392;5000,00;5000,00;0;0,00;0;0;0;0,00;0,00;0,00;0,00;0,00;0;0;{zeros}\n")
    with (extract_dir / "Ses_cias.csv").open("a", encoding="cp1252") as fh:
        fh.write("00099     ;VIDA E PREVIDENCIA GAMA S.A.;00099;INDEPENDENTE\n")
    with (extract_dir / "Ses_grupos_economicos.csv").open("a", encoding="cp1252") as fh:
        fh.write("202602;00099;VIDA E PREVIDENCIA GAMA S.A.;00099;INDEPENDENTE\n")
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
    assert "04" not in codes  # run-off sem prêmio nos últimos 3 anos
    assert all(r["lob_group_code"] != "19" for r in meta["ramos"])


def test_vgbl_only_company_stays_out_of_scope(synthetic_warehouse: ReadOnlyWarehouse) -> None:
    """Prêmio de pessoas inclui vida em capitalização, mas não VGBL (regra da Nota Explicativa 6)."""
    meta = synthetic_warehouse.get_meta()
    ramos = {r["coramo"] for r in meta["ramos"]}
    assert "1391" in ramos and "1392" not in ramos
    assert "13" in {m["code"] for m in meta["macro_lobs"]}
    assert "00099" not in {e["coenti"] for e in meta["entities"]}
    gross = synthetic_warehouse.get_overview(period="2026-02", basis="gross")
    assert "00099" not in {r["coenti"] for r in gross["ranking_entities"] if r.get("issued_premium")}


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


def test_vgbl_before_2013_is_not_insurance_premium(synthetic_warehouse: ReadOnlyWarehouse) -> None:
    import duckdb

    db_path = synthetic_warehouse.db_path
    synthetic_warehouse.close()
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        prem = con.execute(
            "SELECT COALESCE(SUM(gross_issued_premium), 0) FROM gold.gold_lob_monthly "
            "WHERE coramo = '1392' AND reference_month < '201312'"
        ).fetchone()[0]
    finally:
        con.close()
    assert prem == pytest.approx(0.0)


def test_linkedin_carousel_follows_summary_sections(synthetic_warehouse: ReadOnlyWarehouse, tmp_path: Path) -> None:
    from etl.social import SUMMARY_SECTIONS, build_linkedin_kit

    db_path = synthetic_warehouse.db_path
    synthetic_warehouse.close()
    result = build_linkedin_kit(period="2026-02", output_dir=tmp_path / "kit", db_path=db_path, render=False,
                                compact=False)
    stems = sorted(p.stem for p in (tmp_path / "kit" / "2026-02" / "slides").glob("*.html"))
    # capa + um card por quadro do Summary (ranking e ramos em dois cards cada) + metodologia
    assert result["slides"] == len(SUMMARY_SECTIONS) + 4
    assert stems[0] == "00_capa" and stems[-1] == "99_metodologia"
    post = (tmp_path / "kit" / "2026-02" / "post.md").read_text(encoding="utf-8")
    assert post.startswith("Insurance Analytics - Brasil")
