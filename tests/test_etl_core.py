"""Unit and integration tests for Insurance Analytics ETL core modules."""

from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

import duckdb
import pytest

from etl.accounting import run_accounting_validation
from etl.catalog import generate_ses_catalog
from etl.cli import build_parser
from etl.download import compute_sha256, download_base_completa, extract_base_completa
from etl.ingest import ingest_bronze_layer, normalize_table_name
from etl.models import build_gold_models


def _create_synthetic_susep_csvs(extract_dir: Path) -> None:
    """Create minimal synthetic SUSEP CSVs covering all Bronze/Gold/Accounting paths."""
    extract_dir.mkdir(parents=True, exist_ok=True)

    (extract_dir / "Ses_campos.csv").write_text(
        "nuitem;noitem;nuquad;mercado;inivigencia;fimvigencia\n"
        "1039;     TOTAL DO ATIVO;22A;;199901;210001\n"
        "1600;     TOTAL DO PASSIVO;22P;;199901;210001\n"
        "3333;  PATRIMÔNIO LÍQUIDO;22P;;200301;210001\n"
        "3228;  PROVISÕES TÉCNICAS - SEGUROS;22P;;200301;210001\n"
        "518;(=) LUCRO LÍQUIDO / PREJUÍZO;23;;199901;210001\n"
        "4027;PRÊMIOS GANHOS;23;;200301;210001\n"
        "6331;(=) RESULTADO OPERACIONAL;23;;200801;210001\n"
        "6322;(+) RESULTADO FINANCEIRO;23;;200801;210001\n"
        "9990;CONTA ENCERRADA;22A;;200001;201012\n",
        encoding="cp1252",
    )

    (extract_dir / "SES_Balanco.csv").write_text(
        "coenti;damesano;cmpid;valor;seq;quadro\n"
        # Entity 00001: balanced in 202601 & 202602, cumulative YTD in Quadro 23
        "00001;202601;1039;1000,50;1;22A\n"
        "00001;202601;1600;1000,50;1;22P\n"
        "00001;202601;3333;300,50;2;22P\n"
        "00001;202601;3228;500,00;3;22P\n"
        "00001;202601;518;100,00;1;23\n"
        "00001;202601;4027;400,00;2;23\n"
        "00001;202601;6331;120,00;3;23\n"
        "00001;202601;6322;30,00;4;23\n"
        "00001;202602;1039;1200,00;1;22A\n"
        "00001;202602;1600;1200,00;1;22P\n"
        "00001;202602;3333;350,00;2;22P\n"
        "00001;202602;518;260,00;1;23\n"
        "00001;202602;4027;850,00;2;23\n"
        "00001;202602;6331;300,00;3;23\n"
        "00001;202602;6322;70,00;4;23\n"
        # Out-of-window account and unknown account for validity check
        "00001;202602;9990;10,00;9;22A\n"
        "00001;202602;88888;5,00;10;22A\n"
        # Entity 00002: deliberate mismatch of R$ 50.00
        "00002;202602;1039;500,00;1;22A\n"
        "00002;202602;1600;450,00;1;22P\n"
        "00002;202602;3333;150,00;2;22P\n",
        encoding="cp1252",
    )

    (extract_dir / "Ses_pl_margem.csv").write_text(
        "coenti;damesano;plajustado;margem;pl;AjustesContabeis;AjustesEconomicos;NovoPla;CMR\n"
        "00001;202602;280,00;0;350,00;-70,00;20,00;300,00;150,00\n"
        "00002;202602;80,00;0;150,00;-70,00;0;80,00;100,00\n",
        encoding="cp1252",
    )

    (extract_dir / "Ses_seguros.csv").write_text(
        "damesano;coenti;cogrupo;coramo;premio_direto;premio_de_seguros;premio_retido;"
        "premio_ganho;sinistro_direto;sinistro_retido;desp_com;premio_emitido2;"
        "premio_emitido_cap;despesa_resseguros;sinistro_ocorrido;receita_resseguro;"
        "sinistros_ocorridos_cap;recuperacao_sinistros_ocorridos_cap;rvne;conveniodpvat;consorciosefundos\n"
        "202506;00001;01001;0531;500,00;500,00;450,00;400,00;200,00;180,00;80,00;500,00;0;40,00;200,00;20,00;0;0;0;0;0\n"
        "202512;00001;01001;0531;500,00;500,00;450,00;400,00;200,00;180,00;80,00;500,00;0;40,00;200,00;20,00;0;0;0;0;0\n"
        "202601;00001;01001;0531;600,00;600,00;540,00;500,00;250,00;220,00;100,00;600,00;0;50,00;250,00;20,00;0;0;0;0;0\n"
        "202602;00001;01001;0531;1000,00;1000,00;900,00;800,00;400,00;360,00;160,00;1000,00;0;100,00;400,00;40,00;0;0;0;0;0\n"
        "202602;00002;01225;0531;400,00;400,00;360,00;0,00;100,00;90,00;80,00;400,00;0;0,00;100,00;0,00;0;0;0;0;0\n",
        encoding="cp1252",
    )

    (extract_dir / "Ses_cias.csv").write_text(
        "Coenti;Noenti;Cogrupo;Nogrupo\n"
        "00001     ;SEGURADORA ALFA S.A.;01001;GRUPO ALFA\n"
        "00002     ;SEGURADORA BETA S.A.;01225;INDEPENDENTE\n",
        encoding="cp1252",
    )

    (extract_dir / "Ses_grupos_economicos.csv").write_text(
        "damesano;coenti;noenti;cogrupo;nogrupo\n"
        "202602;00001;SEGURADORA ALFA S.A.;01001;GRUPO ALFA\n"
        "202602;00002;SEGURADORA BETA S.A.;01225;INDEPENDENTE\n",
        encoding="cp1252",
    )

    (extract_dir / "Ses_ramos.csv").write_text(
        "coramo;noramo\n"
        "0531      ;0531 - Automóvel - Casco\n",
        encoding="cp1252",
    )

    (extract_dir / "ses_gruposramos.csv").write_text(
        "GRAID;GRANOME;GRACODIGO\n"
        "5;Automóvel;05\n",
        encoding="cp1252",
    )

    # Headerless file (matches real SUSEP LimiteRetProxVig.csv)
    (extract_dir / "LimiteRetProxVig.csv").write_text(
        "00001     ;SEGURADORA ALFA S.A.;0531;2500000;202602\n",
        encoding="cp1252",
    )

    # SES_ValoresMovRamos.csv for Gross vs Net reinsurance (gracodigo || ramcodigo = 0531)
    (extract_dir / "SES_ValoresMovRamos.csv").write_text(
        "coenti;damesano;cmpid;ramcodigo;gracodigo;valor;seq;quadro\n"
        "00001;202506;12009;31;05;500,00;1;2\n"
        "00001;202506;12032;31;05;50,00;2;2\n"
        "00001;202506;12045;31;05;450,00;3;2\n"
        "00001;202506;12231;31;05;180,00;4;6\n"
        "00001;202512;12009;31;05;500,00;1;2\n"
        "00001;202512;12032;31;05;50,00;2;2\n"
        "00001;202512;12045;31;05;450,00;3;2\n"
        "00001;202512;12231;31;05;180,00;4;6\n"
        "00001;202601;12009;31;05;600,00;1;2\n"
        "00001;202601;12032;31;05;60,00;2;2\n"
        "00001;202601;12045;31;05;540,00;3;2\n"
        "00001;202601;12231;31;05;230,00;4;6\n"
        "00001;202602;12009;31;05;1000,00;1;2\n"
        "00001;202602;12032;31;05;100,00;2;2\n"
        "00001;202602;12045;31;05;900,00;3;2\n"
        "00001;202602;12231;31;05;360,00;4;6\n"
        "00002;202602;12009;31;05;400,00;1;2\n"
        "00002;202602;12032;31;05;40,00;2;2\n"
        "00002;202602;12045;31;05;360,00;3;2\n"
        "00002;202602;12231;31;05;100,00;4;6\n",
        encoding="cp1252",
    )


