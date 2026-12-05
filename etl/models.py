"""Gold analytical models (v1) for Insurance Analytics (Brazil SUSEP/SES, LatAm-extensible)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from etl.config import DEFAULT_MARKET, DUCKDB_PATH, PARQUET_DIR, MarketMetadata
from etl.segments import build_segment_models


@dataclass
class GoldModelsSummary:
    """Row counts for all materialized Gold analytical tables."""

    dim_accounts: int
    dim_entities: int
    dim_lines_of_business: int
    gold_balance_sheet: int
    gold_income_statement: int
    gold_dre_entity_periods: int
    gold_solvency: int
    gold_insurance_operations: int
    gold_lob_monthly: int
    gold_lob_yearly: int
    gold_lob_reference_periods: int
    gold_pension_monthly: int = 0
    gold_pension_uf_monthly: int = 0
    gold_reinsurance_cessions_monthly: int = 0
    gold_reinsurer_operations_monthly: int = 0


def _sql_str(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


# Ramos de acumulação (VGBL/VAGP/VRGP/VRSA/VRID/VDR, inclusive run-off). Ficam fora do
# prêmio de seguros, como no Painel de Inteligência da SUSEP. O prêmio emitido em regime
# de capitalização (premio_emitido_cap) dos demais ramos de pessoas (vida individual,
# dotais, doenças graves) entra no prêmio emitido bruto. Conferido em 04/12/2026:
# pessoas passa de -23,5% para +0,4% contra o painel da SUSEP.
ACCUMULATION_RAMOS: tuple[str, ...] = ("0992", "0994", "1392")
ACCUMULATION_RAMOS_SQL = ", ".join(_sql_str(c) for c in ACCUMULATION_RAMOS)


def build_gold_models(
    db_path: Path = DUCKDB_PATH,
    parquet_dir: Path = PARQUET_DIR,
    export_parquet: bool = True,
    market: MarketMetadata = DEFAULT_MARKET,
) -> GoldModelsSummary:
    """Build all Gold dimensions, analytical tables, views, and Parquet exports."""
    db_path = Path(db_path)
    parquet_dir = Path(parquet_dir)
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB warehouse not found: {db_path}")

    parquet_gold_dir = parquet_dir / "gold"
    if export_parquet:
        parquet_gold_dir.mkdir(parents=True, exist_ok=True)

    cc = _sql_str(market.country_code)
    reg = _sql_str(market.regulator)
    cur = _sql_str(market.currency)
    std = _sql_str(market.reporting_standard)

    with duckdb.connect(str(db_path)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS gold")

        # 1. Dimensions
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.dim_accounts AS
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {std} AS reporting_standard,
                TRIM(nuquad) AS quadro,
                TRIM(nuitem) AS account_id,
                TRIM(noitem) AS account_name,
                LENGTH(RTRIM(noitem)) - LENGTH(TRIM(noitem)) AS indent_level,
                COALESCE(NULLIF(TRIM(mercado), ''), 'TODOS') AS mercado,
                TRIM(inivigencia) AS inivigencia,
                TRIM(fimvigencia) AS fimvigencia,
                (TRIM(fimvigencia) >= '202601') AS is_active
            FROM bronze.ses_campos
            """
        )

        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.dim_lines_of_business AS
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                TRIM(r.coramo) AS coramo,
                TRIM(r.noramo) AS line_of_business_name,
                LPAD(TRIM(g.gracodigo), 2, '0') AS lob_group_code,
                TRIM(g.granome) AS lob_group_name
            FROM bronze.ses_ramos r
            -- O macro-ramo é o prefixo do código do ramo, com uma exceção: 0234 (Riscos de
            -- Petróleo, run-off de Riscos Especiais) vai para 17 - Petróleo, junto do ramo ativo 1734.
            LEFT JOIN bronze.ses_gruposramos g
                ON (CASE WHEN TRIM(r.coramo) = '0234' THEN '17' ELSE LEFT(TRIM(r.coramo), 2) END)
                   = LPAD(TRIM(g.gracodigo), 2, '0')
            """
        )

        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.dim_entities AS
            WITH latest_grp AS (
                SELECT
                    coenti,
                    noenti,
                    cogrupo,
                    nogrupo,
                    damesano,
                    ROW_NUMBER() OVER (PARTITION BY coenti ORDER BY damesano DESC) AS rn
                FROM bronze.ses_grupos_economicos
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                LPAD(TRIM(c.coenti), 5, '0') AS coenti,
                COALESCE(NULLIF(TRIM(c.noenti), ''), TRIM(g.noenti)) AS entity_name,
                COALESCE(NULLIF(TRIM(g.cogrupo), ''), NULLIF(TRIM(c.cogrupo), '')) AS official_cogrupo,
                COALESCE(NULLIF(TRIM(g.nogrupo), ''), NULLIF(TRIM(c.nogrupo), '')) AS official_nogrupo,
                g.damesano AS latest_group_month
            FROM bronze.ses_cias c
            LEFT JOIN latest_grp g
                ON LPAD(TRIM(c.coenti), 5, '0') = LPAD(TRIM(g.coenti), 5, '0')
                AND g.rn = 1
            """
        )

        # 2. Gold Model 1: Balance Sheet (Quadros 22A Ativo, 22P Passivo/PL) monthly by entity
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_balance_sheet AS
            WITH agg AS (
                SELECT
                    damesano AS reference_month,
                    LPAD(coenti, 5, '0') AS coenti,
                    SUM(CASE WHEN quadro = '22A' AND cmpid = '1039' THEN valor END) AS total_assets,
                    SUM(CASE WHEN quadro = '22P' AND cmpid = '1600' THEN valor END) AS total_liabilities_and_equity,
                    SUM(CASE WHEN quadro = '22P' AND cmpid IN ('3333', '1555') THEN valor END) AS total_equity,
                    SUM(
                        CASE
                            WHEN quadro = '22P' AND cmpid IN (
                                '3228', '3251', '3268', '3291', '3306',
                                '3319', '6100', '6125', '13740', '13745'
                            ) THEN valor
                            ELSE 0.0
                        END
                    ) AS technical_provisions
                FROM bronze.ses_balanco
                WHERE quadro IN ('22A', '22P')
                  AND damesano >= '199901'
                  AND cmpid IN (
                      '1039', '1600', '3333', '1555',
                      '3228', '3251', '3268', '3291', '3306',
                      '3319', '6100', '6125', '13740', '13745'
                  )
                GROUP BY damesano, LPAD(coenti, 5, '0')
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                reference_month,
                coenti,
                total_assets,
                total_liabilities_and_equity,
                total_equity,
                CASE
                    WHEN total_liabilities_and_equity IS NOT NULL
                    THEN total_liabilities_and_equity - COALESCE(total_equity, 0.0)
                    ELSE NULL
                END AS total_liabilities,
                technical_provisions,
                CASE
                    WHEN total_assets IS NOT NULL AND total_liabilities_and_equity IS NOT NULL
                    THEN total_assets - total_liabilities_and_equity
                    ELSE NULL
                END AS balance_diff,
                CASE
                    WHEN total_assets IS NOT NULL AND total_liabilities_and_equity IS NOT NULL
                    THEN ABS(total_assets - total_liabilities_and_equity) <= 1.0
                    ELSE NULL
                END AS is_balanced
            FROM agg
            WHERE total_assets IS NOT NULL OR total_liabilities_and_equity IS NOT NULL
            ORDER BY reference_month, coenti
            """
        )

        # Line-level analytical view for Balance Sheet (Quadros 22A & 22P)
        con.execute(
            f"""
            CREATE OR REPLACE VIEW gold.fact_balance_sheet_lines AS
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                b.damesano AS reference_month,
                LPAD(b.coenti, 5, '0') AS coenti,
                b.quadro,
                b.cmpid AS account_id,
                a.account_name,
                a.indent_level,
                b.valor AS amount
            FROM bronze.ses_balanco b
            LEFT JOIN gold.dim_accounts a
                ON b.quadro = a.quadro
                AND b.cmpid = a.account_id
                AND b.damesano BETWEEN a.inivigencia AND a.fimvigencia
            WHERE b.quadro IN ('22A', '22P')
            """
        )

        # 3. Gold Model 2: Income Statement / DRE (Quadro 23) monthly & YTD by entity
        # Note: SUSEP Quadro 23 values are published as cumulative Year-to-Date (YTD).
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_income_statement AS
            WITH ytd AS (
                SELECT
                    damesano AS reference_month,
                    LEFT(damesano, 4) AS ref_year,
                    RIGHT(damesano, 2) AS ref_month_num,
                    LPAD(coenti, 5, '0') AS coenti,
                    SUM(CASE WHEN cmpid IN ('518', '6579') THEN valor END) AS net_income_ytd,
                    SUM(CASE WHEN cmpid IN ('4027', '6565', '527') THEN valor END) AS earned_premiums_ytd,
                    SUM(CASE WHEN cmpid IN ('6331', '6573', '555') THEN valor END) AS operating_result_ytd,
                    SUM(CASE WHEN cmpid IN ('6322', '6571', '541') THEN valor END) AS financial_result_ytd
                FROM bronze.ses_balanco
                WHERE quadro = '23'
                  AND damesano >= '199901'
                  AND cmpid IN ('518', '6579', '4027', '6565', '527', '6331', '6573', '555', '6322', '6571', '541')
                GROUP BY damesano, LEFT(damesano, 4), RIGHT(damesano, 2), LPAD(coenti, 5, '0')
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                reference_month,
                coenti,
                CASE
                    WHEN ref_month_num = '01' THEN net_income_ytd
                    ELSE net_income_ytd - COALESCE(
                        LAG(net_income_ytd) OVER (PARTITION BY coenti, ref_year ORDER BY reference_month),
                        0.0
                    )
                END AS net_income_monthly,
                net_income_ytd,
                CASE
                    WHEN ref_month_num = '01' THEN earned_premiums_ytd
                    ELSE earned_premiums_ytd - COALESCE(
                        LAG(earned_premiums_ytd) OVER (PARTITION BY coenti, ref_year ORDER BY reference_month),
                        0.0
                    )
                END AS earned_premiums_monthly,
                earned_premiums_ytd,
                CASE
                    WHEN ref_month_num = '01' THEN operating_result_ytd
                    ELSE operating_result_ytd - COALESCE(
                        LAG(operating_result_ytd) OVER (PARTITION BY coenti, ref_year ORDER BY reference_month),
                        0.0
                    )
                END AS operating_result_monthly,
                operating_result_ytd,
                CASE
                    WHEN ref_month_num = '01' THEN financial_result_ytd
                    ELSE financial_result_ytd - COALESCE(
                        LAG(financial_result_ytd) OVER (PARTITION BY coenti, ref_year ORDER BY reference_month),
                        0.0
                    )
                END AS financial_result_monthly,
                financial_result_ytd
            FROM ytd
            WHERE net_income_ytd IS NOT NULL
               OR earned_premiums_ytd IS NOT NULL
               OR operating_result_ytd IS NOT NULL
            ORDER BY reference_month, coenti
            """
        )

        # Line-level analytical view for Income Statement (Quadro 23) with monthly & YTD
        con.execute(
            f"""
            CREATE OR REPLACE VIEW gold.fact_income_statement_lines AS
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                b.damesano AS reference_month,
                LPAD(b.coenti, 5, '0') AS coenti,
                b.cmpid AS account_id,
                a.account_name,
                a.indent_level,
                b.valor AS ytd_amount,
                CASE
                    WHEN RIGHT(b.damesano, 2) = '01' THEN b.valor
                    ELSE b.valor - COALESCE(
                        LAG(b.valor) OVER (
                            PARTITION BY LPAD(b.coenti, 5, '0'), b.cmpid, LEFT(b.damesano, 4)
                            ORDER BY b.damesano
                        ),
                        0.0
                    )
                END AS monthly_amount
            FROM bronze.ses_balanco b
            LEFT JOIN gold.dim_accounts a
                ON a.quadro = '23'
                AND b.cmpid = a.account_id
                AND b.damesano BETWEEN a.inivigencia AND a.fimvigencia
            WHERE b.quadro = '23'
            """
        )

        # 4. Gold Model 3: Solvency (Ses_pl_margem: PLA, CMR, Solvency Ratio)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_solvency AS
            WITH base AS (
                SELECT
                    damesano AS reference_month,
                    LPAD(coenti, 5, '0') AS coenti,
                    pl,
                    ajustescontabeis AS accounting_adjustments,
                    plajustado AS pla_legacy,
                    ajusteseconomicos AS economic_adjustments,
                    novopla AS novo_pla,
                    CASE
                        WHEN damesano >= '201501' AND novopla IS NOT NULL AND novopla <> 0 THEN novopla
                        WHEN novopla IS NOT NULL AND novopla <> 0 THEN novopla
                        ELSE plajustado
                    END AS pla,
                    margem AS margin_legacy,
                    cmr
                FROM bronze.ses_pl_margem
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                reference_month,
                coenti,
                pl,
                accounting_adjustments,
                pla_legacy,
                economic_adjustments,
                novo_pla,
                pla,
                margin_legacy,
                cmr,
                CASE WHEN cmr > 0 THEN pla / cmr ELSE NULL END AS solvency_ratio,
                CASE WHEN pla IS NOT NULL AND cmr IS NOT NULL THEN pla - cmr ELSE NULL END AS solvency_surplus,
                CASE WHEN cmr > 0 AND pla IS NOT NULL THEN (pla >= cmr) ELSE NULL END AS is_compliant
            FROM base
            ORDER BY reference_month, coenti
            """
        )

        # 5. Gold Model 4: Insurance Operations by Line of Business (SES_Seguros)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_insurance_operations AS
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                s.damesano AS reference_month,
                LPAD(s.coenti, 5, '0') AS coenti,
                LPAD(s.cogrupo, 5, '0') AS cogrupo,
                s.coramo,
                lob.line_of_business_name,
                lob.lob_group_code,
                lob.lob_group_name,
                s.premio_direto AS direct_premiums,
                s.premio_de_seguros AS insurance_premiums,
                s.premio_retido AS retained_premiums,
                s.premio_ganho AS earned_premiums,
                s.sinistro_direto AS direct_claims,
                s.sinistro_retido AS retained_claims,
                s.sinistro_ocorrido AS incurred_claims,
                s.desp_com AS commission_expense,
                s.despesa_resseguros AS reinsurance_expense,
                s.receita_resseguro AS reinsurance_revenue,
                CASE
                    WHEN s.premio_ganho > 0 THEN s.sinistro_ocorrido / s.premio_ganho
                    ELSE NULL
                END AS loss_ratio,
                CASE
                    WHEN s.premio_ganho > 0 THEN s.desp_com / s.premio_ganho
                    ELSE NULL
                END AS commission_ratio
            FROM bronze.ses_seguros s
            LEFT JOIN gold.dim_lines_of_business lob
                ON TRIM(s.coramo) = lob.coramo
            ORDER BY s.damesano, LPAD(s.coenti, 5, '0'), s.coramo
            """
        )

        # 6. Gold Model 5: LoB Monthly Analytics (Entity x Month x Ramo / Macro-Ramo)
        # Official SUSEP definitions from Documentacao_das_tabelas.rtf (Ses_seguros.csv + SES_ValoresMovRamos.csv):
        # - premio_emitido2 (post-201312): Premios Emitidos bruto de resseguro (matches cmpid 12009)
        # - premio_emitido_cap: Premios Emitidos em regime de capitalizacao. Somado ao premio emitido
        #   bruto fora dos ramos de acumulacao (ACCUMULATION_RAMOS), como no Painel da SUSEP.
        #   Nao esta no cmpid 12009/12045 nem no premio_ganho (ver Nota Explicativa 2026-12).
        # - cmpid 12032 (SES_ValoresMovRamos): Premios de Resseguro Cedidos (join key: gracodigo || ramcodigo = coramo)
        # - cmpid 12045 (SES_ValoresMovRamos): Premios Retidos
        # - premio_ganho: Premio Ganho bruto de resseguro; net_earned_premium = premio_ganho - despesa_resseguros
        # - sinistro_ocorrido: Sinistros Ocorridos bruto; net_incurred_claims = sinistro_ocorrido - receita_resseguro (matches cmpid 12231)
        # - desp_com: Despesa Comercial (aquisicao/comissoes)
        has_vmr = (
            con.execute(
                """
                SELECT COUNT(*)
                FROM information_schema.tables
                WHERE table_schema = 'bronze' AND table_name = 'ses_valoresmovramos'
                """
            ).fetchone()[0]
            > 0
        )
        vmr_cte = (
            """
            vmr AS (
                SELECT
                    LPAD(TRIM(coenti), 5, '0') AS coenti,
                    TRIM(damesano) AS reference_month,
                    LPAD(TRIM(gracodigo), 2, '0') || LPAD(TRIM(ramcodigo), 2, '0') AS coramo,
                    SUM(CASE WHEN cmpid = '12032' THEN TRY_CAST(REPLACE(valor, ',', '.') AS DOUBLE) END) AS ceded_12032,
                    SUM(CASE WHEN cmpid = '12045' THEN TRY_CAST(REPLACE(valor, ',', '.') AS DOUBLE) END) AS retained_12045
                FROM bronze.ses_valoresmovramos
                WHERE cmpid IN ('12032', '12045')
                GROUP BY 1, 2, 3
            ),
            """
            if has_vmr
            else """
            vmr AS (
                SELECT
                    CAST(NULL AS VARCHAR) AS coenti,
                    CAST(NULL AS VARCHAR) AS reference_month,
                    CAST(NULL AS VARCHAR) AS coramo,
                    CAST(NULL AS DOUBLE) AS ceded_12032,
                    CAST(NULL AS DOUBLE) AS retained_12045
                WHERE FALSE
            ),
            """
        )

        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_lob_monthly AS
            WITH {vmr_cte}
            seg_base AS (
                SELECT
                    s.damesano AS reference_month,
                    LEFT(s.damesano, 4) AS reference_year,
                    LPAD(s.coenti, 5, '0') AS coenti,
                    TRIM(s.coramo) AS coramo,
                    lob.line_of_business_name,
                    lob.lob_group_code,
                    lob.lob_group_name,
                    SUM(
                        CASE
                            WHEN s.damesano >= '201312'
                            THEN COALESCE(s.premio_emitido2, s.premio_de_seguros, s.premio_direto, 0.0)
                                 + CASE WHEN TRIM(s.coramo) NOT IN ({ACCUMULATION_RAMOS_SQL})
                                        THEN COALESCE(s.premio_emitido_cap, 0.0) ELSE 0.0 END
                            ELSE COALESCE(NULLIF(s.premio_de_seguros, 0.0), s.premio_direto, 0.0)
                        END
                    ) AS issued_premium,
                    SUM(COALESCE(s.premio_direto, 0.0)) AS direct_premiums,
                    SUM(COALESCE(s.premio_de_seguros, 0.0)) AS insurance_premiums,
                    SUM(COALESCE(s.premio_emitido_cap, 0.0)) AS issued_premium_cap,
                    -- Parcela de capitalização somada ao prêmio emitido (sem VGBL). Não passa pelo
                    -- VMR 12009/12045 nem pelo prêmio ganho; é usada para conciliar e para o retido.
                    SUM(
                        CASE
                            WHEN s.damesano >= '201312' AND TRIM(s.coramo) NOT IN ({ACCUMULATION_RAMOS_SQL})
                            THEN COALESCE(s.premio_emitido_cap, 0.0)
                            ELSE 0.0
                        END
                    ) AS issued_premium_cap_included,
                    SUM(COALESCE(s.premio_retido, 0.0)) AS retained_premiums,
                    SUM(COALESCE(s.premio_ganho, 0.0)) AS earned_premiums,
                    SUM(COALESCE(s.sinistro_ocorrido, 0.0)) AS incurred_claims,
                    SUM(COALESCE(s.sinistros_ocorridos_cap, 0.0)) AS incurred_claims_cap,
                    SUM(COALESCE(s.recuperacao_sinistros_ocorridos_cap, 0.0)) AS claims_recovery_cap,
                    SUM(COALESCE(s.desp_com, 0.0)) AS commission_expense,
                    SUM(COALESCE(s.despesa_resseguros, 0.0)) AS reinsurance_expense,
                    SUM(COALESCE(s.receita_resseguro, 0.0)) AS reinsurance_revenue,
                    SUM(COALESCE(s.rvne, 0.0)) AS rvne
                FROM bronze.ses_seguros s
                LEFT JOIN gold.dim_lines_of_business lob
                    ON TRIM(s.coramo) = lob.coramo
                -- Antes de 201312 o SES não separa o prêmio em capitalização: as contribuições de
                -- VGBL e afins vêm em premio_de_seguros (ex.: R$ 41 bi no ramo 1392 em 2012). Esses
                -- ramos de acumulação ficam fora nesse período, como no restante da série.
                WHERE NOT (s.damesano < '201312' AND TRIM(s.coramo) IN ({ACCUMULATION_RAMOS_SQL}))
                GROUP BY
                    s.damesano,
                    LEFT(s.damesano, 4),
                    LPAD(s.coenti, 5, '0'),
                    TRIM(s.coramo),
                    lob.line_of_business_name,
                    lob.lob_group_code,
                    lob.lob_group_name
            ),
            base AS (
                SELECT
                    b.*,
                    CASE
                        WHEN v.ceded_12032 IS NOT NULL THEN v.ceded_12032
                        WHEN b.reference_month >= '201312' THEN 0.0
                        ELSE GREATEST(b.reinsurance_expense, 0.0)
                    END AS ceded_reinsurance_premium,
                    -- VMR 12045 não inclui a parcela de capitalização (12045 = 12009 - 12032),
                    -- que não é cedida em resseguro: ela entra inteira no retido.
                    COALESCE(
                        v.retained_12045 + b.issued_premium_cap_included,
                        b.issued_premium - (
                            CASE
                                WHEN v.ceded_12032 IS NOT NULL THEN v.ceded_12032
                                WHEN b.reference_month >= '201312' THEN 0.0
                                ELSE GREATEST(b.reinsurance_expense, 0.0)
                            END
                        )
                    ) AS retained_issued_premium
                FROM seg_base b
                LEFT JOIN vmr v
                    ON b.coenti = v.coenti
                   AND b.reference_month = v.reference_month
                   AND LPAD(b.coramo, 4, '0') = v.coramo
            ),
            -- Comissão de resseguro (Quadro 23, cmpid 11324). Só existe por companhia e acumulada no ano.
            -- O SES por ramo já traz a despesa de resseguro líquida dessa comissão, então o prêmio ganho
            -- retido ficava maior e o custo de aquisição retido igual ao bruto. A comissão do mês
            -- (acumulado do mês menos o do mês anterior no mesmo ano) é rateada entre os ramos da
            -- companhia pela despesa de resseguro de cada ramo (ou pelo prêmio cedido, se não houver).
            -- A margem retida não muda: a comissão sai do custo de aquisição e entra na cessão.
            q23_comm_ytd AS (
                SELECT
                    LPAD(TRIM(coenti), 5, '0') AS coenti,
                    TRIM(damesano) AS reference_month,
                    SUM(COALESCE(valor, 0.0)) AS comm_ytd
                FROM bronze.ses_balanco
                WHERE quadro = '23' AND cmpid = '11324'
                GROUP BY 1, 2
            ),
            q23_comm AS (
                SELECT
                    coenti,
                    reference_month,
                    comm_ytd - COALESCE(
                        LAG(comm_ytd) OVER (
                            PARTITION BY coenti, LEFT(reference_month, 4) ORDER BY reference_month
                        ),
                        0.0
                    ) AS comm_month
                FROM q23_comm_ytd
            ),
            comm_alloc AS (
                SELECT
                    b.*,
                    SUM(GREATEST(b.reinsurance_expense, 0.0)) OVER (PARTITION BY b.coenti, b.reference_month) AS ent_reins_exp,
                    SUM(GREATEST(b.ceded_reinsurance_premium, 0.0)) OVER (PARTITION BY b.coenti, b.reference_month) AS ent_ceded_prem,
                    COALESCE(c.comm_month, 0.0) AS ent_comm_month
                FROM base b
                LEFT JOIN q23_comm c
                    ON b.coenti = c.coenti
                   AND b.reference_month = c.reference_month
            ),
            base_comm AS (
                SELECT
                    * EXCLUDE (ent_reins_exp, ent_ceded_prem, ent_comm_month),
                    CASE
                        WHEN ent_comm_month = 0.0 THEN 0.0
                        WHEN ent_reins_exp > 0 THEN ent_comm_month * GREATEST(reinsurance_expense, 0.0) / ent_reins_exp
                        WHEN ent_ceded_prem > 0 THEN ent_comm_month * GREATEST(ceded_reinsurance_premium, 0.0) / ent_ceded_prem
                        ELSE 0.0
                    END AS reinsurance_commission_recovered
                FROM comm_alloc
            ),
            enriched AS (
                SELECT
                    *,
                    (commission_expense - reinsurance_commission_recovered) AS net_commission_expense,
                    (incurred_claims_cap - claims_recovery_cap) AS gross_other_cap_net,
                    (reinsurance_revenue - reinsurance_expense) AS reinsurance_net_result,
                    (reinsurance_revenue - reinsurance_expense) AS reinsurance_net_impact,
                    ((reinsurance_expense - reinsurance_revenue) + (incurred_claims_cap - claims_recovery_cap)) AS other_expenses,
                    (earned_premiums + reinsurance_revenue + claims_recovery_cap) AS total_revenues,
                    (incurred_claims + commission_expense + reinsurance_expense + incurred_claims_cap) AS total_expenses,
                    (earned_premiums - reinsurance_expense - reinsurance_commission_recovered) AS net_earned_premium,
                    (incurred_claims - reinsurance_revenue) AS net_incurred_claims,
                    (earned_premiums - incurred_claims - commission_expense) AS gross_underwriting_result,
                    (earned_premiums - incurred_claims - commission_expense - (incurred_claims_cap - claims_recovery_cap)) AS gross_contribution_margin,
                    SUM(issued_premium) OVER (PARTITION BY reference_month) AS market_issued_total,
                    SUM(issued_premium) OVER (PARTITION BY reference_month, coramo) AS lob_issued_total,
                    SUM(issued_premium) OVER (PARTITION BY reference_month, lob_group_code) AS lob_group_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY reference_month) AS net_market_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY reference_month, coramo) AS net_lob_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY reference_month, lob_group_code) AS net_lob_group_issued_total
                FROM base_comm
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                reference_month,
                reference_year,
                coenti,
                coramo,
                line_of_business_name,
                lob_group_code,
                lob_group_name,
                -- Gross (100% pre-reinsurance)
                issued_premium,
                issued_premium AS gross_issued_premium,
                direct_premiums,
                insurance_premiums,
                issued_premium_cap,
                issued_premium_cap_included,
                retained_premiums,
                earned_premiums,
                earned_premiums AS gross_earned_premium,
                incurred_claims,
                incurred_claims AS gross_incurred_claims,
                commission_expense,
                commission_expense AS gross_commission_expense,
                incurred_claims_cap,
                claims_recovery_cap,
                gross_other_cap_net,
                gross_underwriting_result,
                gross_contribution_margin,
                -- Reinsurance Ceded Bridge
                ceded_reinsurance_premium,
                reinsurance_expense,
                (reinsurance_expense + reinsurance_commission_recovered) AS ceded_earned_reinsurance_expense,
                reinsurance_commission_recovered,
                net_commission_expense,
                reinsurance_revenue,
                reinsurance_revenue AS ceded_claims_recovered,
                reinsurance_net_result,
                reinsurance_net_impact,
                CASE
                    WHEN issued_premium > 0 THEN (retained_issued_premium / issued_premium) * 100.0
                    ELSE NULL
                END AS retention_ratio_pct,
                -- Net of Reinsurance (100% post-reinsurance) & backward-compatible totals
                retained_issued_premium,
                net_earned_premium,
                net_incurred_claims,
                other_expenses,
                rvne,
                total_revenues,
                total_expenses,
                (total_revenues - total_expenses) AS underwriting_result,
                (total_revenues - total_expenses) AS contribution_margin,
                (total_revenues - total_expenses) AS net_underwriting_result,
                (total_revenues - total_expenses) AS net_contribution_margin,
                -- Pure Gross Ratios
                CASE
                    WHEN earned_premiums > 0 THEN (incurred_claims / earned_premiums) * 100.0
                    ELSE NULL
                END AS loss_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (incurred_claims / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_loss_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS commercial_expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_commercial_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((incurred_claims + commission_expense + gross_other_cap_net) / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_combined_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (gross_contribution_margin / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_contribution_margin_pct,
                -- Legacy Unified Ratios (backward-compatible)
                CASE
                    WHEN earned_premiums > 0 THEN (other_expenses / earned_premiums) * 100.0
                    ELSE NULL
                END AS other_expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((incurred_claims + commission_expense + other_expenses) / earned_premiums) * 100.0
                    ELSE NULL
                END AS combined_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((total_revenues - total_expenses) / earned_premiums) * 100.0
                    ELSE NULL
                END AS technical_margin_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((total_revenues - total_expenses) / earned_premiums) * 100.0
                    ELSE NULL
                END AS contribution_margin_pct,
                -- Pure Net Ratios
                CASE
                    WHEN net_earned_premium > 0 THEN (net_incurred_claims / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_loss_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_commission_expense / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_commercial_expense_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0
                    THEN ((net_incurred_claims + net_commission_expense + gross_other_cap_net) / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_combined_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0
                    THEN ((total_revenues - total_expenses) / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_technical_margin_pct,
                CASE
                    WHEN net_earned_premium > 0
                    THEN ((total_revenues - total_expenses) / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_contribution_margin_pct,
                -- Market Share (Gross & Net)
                CASE
                    WHEN market_issued_total > 0 THEN (issued_premium / market_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_total_pct,
                CASE
                    WHEN lob_issued_total > 0 THEN (issued_premium / lob_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_lob_pct,
                CASE
                    WHEN lob_group_issued_total > 0 THEN (issued_premium / lob_group_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_lob_group_pct,
                CASE
                    WHEN net_market_issued_total > 0 THEN (retained_issued_premium / net_market_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_total_pct,
                CASE
                    WHEN net_lob_issued_total > 0 THEN (retained_issued_premium / net_lob_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_lob_pct,
                CASE
                    WHEN net_lob_group_issued_total > 0 THEN (retained_issued_premium / net_lob_group_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_lob_group_pct
            FROM enriched
            ORDER BY reference_month, coenti, coramo
            """
        )

        # 7. Gold Model 6: LoB Yearly / YTD Analytics (Entity x Year x Ramo / Macro-Ramo)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_lob_yearly AS
            WITH yr_meta AS (
                SELECT
                    reference_year,
                    COUNT(DISTINCT reference_month) AS year_months_available,
                    MAX(reference_month) AS latest_month_in_year
                FROM gold.gold_lob_monthly
                GROUP BY reference_year
            ),
            agg AS (
                SELECT
                    m.reference_year,
                    ym.year_months_available,
                    ym.latest_month_in_year,
                    (ym.year_months_available < 12) AS is_ytd,
                    m.coenti,
                    m.coramo,
                    m.line_of_business_name,
                    m.lob_group_code,
                    m.lob_group_name,
                    COUNT(DISTINCT m.reference_month) AS entity_months_reported,
                    SUM(m.issued_premium) AS issued_premium,
                    SUM(m.ceded_reinsurance_premium) AS ceded_reinsurance_premium,
                    SUM(m.retained_issued_premium) AS retained_issued_premium,
                    SUM(m.direct_premiums) AS direct_premiums,
                    SUM(m.insurance_premiums) AS insurance_premiums,
                    SUM(m.issued_premium_cap) AS issued_premium_cap,
                    SUM(m.issued_premium_cap_included) AS issued_premium_cap_included,
                    SUM(m.retained_premiums) AS retained_premiums,
                    SUM(m.earned_premiums) AS earned_premiums,
                    SUM(m.net_earned_premium) AS net_earned_premium,
                    SUM(m.incurred_claims) AS incurred_claims,
                    SUM(m.net_incurred_claims) AS net_incurred_claims,
                    SUM(m.incurred_claims_cap) AS incurred_claims_cap,
                    SUM(m.claims_recovery_cap) AS claims_recovery_cap,
                    SUM(m.gross_other_cap_net) AS gross_other_cap_net,
                    SUM(m.commission_expense) AS commission_expense,
                    SUM(m.reinsurance_commission_recovered) AS reinsurance_commission_recovered,
                    SUM(m.net_commission_expense) AS net_commission_expense,
                    SUM(m.reinsurance_expense) AS reinsurance_expense,
                    SUM(m.reinsurance_revenue) AS reinsurance_revenue,
                    SUM(m.reinsurance_net_result) AS reinsurance_net_result,
                    SUM(m.other_expenses) AS other_expenses,
                    SUM(m.rvne) AS rvne,
                    SUM(m.total_revenues) AS total_revenues,
                    SUM(m.total_expenses) AS total_expenses,
                    SUM(m.underwriting_result) AS underwriting_result,
                    SUM(m.gross_underwriting_result) AS gross_underwriting_result,
                    SUM(m.gross_contribution_margin) AS gross_contribution_margin,
                    SUM(m.net_underwriting_result) AS net_underwriting_result
                FROM gold.gold_lob_monthly m
                JOIN yr_meta ym ON m.reference_year = ym.reference_year
                GROUP BY
                    m.reference_year,
                    ym.year_months_available,
                    ym.latest_month_in_year,
                    m.coenti,
                    m.coramo,
                    m.line_of_business_name,
                    m.lob_group_code,
                    m.lob_group_name
            ),
            with_shares AS (
                SELECT
                    *,
                    SUM(issued_premium) OVER (PARTITION BY reference_year) AS market_issued_total,
                    SUM(issued_premium) OVER (PARTITION BY reference_year, coramo) AS lob_issued_total,
                    SUM(issued_premium) OVER (PARTITION BY reference_year, lob_group_code) AS lob_group_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY reference_year) AS net_market_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY reference_year, coramo) AS net_lob_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY reference_year, lob_group_code) AS net_lob_group_issued_total
                FROM agg
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                reference_year,
                year_months_available,
                latest_month_in_year,
                is_ytd,
                coenti,
                coramo,
                line_of_business_name,
                lob_group_code,
                lob_group_name,
                entity_months_reported,
                -- Gross (100% pre-reinsurance)
                issued_premium,
                issued_premium AS gross_issued_premium,
                direct_premiums,
                insurance_premiums,
                issued_premium_cap,
                issued_premium_cap_included,
                retained_premiums,
                earned_premiums,
                earned_premiums AS gross_earned_premium,
                incurred_claims,
                incurred_claims AS gross_incurred_claims,
                commission_expense,
                commission_expense AS gross_commission_expense,
                incurred_claims_cap,
                claims_recovery_cap,
                gross_other_cap_net,
                gross_underwriting_result,
                gross_contribution_margin,
                -- Reinsurance Ceded Bridge
                ceded_reinsurance_premium,
                reinsurance_expense,
                (reinsurance_expense + reinsurance_commission_recovered) AS ceded_earned_reinsurance_expense,
                reinsurance_commission_recovered,
                net_commission_expense,
                reinsurance_revenue,
                reinsurance_revenue AS ceded_claims_recovered,
                reinsurance_net_result,
                reinsurance_net_result AS reinsurance_net_impact,
                CASE
                    WHEN issued_premium > 0 THEN (retained_issued_premium / issued_premium) * 100.0
                    ELSE NULL
                END AS retention_ratio_pct,
                -- Net of Reinsurance & backward-compatible totals
                retained_issued_premium,
                net_earned_premium,
                net_incurred_claims,
                other_expenses,
                rvne,
                total_revenues,
                total_expenses,
                underwriting_result,
                underwriting_result AS contribution_margin,
                net_underwriting_result,
                net_underwriting_result AS net_contribution_margin,
                -- Pure Gross Ratios
                CASE
                    WHEN earned_premiums > 0 THEN (incurred_claims / earned_premiums) * 100.0
                    ELSE NULL
                END AS loss_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (incurred_claims / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_loss_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS commercial_expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_commercial_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((incurred_claims + commission_expense + gross_other_cap_net) / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_combined_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (gross_contribution_margin / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_contribution_margin_pct,
                -- Legacy Unified Ratios
                CASE
                    WHEN earned_premiums > 0 THEN (other_expenses / earned_premiums) * 100.0
                    ELSE NULL
                END AS other_expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((incurred_claims + commission_expense + other_expenses) / earned_premiums) * 100.0
                    ELSE NULL
                END AS combined_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (underwriting_result / earned_premiums) * 100.0
                    ELSE NULL
                END AS technical_margin_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (underwriting_result / earned_premiums) * 100.0
                    ELSE NULL
                END AS contribution_margin_pct,
                -- Pure Net Ratios
                CASE
                    WHEN net_earned_premium > 0 THEN (net_incurred_claims / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_loss_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_commission_expense / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_commercial_expense_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0
                    THEN ((net_incurred_claims + net_commission_expense + gross_other_cap_net) / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_combined_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_underwriting_result / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_technical_margin_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_underwriting_result / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_contribution_margin_pct,
                -- Market Share (Gross & Net)
                CASE
                    WHEN market_issued_total > 0 THEN (issued_premium / market_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_total_pct,
                CASE
                    WHEN lob_issued_total > 0 THEN (issued_premium / lob_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_lob_pct,
                CASE
                    WHEN lob_group_issued_total > 0 THEN (issued_premium / lob_group_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_lob_group_pct,
                CASE
                    WHEN net_market_issued_total > 0 THEN (retained_issued_premium / net_market_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_total_pct,
                CASE
                    WHEN net_lob_issued_total > 0 THEN (retained_issued_premium / net_lob_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_lob_pct,
                CASE
                    WHEN net_lob_group_issued_total > 0 THEN (retained_issued_premium / net_lob_group_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_lob_group_pct
            FROM with_shares
            ORDER BY reference_year, issued_premium DESC, coenti, coramo
            """
        )

        # 8. Gold Model 7: LoB Reference Periods (ALL monthly YTD Jan..MM from 2015-01..latest + historical 06 & 12)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_lob_reference_periods AS
            WITH distinct_months AS (
                SELECT DISTINCT
                    reference_year AS year,
                    RIGHT(reference_month, 2) AS ref_month,
                    reference_month AS ref_anomes
                FROM gold.gold_lob_monthly
                WHERE reference_month >= '201501'
                   OR RIGHT(reference_month, 2) IN ('06', '12')
            ),
            period_defs AS (
                SELECT
                    year || '-' || ref_month AS period_id,
                    CASE
                        WHEN ref_month = '12' THEN 'DEC_12M'
                        WHEN ref_month = '06' THEN 'JUN_6M'
                        ELSE 'YTD_MM'
                    END AS period_type,
                    (CAST(ref_month AS INTEGER) IN (6, 12)) AS is_df_audit_base,
                    year,
                    ref_month,
                    ref_anomes,
                    year || '01' AS start_anomes,
                    ref_anomes AS end_anomes
                FROM distinct_months
            ),
            agg AS (
                SELECT
                    p.period_id,
                    p.period_type,
                    p.is_df_audit_base,
                    p.year,
                    p.ref_month,
                    p.ref_anomes,
                    COUNT(DISTINCT m.reference_month) AS months_included,
                    m.coenti,
                    m.coramo,
                    m.line_of_business_name,
                    m.lob_group_code,
                    m.lob_group_name,
                    SUM(m.issued_premium) AS issued_premium,
                    SUM(m.ceded_reinsurance_premium) AS ceded_reinsurance_premium,
                    SUM(m.retained_issued_premium) AS retained_issued_premium,
                    SUM(m.direct_premiums) AS direct_premiums,
                    SUM(m.insurance_premiums) AS insurance_premiums,
                    SUM(m.issued_premium_cap) AS issued_premium_cap,
                    SUM(m.issued_premium_cap_included) AS issued_premium_cap_included,
                    SUM(m.retained_premiums) AS retained_premiums,
                    SUM(m.earned_premiums) AS earned_premiums,
                    SUM(m.net_earned_premium) AS net_earned_premium,
                    SUM(m.incurred_claims) AS incurred_claims,
                    SUM(m.net_incurred_claims) AS net_incurred_claims,
                    SUM(m.incurred_claims_cap) AS incurred_claims_cap,
                    SUM(m.claims_recovery_cap) AS claims_recovery_cap,
                    SUM(m.gross_other_cap_net) AS gross_other_cap_net,
                    SUM(m.commission_expense) AS commission_expense,
                    SUM(m.reinsurance_commission_recovered) AS reinsurance_commission_recovered,
                    SUM(m.net_commission_expense) AS net_commission_expense,
                    SUM(m.reinsurance_expense) AS reinsurance_expense,
                    SUM(m.reinsurance_revenue) AS reinsurance_revenue,
                    SUM(m.reinsurance_net_result) AS reinsurance_net_result,
                    SUM(m.other_expenses) AS other_expenses,
                    SUM(m.rvne) AS rvne,
                    SUM(m.total_revenues) AS total_revenues,
                    SUM(m.total_expenses) AS total_expenses,
                    SUM(m.underwriting_result) AS underwriting_result,
                    SUM(m.gross_underwriting_result) AS gross_underwriting_result,
                    SUM(m.gross_contribution_margin) AS gross_contribution_margin,
                    SUM(m.net_underwriting_result) AS net_underwriting_result
                FROM period_defs p
                JOIN gold.gold_lob_monthly m
                    ON m.reference_month BETWEEN p.start_anomes AND p.end_anomes
                GROUP BY
                    p.period_id,
                    p.period_type,
                    p.is_df_audit_base,
                    p.year,
                    p.ref_month,
                    p.ref_anomes,
                    m.coenti,
                    m.coramo,
                    m.line_of_business_name,
                    m.lob_group_code,
                    m.lob_group_name
            ),
            with_shares AS (
                SELECT
                    *,
                    SUM(issued_premium) OVER (PARTITION BY period_id) AS market_issued_total,
                    SUM(issued_premium) OVER (PARTITION BY period_id, coramo) AS lob_issued_total,
                    SUM(issued_premium) OVER (PARTITION BY period_id, lob_group_code) AS lob_group_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY period_id) AS net_market_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY period_id, coramo) AS net_lob_issued_total,
                    SUM(retained_issued_premium) OVER (PARTITION BY period_id, lob_group_code) AS net_lob_group_issued_total
                FROM agg
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                period_id,
                period_type,
                is_df_audit_base,
                year,
                ref_month,
                ref_anomes,
                months_included,
                coenti,
                coramo,
                line_of_business_name,
                lob_group_code,
                lob_group_name,
                -- Gross (100% pre-reinsurance)
                issued_premium,
                issued_premium AS gross_issued_premium,
                direct_premiums,
                insurance_premiums,
                issued_premium_cap,
                issued_premium_cap_included,
                retained_premiums,
                earned_premiums,
                earned_premiums AS gross_earned_premium,
                incurred_claims,
                incurred_claims AS gross_incurred_claims,
                commission_expense,
                commission_expense AS gross_commission_expense,
                incurred_claims_cap,
                claims_recovery_cap,
                gross_other_cap_net,
                gross_underwriting_result,
                gross_contribution_margin,
                -- Reinsurance Ceded Bridge
                ceded_reinsurance_premium,
                reinsurance_expense,
                (reinsurance_expense + reinsurance_commission_recovered) AS ceded_earned_reinsurance_expense,
                reinsurance_commission_recovered,
                net_commission_expense,
                reinsurance_revenue,
                reinsurance_revenue AS ceded_claims_recovered,
                reinsurance_net_result,
                reinsurance_net_result AS reinsurance_net_impact,
                CASE
                    WHEN issued_premium > 0 THEN (retained_issued_premium / issued_premium) * 100.0
                    ELSE NULL
                END AS retention_ratio_pct,
                -- Net of Reinsurance & backward-compatible totals
                retained_issued_premium,
                net_earned_premium,
                net_incurred_claims,
                other_expenses,
                rvne,
                total_revenues,
                total_expenses,
                underwriting_result,
                underwriting_result AS contribution_margin,
                net_underwriting_result,
                net_underwriting_result AS net_contribution_margin,
                -- Pure Gross Ratios
                CASE
                    WHEN earned_premiums > 0 THEN (incurred_claims / earned_premiums) * 100.0
                    ELSE NULL
                END AS loss_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (incurred_claims / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_loss_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS commercial_expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (commission_expense / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_commercial_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((incurred_claims + commission_expense + gross_other_cap_net) / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_combined_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (gross_contribution_margin / earned_premiums) * 100.0
                    ELSE NULL
                END AS gross_contribution_margin_pct,
                -- Legacy Unified Ratios
                CASE
                    WHEN earned_premiums > 0 THEN (other_expenses / earned_premiums) * 100.0
                    ELSE NULL
                END AS other_expense_ratio_pct,
                CASE
                    WHEN earned_premiums > 0
                    THEN ((incurred_claims + commission_expense + other_expenses) / earned_premiums) * 100.0
                    ELSE NULL
                END AS combined_ratio_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (underwriting_result / earned_premiums) * 100.0
                    ELSE NULL
                END AS technical_margin_pct,
                CASE
                    WHEN earned_premiums > 0 THEN (underwriting_result / earned_premiums) * 100.0
                    ELSE NULL
                END AS contribution_margin_pct,
                -- Pure Net Ratios
                CASE
                    WHEN net_earned_premium > 0 THEN (net_incurred_claims / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_loss_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_commission_expense / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_commercial_expense_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0
                    THEN ((net_incurred_claims + net_commission_expense + gross_other_cap_net) / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_combined_ratio_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_underwriting_result / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_technical_margin_pct,
                CASE
                    WHEN net_earned_premium > 0 THEN (net_underwriting_result / net_earned_premium) * 100.0
                    ELSE NULL
                END AS net_contribution_margin_pct,
                -- Market Share (Gross & Net)
                CASE
                    WHEN market_issued_total > 0 THEN (issued_premium / market_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_total_pct,
                CASE
                    WHEN lob_issued_total > 0 THEN (issued_premium / lob_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_lob_pct,
                CASE
                    WHEN lob_group_issued_total > 0 THEN (issued_premium / lob_group_issued_total) * 100.0
                    ELSE NULL
                END AS market_share_lob_group_pct,
                CASE
                    WHEN net_market_issued_total > 0 THEN (retained_issued_premium / net_market_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_total_pct,
                CASE
                    WHEN net_lob_issued_total > 0 THEN (retained_issued_premium / net_lob_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_lob_pct,
                CASE
                    WHEN net_lob_group_issued_total > 0 THEN (retained_issued_premium / net_lob_group_issued_total) * 100.0
                    ELSE NULL
                END AS net_market_share_lob_group_pct
            FROM with_shares
            ORDER BY ref_anomes DESC, issued_premium DESC, coenti, coramo
            """
        )

        # 9. Gold Model 8: Individual CIA DRE Ladder + Annualized ROI (Quadro 23 + Balance Sheet + Solvency)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.gold_dre_entity_periods AS
            WITH q23 AS (
                SELECT
                    damesano AS ref_anomes,
                    LEFT(damesano, 4) AS year,
                    RIGHT(damesano, 2) AS ref_month,
                    CAST(RIGHT(damesano, 2) AS INTEGER) AS month_num,
                    LPAD(coenti, 5, '0') AS coenti,
                    MAX(
                        CASE
                            WHEN cmpid IN ('6573', '6571', '6572', '6569', '6570', '6575', '6579')
                            THEN 1
                            ELSE 0
                        END
                    ) AS is_reinsurer_flag,
                    SUM(CASE WHEN cmpid IN ('6331', '6573') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_operating_result,
                    SUM(CASE WHEN cmpid IN ('6322', '6571') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_financial_result,
                    SUM(CASE WHEN cmpid IN ('4074', '6572') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_equity_result,
                    SUM(CASE WHEN cmpid IN ('4069', '6569') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_admin_expenses_da,
                    SUM(CASE WHEN cmpid IN ('4070', '6570') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_tax_expenses,
                    SUM(
                        CASE
                            WHEN cmpid IN ('6202', '6261', '11257', '6568', '11258', '11272', '13191', '13192')
                            THEN COALESCE(valor, 0.0)
                            ELSE 0.0
                        END
                    ) AS dre_other_operational_do,
                    SUM(CASE WHEN cmpid IN ('4079', '6575') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_lair,
                    SUM(
                        CASE
                            WHEN cmpid IN ('4080', '4081', '4083', '6576', '6577', '6578')
                            THEN COALESCE(valor, 0.0)
                            ELSE 0.0
                        END
                    ) AS dre_income_taxes_and_part,
                    SUM(CASE WHEN cmpid IN ('518', '6579') THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS dre_net_income,
                    -- Insurance-only block inside Quadro 23 for exact scope reconciliation
                    SUM(CASE WHEN cmpid = '6183' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_issued_premium,
                    SUM(CASE WHEN cmpid = '4027' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_earned_premium,
                    SUM(CASE WHEN cmpid = '11232' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_claims,
                    SUM(CASE WHEN cmpid = '11237' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_acquisition,
                    SUM(CASE WHEN cmpid = '11238' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_reinsurance_net,
                    SUM(CASE WHEN cmpid = '11323' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_ceded_gross,
                    SUM(CASE WHEN cmpid = '11324' THEN COALESCE(valor, 0.0) ELSE 0.0 END) AS q23_seg_reins_commission
                FROM bronze.ses_balanco
                WHERE quadro = '23'
                  AND damesano >= '199901'
                  AND cmpid IN (
                      '6331', '6573', '6322', '6571', '4074', '6572',
                      '4069', '6569', '4070', '6570',
                      '6202', '6261', '11257', '6568', '11258', '11272', '13191', '13192',
                      '4079', '6575', '4080', '4081', '4083', '6576', '6577', '6578',
                      '518', '6579',
                      '6183', '4027', '11232', '11237', '11238', '11323', '11324'
                  )
                GROUP BY 1, 2, 3, 4, 5
            ),
            ladder AS (
                SELECT
                    q.*,
                    (
                        q.dre_operating_result
                        - q.dre_financial_result
                        - q.dre_equity_result
                        - q.dre_admin_expenses_da
                        - q.dre_tax_expenses
                        - q.dre_other_operational_do
                    ) AS dre_technical_result,
                    (
                        q.dre_operating_result
                        - q.dre_financial_result
                        - q.dre_equity_result
                    ) AS dre_technical_post_da_do_trib,
                    bs_cur.total_assets,
                    bs_cur.total_equity AS closing_equity,
                    bs_prev.total_equity AS opening_equity,
                    CASE
                        WHEN bs_prev.total_equity IS NOT NULL AND bs_cur.total_equity IS NOT NULL
                        THEN (bs_prev.total_equity + bs_cur.total_equity) / 2.0
                        ELSE bs_cur.total_equity
                    END AS avg_equity,
                    solv.pla,
                    solv.cmr,
                    solv.solvency_ratio,
                    CASE WHEN q.month_num > 0 THEN 12.0 / q.month_num ELSE 1.0 END AS annualization_factor
                FROM q23 q
                LEFT JOIN gold.gold_balance_sheet bs_cur
                    ON q.coenti = bs_cur.coenti
                   AND q.ref_anomes = bs_cur.reference_month
                LEFT JOIN gold.gold_balance_sheet bs_prev
                    ON q.coenti = bs_prev.coenti
                   AND bs_prev.reference_month = CAST(CAST(q.year AS INTEGER) - 1 AS VARCHAR) || '12'
                LEFT JOIN gold.gold_solvency solv
                    ON q.coenti = solv.coenti
                   AND q.ref_anomes = solv.reference_month
            )
            SELECT
                {cc} AS country_code,
                {reg} AS regulator,
                {cur} AS currency,
                {std} AS reporting_standard,
                year || '-' || ref_month AS period_id,
                CASE
                    WHEN ref_month = '12' THEN 'DEC_12M'
                    WHEN ref_month = '06' THEN 'JUN_6M'
                    ELSE 'YTD_MM'
                END AS period_type,
                (month_num IN (6, 12)) AS is_df_audit_base,
                year,
                ref_month,
                ref_anomes,
                month_num,
                coenti,
                CASE WHEN is_reinsurer_flag = 1 THEN 'REINSURER' ELSE 'INSURER_EAPC_CAP' END AS entity_reporting_type,
                dre_technical_result,
                dre_other_operational_do,
                dre_admin_expenses_da,
                dre_tax_expenses,
                dre_technical_post_da_do_trib,
                dre_financial_result,
                dre_equity_result,
                dre_operating_result,
                dre_lair,
                dre_income_taxes_and_part,
                dre_net_income,
                q23_seg_issued_premium,
                q23_seg_earned_premium,
                q23_seg_claims,
                q23_seg_acquisition,
                q23_seg_reinsurance_net,
                q23_seg_ceded_gross,
                q23_seg_reins_commission,
                total_assets,
                opening_equity,
                closing_equity,
                closing_equity AS equity,
                avg_equity,
                pla,
                cmr,
                solvency_ratio,
                annualization_factor,
                CASE
                    WHEN avg_equity > 0 THEN (dre_net_income * annualization_factor) / avg_equity * 100.0
                    ELSE NULL
                END AS roi_annualized_pct,
                CASE
                    WHEN total_assets > 0 THEN (dre_net_income * annualization_factor) / total_assets * 100.0
                    ELSE NULL
                END AS roa_annualized_pct,
                CASE
                    WHEN avg_equity > 0 THEN (dre_technical_post_da_do_trib * annualization_factor) / avg_equity * 100.0
                    ELSE NULL
                END AS technical_roi_before_tax_pct,
                CASE
                    WHEN avg_equity > 0
                    THEN ((dre_financial_result + dre_equity_result) * annualization_factor) / avg_equity * 100.0
                    ELSE NULL
                END AS financial_roi_before_tax_pct
            FROM ladder
            ORDER BY ref_anomes DESC, coenti
            """
        )

        # Expose convenience views in main schema for downstream consumers (groups-engine, notebooks, SQL)
        materialized_tables = [
            "dim_accounts",
            "dim_entities",
            "dim_lines_of_business",
            "gold_balance_sheet",
            "gold_income_statement",
            "gold_dre_entity_periods",
            "gold_solvency",
            "gold_insurance_operations",
            "gold_lob_monthly",
            "gold_lob_yearly",
            "gold_lob_reference_periods",
        ]
        # Fase 5: previdência e resseguro como segmentos próprios (etl/segments.py)
        materialized_tables += build_segment_models(con)
        for tbl in materialized_tables:
            con.execute(f"CREATE OR REPLACE VIEW main.{tbl} AS SELECT * FROM gold.{tbl}")
            if export_parquet:
                pq_path = (parquet_gold_dir / f"{tbl}.parquet").resolve().as_posix()
                con.execute(
                    f"COPY gold.{tbl} TO {_sql_str(pq_path)} (FORMAT PARQUET, COMPRESSION ZSTD)"
                )

        counts = {
            tbl: int(con.execute(f"SELECT COUNT(*) FROM gold.{tbl}").fetchone()[0])
            for tbl in materialized_tables
        }

    return GoldModelsSummary(**counts)
