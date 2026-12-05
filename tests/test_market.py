"""Mercado Geral (Síntese do Painel da SUSEP) sobre o armazém sintético."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from dashboard import market
from dashboard.market import get_market
from dashboard.server import ReadOnlyWarehouse
from etl.groups import run_groups_pipeline
from etl.ingest import ingest_bronze_layer
from etl.models import build_gold_models
from tests.test_etl_core import _create_synthetic_susep_csvs
from tests.test_segments import _add_segment_csvs, _write

# 21 colunas de Ses_seguros: damesano;coenti;cogrupo;coramo;premio_direto;premio_de_seguros;
# premio_retido;premio_ganho;sinistro_direto;sinistro_retido;desp_com;premio_emitido2;
# premio_emitido_cap;despesa_resseguros;sinistro_ocorrido;receita_resseguro;
# sinistros_ocorridos_cap;recuperacao_sinistros_ocorridos_cap;rvne;conveniodpvat;consorciosefundos
EXTRA_SEGUROS = [
    # Pessoas coletivo: prêmio direto 200 (o emitido2 de 210 não é usado) mais 10 de capitalização
    "202601;00003;;0993;200,00;210,00;0;0;0;0;0;210,00;10,00;0;0;0;0;0;0;0;0",
    # Pessoas individual: 100 direto mais 50 de capitalização
    "202602;00003;;1391;100,00;100,00;0;0;0;0;0;100,00;50,00;0;0;0;0;0;0;0;0",
    # VGBL no Ses_seguros: fica fora (já entra pelas contribuições)
    "202602;00001;;1392;0;0;0;0;0;0;0;0;5000,00;0;0;0;0;0;0;0;0",
    "202502;00003;;0993;100,00;100,00;0;0;0;0;0;100,00;0;0;0;0;0;0;0;0;0",
]


def _add_market_csvs(extract_dir: Path) -> None:
    seg = extract_dir / "Ses_seguros.csv"
    seg.write_text(
        seg.read_text(encoding="cp1252") + "\n".join(EXTRA_SEGUROS) + "\n", encoding="cp1252"
    )
    _write(
        extract_dir / "Ses_Dados_Cap.csv",
        "coenti;damesano;codmodal;modalidade;receitascap;valorresg;sorteiospagos",
        [
            "00009;202502;3;Popular;100,00;0;0",
            "00009;202601;3;Popular;300,50;0;0",
            "00009;202602;3;Popular;200,00;0;0",
            "00001;202602;1;Tradicional;50,00;0;0",
        ],
    )


@pytest.fixture()
def market_warehouse(tmp_path: Path) -> ReadOnlyWarehouse:
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    _add_segment_csvs(extract_dir)
    _add_market_csvs(extract_dir)
    db_path = tmp_path / "warehouse" / "test.duckdb"
    parquet_dir = tmp_path / "warehouse" / "parquet"
    ingest_bronze_layer(
        extract_dir=extract_dir, db_path=db_path, parquet_dir=parquet_dir, export_parquet=False
    )
    build_gold_models(db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)
    run_groups_pipeline(
        db_path,
        audit_csv_path=tmp_path / "groups_audit.csv",
        cache_path=tmp_path / "cnpj_cache.json",
        enrich_cnpj=False,
    )
    return ReadOnlyWarehouse(db_path, exports_dir=tmp_path / "exports")


def test_market_segments_month_ytd_and_12m(market_warehouse: ReadOnlyWarehouse) -> None:
    d = get_market(market_warehouse, period="2026-02")
    k = d["kpis"]
    assert d["period"] == "2026-02"
    # Danos: prêmio direto do 0531, janeiro e fevereiro de 2026
    assert k["danos"]["ytd"] == pytest.approx(2000.0)
    assert k["danos"]["month"] == pytest.approx(1400.0)
    assert k["danos"]["prev_month"] == pytest.approx(600.0)
    # Doze meses: mar/2025 a fev/2026 (inclui junho e dezembro de 2025)
    assert k["danos"]["m12"] == pytest.approx(3000.0)
    # Pessoas: direto mais capitalização, sem o ramo 1392 do VGBL
    assert k["pessoas"]["ytd"] == pytest.approx(360.0)
    assert k["pessoas"]["month"] == pytest.approx(150.0)
    assert k["pessoas"]["ytd_ly"] == pytest.approx(100.0)
    assert k["pessoas"]["ytd_yoy_pct"] == pytest.approx(260.0)
    # VGBL e Previdência: contribuições (março de 2026 fica fora)
    assert k["vgbl"]["ytd"] == pytest.approx(150.0)
    assert k["vgbl"]["month"] == pytest.approx(50.0)
    assert k["vgbl"]["same_month_ly"] == pytest.approx(20.0)
    assert k["vgbl"]["month_yoy_pct"] == pytest.approx(150.0)
    assert k["vgbl"]["mom_pct"] == pytest.approx(-50.0)
    assert k["previdencia"]["ytd"] == pytest.approx(50.0)
    # Capitalização: receitascap
    assert k["capitalizacao"]["ytd"] == pytest.approx(550.5)
    assert k["capitalizacao"]["month"] == pytest.approx(250.0)
    assert k["total"]["ytd"] == pytest.approx(3110.5)
    assert k["total"]["month"] == pytest.approx(1900.0)
    assert sum(s["share_pct"] for s in d["shares"]["ytd"]) == pytest.approx(100.0, abs=0.05)
    assert k["danos"]["share_month_pct"] == pytest.approx(1400.0 / 1900.0 * 100.0, abs=0.01)
    assert [r["key"] for r in d["growth_table"]][-1] == "total"


def test_market_evolution_and_monthly_series(market_warehouse: ReadOnlyWarehouse) -> None:
    d = get_market(market_warehouse, period="2026-02")
    evo = d["evolution"]
    assert evo["years"][-1] == 2026 and len(evo["years"]) == 5
    assert evo["ytd"]["danos"][-1] == pytest.approx(2000.0)
    assert evo["m12"]["danos"][-1] == pytest.approx(3000.0)
    # 2025: acumulado jan-fev sem danos, 12 meses mar/2024 a fev/2025
    assert evo["ytd"]["pessoas"][-2] == pytest.approx(100.0)
    assert d["monthly"][0]["anomes"] == 202001
    assert d["monthly"][-1]["anomes"] == 202602
    assert d["monthly"][-1]["total"] == pytest.approx(1900.0)
    json.dumps(d)


def test_market_ranking_sums_all_segments(market_warehouse: ReadOnlyWarehouse) -> None:
    d = get_market(market_warehouse, period="2026-02", group_mode="as_reported")
    ents = {e["coenti"]: e for e in d["ranking_entities"]}
    # 00001: danos 1600, VGBL 150, PGBL 30, capitalização 50
    assert ents["00001"]["total"] == pytest.approx(1830.0)
    assert ents["00001"]["vgbl"] == pytest.approx(150.0)
    assert ents["00009"]["capitalizacao"] == pytest.approx(500.5)
    assert d["ranking_entities"][0]["coenti"] == "00001"
    assert sum(g["total"] for g in d["ranking_groups"]) == pytest.approx(3110.5)
    top = d["ranking_groups"][0]
    assert top["rank"] == 1 and top["group_id"] == "01001"
    assert d["filters"]["group_mode"] == "as_reported"


def test_market_accepts_raw_connection(market_warehouse: ReadOnlyWarehouse) -> None:
    db_path = market_warehouse.db_path
    a = get_market(market_warehouse, period="2026-02")
    market_warehouse.close()
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        b = get_market(con, period="2026-02")
    finally:
        con.close()
    assert b["kpis"]["total"]["ytd"] == pytest.approx(a["kpis"]["total"]["ytd"])
    assert len(b["ranking_groups"]) == len(a["ranking_groups"])


def test_market_reconciliation_against_susep_reference(
    market_warehouse: ReadOnlyWarehouse, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = {
        "tolerancia_pct": 0.001,
        "competencias": {
            "2026-02": {
                "ytd": {"danos": 2000.0, "pessoas": 360.0, "capitalizacao": 551.0, "total": 3110.5},
                "month": {"vgbl": 50.0},
            }
        },
    }
    path = tmp_path / "sintese.json"
    path.write_text(json.dumps(ref), encoding="utf-8")
    monkeypatch.setattr(market, "REF_PATH", path)
    rec = get_market(market_warehouse, period="2026-02")["susep_reconciliation"]
    rows = {(r["group"].split(",")[1].strip(), r["item"]): r for r in rec["rows"]}
    assert rows[("acumulado no ano", "Danos")]["status"] == "ok"
    assert rows[("acumulado no ano", "Total")]["diff_pct"] == pytest.approx(0.0)
    assert rows[("acumulado no ano", "Capitalização")]["status"] == "divergente"
    assert rows[("mês de referência", "VGBL")]["status"] == "ok"
    assert set(rows[("acumulado no ano", "Danos")]) == {
        "group", "item", "susep", "ours", "diff_pct", "tolerance_pct", "status"
    }
    assert rec["checked"] == 5 and rec["ok"] == 4 and not rec["all_ok"]
    # Sem referência para o período: bloco vazio
    rec2 = get_market(market_warehouse, period="2026-01")["susep_reconciliation"]
    assert rec2["has_reference"] is False