def test_download_local_fallback_and_extract(tmp_path: Path) -> None:
    source_zip = tmp_path / "source.zip"
    with zipfile.ZipFile(source_zip, "w") as zf:
        zf.writestr("Ses_diversos.csv", "descricao;valor\nTeste;1\n")

    target_zip = tmp_path / "raw" / "BaseCompleta.zip"
    manifest_path = tmp_path / "raw" / "download_manifest.json"

    manifest = download_base_completa(
        target_path=target_zip,
        manifest_path=manifest_path,
        local_fallback=source_zip,
        force=True,
    )
    assert manifest.local_fallback_used is True
    assert manifest.sha256 == compute_sha256(target_zip)
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["sha256"] == manifest.sha256

    extracted = extract_base_completa(zip_path=target_zip, extract_dir=tmp_path / "extracted")
    assert len(extracted) == 1
    assert extracted[0].name == "Ses_diversos.csv"


def test_catalog_generation(tmp_path: Path) -> None:
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)

    csv_out = tmp_path / "docs_susep" / "catalogo_contas_ses.csv"
    md_out = tmp_path / "docs_susep" / "catalogo_contas_ses.md"
    summary = generate_ses_catalog(
        campos_csv_path=extract_dir / "Ses_campos.csv",
        output_csv_path=csv_out,
        output_md_path=md_out,
    )

    assert summary.counts_by_quadro["22A"] == 2
    assert summary.counts_by_quadro["22P"] == 3
    assert summary.counts_by_quadro["23"] == 4
    assert summary.counts_by_quadro["SOLVENCIA"] == 8
    assert csv_out.exists()
    assert md_out.exists()

    with csv_out.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == summary.total_rows
    assert all(r["country_code"] == "BR" and r["regulator"] == "SUSEP" for r in rows)


