"""Segmentos Previdência e Resseguro sobre o armazém sintético (sem dados reais da SUSEP)."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import duckdb
import pytest

from dashboard.segments import get_pension, get_reinsurance
from dashboard.server import ReadOnlyWarehouse
from etl.groups import run_groups_pipeline
from etl.ingest import ingest_bronze_layer
from etl.models import build_gold_models
from etl.segments import build_segment_models
from tests.test_etl_core import _create_synthetic_susep_csvs


def _write(path: Path, header: str, rows: list[str]) -> None:
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="cp1252")


def _add_segment_csvs(extract_dir: Path) -> None:
    # Contribuições e benefícios: fluxo mensal por produto (00001 tem VGBL e PGBL, 00002 só tradicional)
    _write(
        extract_dir / "Ses_Contrib_Benef.csv",
        "coenti;damesano;tipoprod;contrib;benef",
        [
            "00001;202501;VGBL;80,00;1,00",
            "00001;202502;VGBL;20,00;1,00",
            "00001;202601;VGBL;100,00;2,00",
            "00001;202602;VGBL;50,00;2,00",
            "00001;202602;PGBL;30,00;0,00",
            "00002;202602;PrevTrad;20,00;5,00",
            "00001;202603;VGBL;999,00;0,00",
        ],
    )
    _write(
        extract_dir / "ses_vgbl_resgates.csv",
        "coenti;damesano;resg_total;resg_parcial;resg_pag_programado",
        [
            "00001;202502;10,00;0,00;0,00",
            "00001;202601;20,00;5,00;0,00",
            "00001;202602;30,00;0,00;5,00",
        ],
    )
    # Provisões: estoque no mês, nunca somado entre meses
    _write(
        extract_dir / "ses_vgbl_fundos.csv",
        "coenti;damesano;fundos",
        ["00001;202502;800,00", "00001;202601;900,00", "00001;202602;1000,00"],
    )
    # Provisões do VGBL por ramo: PMBC e outras provisões (o PMBAC vem de ses_vgbl_fundos)
    _write(
        extract_dir / "ses_provramos.csv",
        "damesano;coenti;coramo;provbenefconceder;provbenefconcedido;outras;psl;pdr",
        [
            "202602;00001;1392;1000,00;40,00;3,00;1,00;1,00",
            "202602;00001;0994;0,00;10,00;0,00;0,00;0,00",
            "202602;00001;0993;500,00;99,00;99,00;0,00;0,00",
        ],
    )
    _write(
        extract_dir / "ses_quantprev_part.csv",
        "coenti;damesano;tipo;estoque",
        ["00001;202601;VGBL;90", "00001;202602;VGBL;100"],
    )
    # Cessões recebidas pelos resseguradores (00077 local, 00088 sem DRE local)
    _write(
        extract_dir / "ses_cessoes_recebidas.csv",
        "coenti;damesano;tipo_cessao;gracodigo;cessao;recuperacao;comissao;corretagem",
        [
            "00077;202502;Resseguro;05;100,00;40,00;10,00;0,00",
            "00077;202601;Resseguro;05;60,00;30,00;6,00;0,00",
            "00077;202602;Resseguro;05;60,00;30,00;6,00;0,00",
            "00088;202602;Resseguro;01;80,00;0,00;8,00;0,00",
            "00077;202602;Retrocessao;05;10,00;5,00;0,00;0,00",
        ],
    )
    _write(
        extract_dir / "ses_valoresresmovgrupos.csv",
        "coenti;damesano;cmpid;gracodigo;valor",
        [
            "00077;202602;12058;05;200,00",
            "00077;202602;12057;05;180,00",
            "00077;202602;12242;05;90,00",
        ],
    )


@pytest.fixture()
def segment_warehouse(tmp_path: Path) -> ReadOnlyWarehouse:
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    _add_segment_csvs(extract_dir)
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


def test_segment_models_are_empty_without_sources(tmp_path: Path) -> None:
    con = duckdb.connect(str(tmp_path / "empty.duckdb"))
    con.execute("CREATE SCHEMA bronze")
    tables = build_segment_models(con)
    assert len(tables) == 4
    for t in tables:
        assert con.execute(f"SELECT COUNT(*) FROM gold.{t}").fetchone()[0] == 0
    con.close()


def test_pension_ytd_flows_and_month_end_stocks(segment_warehouse: ReadOnlyWarehouse) -> None:
    d = get_pension(segment_warehouse, period="2026-02")
    k = d["kpis"]
    # Fluxos: janeiro a fevereiro de 2026, março fica fora
    assert k["contributions"] == pytest.approx(200.0)
    assert k["surrenders"] == pytest.approx(60.0)
    assert k["benefits"] == pytest.approx(9.0)
    assert k["net_flow"] == pytest.approx(200.0 - 60.0 - 9.0)
    # Estoques: lidos no mês de referência, não somados
    assert k["reserves"] == pytest.approx(1000.0)
    assert k["participants"] == pytest.approx(100.0)
    # Comparação com o mesmo acumulado do ano anterior
    assert k["contributions_yoy_pct"] == pytest.approx(100.0)
    assert k["reserves_yoy_pct"] == pytest.approx(25.0)
    # PMBC e outras provisões só dos ramos do VGBL (1392 e 0994), fora o 0993
    assert k["reserves_pmbc"] == pytest.approx(50.0)
    assert k["reserves_other"] == pytest.approx(5.0)
    assert k["reserves_total"] == pytest.approx(1055.0)
    # Ponte: fluxos do ano e variação do PMBAC desde dezembro do ano anterior (sem saldo em dez/2025)
    b = k["bridge"]
    assert b["net_flow"] == pytest.approx(131.0)
    assert b["surrenders"] == pytest.approx(-60.0)
    assert b["reserves_close"] == pytest.approx(1000.0)
    assert b["reserves_change"] == pytest.approx(b["reserves_close"] - b["reserves_open"])
    products = {p["product"]: p for p in d["by_product"]}
    assert products["VGBL"]["contributions"] == pytest.approx(150.0)
    assert products["PGBL"]["contributions"] == pytest.approx(30.0)
    assert products["TRAD"]["contributions"] == pytest.approx(20.0)
    assert {r["coenti"] for r in d["ranking_entities"]} >= {"00001", "00002"}


def test_reinsurance_ceded_recovered_and_local_dre(segment_warehouse: ReadOnlyWarehouse) -> None:
    d = get_reinsurance(segment_warehouse, period="2026-02")
    k = d["kpis"]
    assert k["ceded"] == pytest.approx(200.0)
    assert k["recovered"] == pytest.approx(60.0)
    assert k["recovery_rate_pct"] == pytest.approx(30.0)
    assert k["commission_rate_pct"] == pytest.approx(10.0)
    assert k["retro_ceded"] == pytest.approx(10.0)
    assert k["ceded_yoy_pct"] == pytest.approx(100.0)
    assert k["local"]["issued_premium"] == pytest.approx(200.0)
    groups = {g["code"]: g for g in d["by_lob_group"]}
    assert groups["05"]["ceded"] == pytest.approx(120.0)
    assert all("ceded_yoy_pct" in g for g in d["ranking_groups"])


def test_segment_endpoints_serve_json(segment_warehouse: ReadOnlyWarehouse, tmp_path: Path) -> None:
    from dashboard.server import InsuranceAnalyticsHTTPServer

    db_path = segment_warehouse.db_path
    segment_warehouse.close()
    server = InsuranceAnalyticsHTTPServer(
        ("127.0.0.1", 0), db_path=db_path, exports_dir=tmp_path / "exports"
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        for path in ("pension", "reinsurance"):
            url = f"http://127.0.0.1:{port}/api/{path}?period=2026-02&group_mode=as_reported"
            with urllib.request.urlopen(url, timeout=10) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            assert body["segment"] in ("pension", "reinsurance")
            assert body["period"]
    finally:
        server.shutdown()
        server.server_close()


def test_pension_reconciliation_against_susep_reference(
    segment_warehouse: ReadOnlyWarehouse, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dashboard import reconciliation

    ref = {
        "previdencia": {
            "tolerancia_pct": 0.1,
            "competencias": {
                "2026-02": {
                    "VGBL": {"contribuicoes": 150.0, "resgates": 61.0, "pmbac": 1000.0, "pmbc": 50.0},
                    "PGBL": {"contribuicoes": 30.0, "pmbc": 7.0},
                }
            },
        }
    }
    path = tmp_path / "ref.json"
    path.write_text(json.dumps(ref), encoding="utf-8")
    monkeypatch.setattr(reconciliation, "REF_PATH", path)
    d = get_pension(segment_warehouse, period="2026-02")
    rows = {(r["group"], r["item"]): r for r in d["susep_reconciliation"]["rows"]}
    assert rows[("VGBL", "Contribuições")]["status"] == "ok"
    assert rows[("VGBL", "PMBC")]["status"] == "ok"
    # Resgates do VGBL somam 25 + 35 = 60 no sintético: 61 fica fora da tolerância de 0,1%
    assert rows[("VGBL", "Resgates")]["status"] == "divergente"
    # PMBC do PGBL não existe por produto na base SES
    assert rows[("PGBL", "PMBC")]["status"] == "fora_da_base"
    assert rows[("PGBL", "PMBC")]["ours"] is None


def test_reinsurance_cession_bridge_and_local_dre(segment_warehouse: ReadOnlyWarehouse) -> None:
    d = get_reinsurance(segment_warehouse, period="2026-02")
    k = d["kpis"]
    assert k["commission"] == pytest.approx(20.0)
    assert k["cession_result"] == pytest.approx(200.0 - 60.0 - 20.0)
    lad = k["local"]["dre_ladder"]
    # A abertura do técnico do ressegurador local vem da operação (quadros 327 e 329)
    assert lad["q23_seg_issued_premium"] == pytest.approx(200.0)
    assert "dre_net_income" in lad
    assert all("by_lob_group" in c for c in d["cessionaires"])


def test_reinsurance_reconciliation_shows_definition_gap(
    segment_warehouse: ReadOnlyWarehouse, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dashboard import reconciliation

    ref = {
        "resseguro": {
            "tolerancia_pct": 0.1,
            "competencias": {
                "2026-02": {
                    "premio_cedido": 200.0,
                    "premio_cedido_liquido": 150.0,
                    "cedido_locais_liquido": 108.0,
                    "aceitos_exterior_ate_agosto": 5.0,
                }
            },
        }
    }
    path = tmp_path / "ref.json"
    path.write_text(json.dumps(ref), encoding="utf-8")
    monkeypatch.setattr(reconciliation, "REF_PATH", path)
    d = get_reinsurance(segment_warehouse, period="2026-02")
    rows = {r["item"]: r for r in d["susep_reconciliation"]["rows"]}
    assert rows["premio_cedido"]["status"] == "ok"
    # Cedido 200 menos comissão 20 = 180: a SUSEP mede outro recorte, os dois valores aparecem
    assert rows["premio_cedido_liquido"]["ours"] == pytest.approx(180.0)
    assert rows["premio_cedido_liquido"]["status"] == "definicao_diferente"
    # Local 00077: cedido 120 menos comissão 12 = 108
    assert rows["cedido_locais_liquido"]["status"] == "ok"
    assert rows["aceitos_exterior_ate_agosto"]["status"] == "fora_da_base"