def test_bronze_gold_and_accounting_pipeline(tmp_path: Path) -> None:
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    db_path = tmp_path / "warehouse" / "test.duckdb"
    parquet_dir = tmp_path / "warehouse" / "parquet"

    ingested = ingest_bronze_layer(
        extract_dir=extract_dir,
        db_path=db_path,
        parquet_dir=parquet_dir,
        export_parquet=True,
    )
    assert len(ingested) == 10
    assert (parquet_dir / "bronze" / "ses_balanco.parquet").exists()
    assert (parquet_dir / "bronze" / "limiteretproxvig.parquet").exists()

    gold = build_gold_models(db_path=db_path, parquet_dir=parquet_dir, export_parquet=True)
    assert gold.gold_balance_sheet == 3
    assert gold.gold_income_statement == 2
    assert gold.gold_dre_entity_periods == 2
    assert gold.gold_solvency == 2
    assert gold.gold_insurance_operations == 5
    assert gold.gold_lob_monthly == 5
    assert gold.gold_lob_yearly == 3
    assert gold.gold_lob_reference_periods == 5  # 2025-06, 2025-12, 2026-01, 2026-02 (x2 entities)

    with duckdb.connect(str(db_path), read_only=True) as con:
        # Check LatAm metadata
        meta = con.execute(
            "SELECT DISTINCT country_code, regulator, currency, reporting_standard "
            "FROM gold.gold_balance_sheet"
        ).fetchone()
        assert meta == ("BR", "SUSEP", "BRL", "BR_SUSEP")

        # Check DRE monthly de-cumulation (Jan = 100, Feb YTD = 260 -> Feb monthly = 160)
        dre_rows = con.execute(
            "SELECT reference_month, net_income_monthly, net_income_ytd "
            "FROM gold.gold_income_statement WHERE coenti = '00001' ORDER BY reference_month"
        ).fetchall()
        assert dre_rows == [
            ("202601", pytest.approx(100.0), pytest.approx(100.0)),
            ("202602", pytest.approx(160.0), pytest.approx(260.0)),
        ]

        # Check Solvency ratio (00001: 300/150 = 2.0 compliant; 00002: 80/100 = 0.8 non-compliant)
        solv_rows = con.execute(
            "SELECT coenti, pla, cmr, solvency_ratio, is_compliant "
            "FROM gold.gold_solvency ORDER BY coenti"
        ).fetchall()
        assert solv_rows[0] == ("00001", pytest.approx(300.0), pytest.approx(150.0), pytest.approx(2.0), True)
        assert solv_rows[1] == ("00002", pytest.approx(80.0), pytest.approx(100.0), pytest.approx(0.8), False)

        # Check Insurance Operations ratios (loss_ratio = 400/800 = 0.5, commission_ratio = 160/800 = 0.2)
        ops = con.execute(
            "SELECT loss_ratio, commission_ratio, lob_group_name "
            "FROM gold.gold_insurance_operations WHERE coenti = '00001' AND reference_month = '202602'"
        ).fetchone()
        assert ops[0] == pytest.approx(0.5)
        assert ops[1] == pytest.approx(0.2)
        assert ops[2] == "Automóvel"

        # Check LoB Yearly Analytics (unified Combined Ratio = loss + commercial + other):
        # Entity 00001 (2026): issued=1600, earned=1300, claims=650 (50%), comm=260 (20%),
        #               other_expenses=(150-60)=90 (6.9231%), combined=76.9231%,
        #               rev=1360, exp=1060, underwriting=300, technical_margin=23.0769%
        #               (combined + technical_margin == 100.0%)
        # Entity 00002 (2026): issued=400, earned=0 -> loss_ratio_pct IS NULL (zero-denominator guard)
        # Market share total & LoB: 00001=80%, 00002=20%, sum=100%
        lob_yr = con.execute(
            "SELECT coenti, issued_premium, earned_premiums, total_revenues, total_expenses, "
            "underwriting_result, loss_ratio_pct, commercial_expense_ratio_pct, "
            "other_expense_ratio_pct, combined_ratio_pct, technical_margin_pct, "
            "market_share_total_pct, market_share_lob_pct, market_share_lob_group_pct "
            "FROM gold.gold_lob_yearly WHERE reference_year = '2026' ORDER BY coenti"
        ).fetchall()
        assert len(lob_yr) == 2
        assert lob_yr[0] == (
            "00001",
            pytest.approx(1600.0),
            pytest.approx(1300.0),
            pytest.approx(1360.0),
            pytest.approx(1060.0),
            pytest.approx(300.0),
            pytest.approx(50.0),
            pytest.approx(20.0),
            pytest.approx(90.0 / 1300.0 * 100.0),
            pytest.approx(1000.0 / 1300.0 * 100.0),
            pytest.approx(300.0 / 1300.0 * 100.0),
            pytest.approx(80.0),
            pytest.approx(80.0),
            pytest.approx(80.0),
        )
        assert lob_yr[0][9] + lob_yr[0][10] == pytest.approx(100.0)
        assert lob_yr[1][0] == "00002"
        assert lob_yr[1][6] is None  # zero earned_premiums guard
        assert lob_yr[0][11] + lob_yr[1][11] == pytest.approx(100.0)
        assert lob_yr[0][12] + lob_yr[1][12] == pytest.approx(100.0)
        assert lob_yr[0][13] + lob_yr[1][13] == pytest.approx(100.0)

        # Check gold_lob_reference_periods (all monthly YTD >= 2015-01 incl. is_df_audit_base)
        ref_periods = con.execute(
            "SELECT period_id, period_type, is_df_audit_base, year, ref_month, ref_anomes, "
            "ROUND(SUM(issued_premium), 2), ROUND(SUM(market_share_total_pct), 4), "
            "ROUND(SUM(retained_issued_premium), 2), ROUND(SUM(net_market_share_total_pct), 4) "
            "FROM gold.gold_lob_reference_periods "
            "GROUP BY 1, 2, 3, 4, 5, 6 ORDER BY ref_anomes"
        ).fetchall()
        assert ref_periods == [
            ("2025-06", "JUN_6M", True, "2025", "06", "202506", 500.0, 100.0, 450.0, 100.0),
            ("2025-12", "DEC_12M", True, "2025", "12", "202512", 1000.0, 100.0, 900.0, 100.0),
            ("2026-01", "YTD_MM", False, "2026", "01", "202601", 600.0, 100.0, 540.0, 100.0),
            ("2026-02", "YTD_MM", False, "2026", "02", "202602", 2000.0, 100.0, 1800.0, 100.0),
        ]

        # Check Pure Gross -> Reinsurance Bridge -> Net separation on Entity 00001 in 2026:
        gn = con.execute(
            "SELECT gross_issued_premium, ceded_reinsurance_premium, retained_issued_premium, "
            "retention_ratio_pct, gross_earned_premium, ceded_earned_reinsurance_expense, "
            "net_earned_premium, gross_incurred_claims, ceded_claims_recovered, "
            "net_incurred_claims, gross_contribution_margin, reinsurance_net_impact, "
            "net_contribution_margin, gross_combined_ratio_pct, gross_contribution_margin_pct, "
            "net_combined_ratio_pct, net_contribution_margin_pct "
            "FROM gold.gold_lob_yearly WHERE reference_year = '2026' AND coenti = '00001'"
        ).fetchone()
        assert gn == (
            pytest.approx(1600.0),
            pytest.approx(160.0),
            pytest.approx(1440.0),
            pytest.approx(90.0),
            pytest.approx(1300.0),
            pytest.approx(150.0),
            pytest.approx(1150.0),
            pytest.approx(650.0),
            pytest.approx(60.0),
            pytest.approx(590.0),
            pytest.approx(390.0),
            pytest.approx(-90.0),
            pytest.approx(300.0),
            pytest.approx(70.0),
            pytest.approx(30.0),
            pytest.approx(850.0 / 1150.0 * 100.0),
            pytest.approx(300.0 / 1150.0 * 100.0),
        )
        assert gn[13] + gn[14] == pytest.approx(100.0)
        assert gn[15] + gn[16] == pytest.approx(100.0)
        assert gn[10] + gn[11] == pytest.approx(gn[12])

        # Check Individual DRE Ladder + Annualized ROI (00001 in 2026-02: month_num=2 -> factor=6.0)
        # dre_net_income = 260, closing_equity = 350 -> avg_equity = 350 -> roi = (260*6)/350*100
        dre_row = con.execute(
            "SELECT period_id, is_df_audit_base, dre_technical_result, dre_financial_result, "
            "dre_operating_result, dre_net_income, avg_equity, annualization_factor, roi_annualized_pct "
            "FROM gold.gold_dre_entity_periods WHERE coenti = '00001' AND period_id = '2026-02'"
        ).fetchone()
        assert dre_row == (
            "2026-02",
            False,
            pytest.approx(230.0),
            pytest.approx(70.0),
            pytest.approx(300.0),
            pytest.approx(260.0),
            pytest.approx(350.0),
            pytest.approx(6.0),
            pytest.approx((260.0 * 6.0) / 350.0 * 100.0),
        )

    audit = run_accounting_validation(db_path=db_path, tolerance=1.0)
    assert audit.total_entity_months_checked == 3
    assert audit.balanced_count == 2
    assert audit.mismatch_count == 1
    assert audit.max_abs_diff == pytest.approx(50.0)
    assert audit.validity_out_of_window_rows == 1
    assert audit.validity_unknown_account_rows == 1
    assert audit.solvency_compliant_rows == 1
    assert audit.solvency_non_compliant_rows == 1
    assert audit.gross_reinsurance_periods_checked == 4
    assert audit.gross_reinsurance_reconciled_periods == 4
    assert audit.dre_ladder_max_residual == pytest.approx(0.0)


def test_capitalization_premium_enters_issued_premium_except_vgbl(tmp_path: Path) -> None:
    """premio_emitido_cap entra no prêmio emitido bruto, exceto nos ramos de VGBL (Nota 2026-12)."""
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    zeros = ";".join(["0"] * 3)  # rvne;conveniodpvat;consorciosefundos
    with (extract_dir / "Ses_seguros.csv").open("a", encoding="cp1252") as fh:
        # 00001, Vida individual (1391): tudo em capitalização, sem VMR -> retido pelo emitido
        fh.write(f"202602;00001;01001;1391;0;0;0;0,00;0;0;0;0,00;300,00;0,00;0,00;0,00;0;0;{zeros}\n")
        # 00002, Vida individual (1391): parte em premio_emitido2, parte em capitalização, com VMR
        fh.write(f"202602;00002;01225;1391;0;0;0;100,00;0;0;0;100,00;200,00;0,00;0,00;0,00;0;0;{zeros}\n")
        # 00001, VGBL (1392): fica fora do prêmio de seguros
        fh.write(f"202602;00001;01001;1392;0;0;0;0,00;0;0;0;0,00;1000,00;0,00;0,00;0,00;0;0;{zeros}\n")
    with (extract_dir / "SES_ValoresMovRamos.csv").open("a", encoding="cp1252") as fh:
        fh.write("00002;202602;12009;91;13;100,00;1;2\n")
        fh.write("00002;202602;12032;91;13;10,00;2;2\n")
        fh.write("00002;202602;12045;91;13;90,00;3;2\n")

    db_path = tmp_path / "warehouse" / "test.duckdb"
    parquet_dir = tmp_path / "warehouse" / "parquet"
    ingest_bronze_layer(extract_dir=extract_dir, db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)
    build_gold_models(db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)

    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(
            "SELECT coenti, coramo, gross_issued_premium, issued_premium_cap_included, "
            "retained_issued_premium, retention_ratio_pct, gross_earned_premium "
            "FROM gold.gold_lob_monthly WHERE coramo IN ('1391', '1392') ORDER BY coramo, coenti"
        ).fetchall()
    assert rows == [
        ("00001", "1391", pytest.approx(300.0), pytest.approx(300.0), pytest.approx(300.0), pytest.approx(100.0), pytest.approx(0.0)),
        ("00002", "1391", pytest.approx(300.0), pytest.approx(200.0), pytest.approx(290.0), pytest.approx(290.0 / 3.0), pytest.approx(100.0)),
        ("00001", "1392", pytest.approx(0.0), pytest.approx(0.0), pytest.approx(0.0), None, pytest.approx(0.0)),
    ]

    # A conciliação com o VMR 12009/12045 desconta a parcela de capitalização e continua batida.
    audit = run_accounting_validation(db_path=db_path, tolerance=1.0)
    assert audit.gross_reinsurance_periods_checked == 4
    assert audit.gross_reinsurance_reconciled_periods == 4


def test_ramo_0234_goes_to_petroleo_macro(tmp_path: Path) -> None:
    """0234 (Riscos de Petróleo, run-off) fica no macro-ramo 17 - Petróleo, junto do 1734."""
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    with (extract_dir / "Ses_ramos.csv").open("a", encoding="cp1252") as fh:
        fh.write("0234      ;0234 - RISCOS DE PETRÓLEO(RUN OFF)\n")
        fh.write("0272      ;0272 - RISCOS NUCLEARES(RUN OFF)\n")
        fh.write("1734      ;1734 - Riscos de Petróleo\n")
    with (extract_dir / "ses_gruposramos.csv").open("a", encoding="cp1252") as fh:
        fh.write("2;Riscos Especiais;02\n")
        fh.write("17;Petróleo;17\n")

    db_path = tmp_path / "warehouse" / "test.duckdb"
    parquet_dir = tmp_path / "warehouse" / "parquet"
    ingest_bronze_layer(extract_dir=extract_dir, db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)
    build_gold_models(db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)

    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = dict(con.execute(
            "SELECT coramo, lob_group_code FROM gold.dim_lines_of_business WHERE coramo IN ('0234', '0272', '1734')"
        ).fetchall())
    assert rows == {"0234": "17", "0272": "02", "1734": "17"}


def test_reinsurance_commission_moves_from_acquisition_to_ceded(tmp_path: Path) -> None:
    """Comissão de resseguro (Q23, cmpid 11324): rateada por ramo, reduz a aquisição retida e o
    prêmio ganho retido. A margem retida não muda e o total rateado fecha com o Quadro 23."""
    extract_dir = tmp_path / "extracted"
    _create_synthetic_susep_csvs(extract_dir)
    zeros = ";".join(["0"] * 3)
    with (extract_dir / "Ses_seguros.csv").open("a", encoding="cp1252") as fh:
        # 00001, segundo ramo em fev/2026 com despesa de resseguro 3x maior que o 0531
        fh.write(f"202602;00001;01001;0532;0;0;0;600,00;0;0;90,00;0;0;300,00;0;0;0;0;{zeros}\n")
    with (extract_dir / "SES_Balanco.csv").open("a", encoding="cp1252") as fh:
        # Quadro 23 é acumulado no ano: 10 em jan e 25 em fev (15 no mês de fevereiro)
        fh.write("00001;202601;11324;10,00;5;23\n")
        fh.write("00001;202602;11324;25,00;5;23\n")

    db_path = tmp_path / "warehouse" / "test.duckdb"
    parquet_dir = tmp_path / "warehouse" / "parquet"
    ingest_bronze_layer(extract_dir=extract_dir, db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)
    build_gold_models(db_path=db_path, parquet_dir=parquet_dir, export_parquet=False)

    with duckdb.connect(str(db_path), read_only=True) as con:
        monthly = con.execute(
            "SELECT reference_month, coramo, reinsurance_commission_recovered, net_commission_expense, "
            "ceded_earned_reinsurance_expense, net_earned_premium, net_contribution_margin, "
            "gross_earned_premium - net_incurred_claims - net_commission_expense - gross_other_cap_net "
            "- (reinsurance_expense + reinsurance_commission_recovered) "
            "FROM gold.gold_lob_monthly WHERE coenti = '00001' AND reference_month >= '202601' "
            "ORDER BY reference_month, coramo"
        ).fetchall()
        ytd = con.execute(
            "SELECT SUM(reinsurance_commission_recovered), SUM(net_commission_expense), "
            "SUM(gross_commission_expense) FROM gold.gold_lob_reference_periods "
            "WHERE coenti = '00001' AND period_id = '2026-02'"
        ).fetchone()

    jan, feb_0531, feb_0532 = monthly
    assert jan[2] == pytest.approx(10.0)
    assert feb_0531[2] == pytest.approx(3.75)
    assert feb_0532[2] == pytest.approx(11.25)
    assert feb_0531[3] == pytest.approx(160.0 - 3.75)
    assert feb_0531[4] == pytest.approx(103.75)
    assert feb_0531[5] == pytest.approx(800.0 - 103.75)
    # A margem retida fecha pelo caminho novo (comissão fora da aquisição e dentro da cessão).
    for row in monthly:
        assert row[7] == pytest.approx(row[6])
    # O rateio do ano fecha com o acumulado do Quadro 23.
    assert ytd[0] == pytest.approx(25.0)
    assert ytd[1] == pytest.approx(ytd[2] - 25.0)


def test_normalize_table_name_and_cli_subcommands() -> None:
    assert normalize_table_name("SES_Balanco.csv") == "ses_balanco"
    assert normalize_table_name("LimiteRetProxVig.csv") == "limiteretproxvig"

    parser = build_parser()
    for cmd in ("download", "catalog", "ingest", "models", "validate", "groups", "export", "all"):
        ns = parser.parse_args([cmd])
        assert ns.command == cmd
