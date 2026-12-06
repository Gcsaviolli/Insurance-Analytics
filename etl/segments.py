"""Gold models of the Previdência and Resseguro segments (Fase 5).

Seguros (danos e pessoas) keeps its own models in etl/models.py. The two segments here
use other SES tables and never mix with the insurance premium:

- gold_pension_monthly: contributions, benefits, surrenders, portability, reserves,
  participants and beneficiaries per company, month and product (VGBL, PGBL, TRAD).
- gold_pension_uf_monthly: contributions per state (PGBL and traditional plans only, the
  SES has no state split for VGBL).
- gold_reinsurance_cessions_monthly: cessions and recoveries per receiving reinsurer
  (local, admitted or occasional), month and group of lines, resseguro (quadro 51) and
  retrocessão (quadro 51R).
- gold_reinsurer_operations_monthly: technical operations of the local reinsurers per
  month and group of lines (quadros 327 and 329 of SES_ValoresResMovGrupos).

All SES values are monthly flows except reserves, participants and beneficiaries, which
are stocks at the end of the month. The API sums flows from January to the reference
month and reads stocks at the reference month.
"""

from __future__ import annotations

import duckdb

PENSION_PRODUCTS: tuple[str, ...] = ("VGBL", "PGBL", "TRAD")

# Quadros 327 (prêmios) and 329 (sinistros) of SES_ValoresResMovGrupos, local reinsurers.
REINSURER_ACCOUNTS: dict[str, str] = {
    "issued_premium": "12058",  # Prêmios Emitidos
    "earned_premium": "12057",  # Prêmios Ganhos
    "retro_premium": "12081",  # Prêmios de Retrocessão
    "retro_expense": "12080",  # Despesas com Retrocessão (prêmio cedido menos variação dos ativos)
    "retained_premium": "12102",  # Prêmios Retidos = Emitidos - Retrocessão
    "incurred_claims": "12242",  # Sinistros Ocorridos
    "retro_revenue": "12256",  # Receitas com Retrocessão
    "retained_claims": "12269",  # Sinistros Retidos = Ocorridos - Receitas com Retrocessão
    "acquisition_costs": "12498",  # Custos de Aquisição
}


def _num(col: str) -> str:
    """SES numbers come as text with a decimal comma."""
    return f"COALESCE(TRY_CAST(REPLACE(TRIM(CAST({col} AS VARCHAR)), ',', '.') AS DOUBLE), 0.0)"


def _anomes(col: str = "damesano") -> str:
    return f"TRY_CAST(TRIM(CAST({col} AS VARCHAR)) AS INTEGER)"


def _coenti(col: str = "coenti") -> str:
    return f"LPAD(TRIM(CAST({col} AS VARCHAR)), 5, '0')"


def _has_table(con: duckdb.DuckDBPyConnection, schema: str, table: str) -> bool:
    return bool(
        con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
            [schema, table],
        ).fetchone()[0]
    )


def _has_columns(con: duckdb.DuckDBPyConnection, table: str, cols: list[str]) -> bool:
    if not _has_table(con, "bronze", table):
        return False
    have = {
        str(r[0]).lower()
        for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'bronze' AND table_name = ?",
            [table],
        ).fetchall()
    }
    return all(c in have for c in cols)


PENSION_COLUMNS = (
    "contributions",
    "benefits",
    "surrenders",
    "portability_d",
    "portability_r",
    "reserves",
    "reserves_pmbc",
    "reserves_other",
    "participants",
    "beneficiaries",
)

# Ramos SUSEP do VGBL no Quadro de provisões por ramo (ses_provramos). A soma de 1392 e 0994
# bate com o PMBAC de VGBL do Painel de Inteligência da SUSEP.
VGBL_PROV_RAMOS = ("1392", "0994")
# Provisões que não são PMBAC nem PMBC: o Painel chama de "outras provisões".
OTHER_PROV_COLS = ("ppng", "pip", "psl", "ibnr", "ibner", "pda", "pcp", "outras", "pdr", "pcc")


def _pension_parts(con: duckdb.DuckDBPyConnection) -> list[str]:
    """One SELECT per source, all with the same columns, to be stacked and summed."""
    parts: list[str] = []

    def row(source: str, product: str, values: dict[str, str], where: str = "") -> str:
        cols = ", ".join(f"{values.get(c, '0.0')} AS {c}" for c in PENSION_COLUMNS)
        cond = f"WHERE {where}" if where else ""
        return (
            f"SELECT {_coenti()} AS coenti, {_anomes()} AS anomes, {product} AS product, {cols} "
            f"FROM bronze.{source} {cond}"
        )

    product_case = (
        "CASE UPPER(TRIM(tipoprod)) WHEN 'VGBL' THEN 'VGBL' WHEN 'PGBL' THEN 'PGBL' ELSE 'TRAD' END"
    )
    if _has_columns(
        con, "ses_contrib_benef", ["coenti", "damesano", "tipoprod", "contrib", "benef"]
    ):
        parts.append(
            row(
                "ses_contrib_benef",
                product_case,
                {"contributions": _num("contrib"), "benefits": _num("benef")},
            )
        )
    for table, product, cols in (
        ("ses_vgbl_resgates", "'VGBL'", ["resg_total", "resg_parcial", "resg_pag_programado"]),
        ("ses_pgbl_resgates", "'PGBL'", ["resg_total", "resg_parcial", "resg_pag_programado"]),
        ("ses_prev_trad_resgates", "'TRAD'", ["resg_total", "resg_parcial"]),
    ):
        if _has_columns(con, table, ["coenti", "damesano", *cols]):
            parts.append(row(table, product, {"surrenders": " + ".join(_num(c) for c in cols)}))
    for table, product in (("ses_vgbl_fundos", "'VGBL'"), ("ses_pgbl_fundos", "'PGBL'")):
        if _has_columns(con, table, ["coenti", "damesano", "fundos"]):
            parts.append(row(table, product, {"reserves": _num("fundos")}))
    if _has_columns(con, "ses_provramos", ["coenti", "damesano", "coramo", "provbenefconcedido"]):
        other = [c for c in OTHER_PROV_COLS if _has_columns(con, "ses_provramos", [c])]
        ramos = ", ".join(f"'{r}'" for r in VGBL_PROV_RAMOS)
        parts.append(
            row(
                "ses_provramos",
                "'VGBL'",
                {
                    "reserves_pmbc": _num("provbenefconcedido"),
                    "reserves_other": " + ".join(_num(c) for c in other) if other else "0.0",
                },
                where=f"LPAD(TRIM(CAST(coramo AS VARCHAR)), 4, '0') IN ({ramos})",
            )
        )
    if _has_columns(
        con,
        "ses_transferenciasexternas",
        ["coenti", "damesano", "tipotransf", "tipoplano", "valor"],
    ):
        plan_case = (
            "CASE WHEN UPPER(TRIM(tipoplano)) IN ('VGBL', 'VRGP', 'VAGP') THEN 'VGBL' "
            "WHEN UPPER(TRIM(tipoplano)) IN ('PGBL', 'PRGP', 'PAGP') THEN 'PGBL' ELSE 'TRAD' END"
        )
        # tipotransf: R = receptora (portabilidade aceita, entrada), D = doadora/cedente
        # (portabilidade cedida, saída). Conferido contra as DFs de dez/2025 (Nota Explicativa 10).
        parts.append(
            row(
                "ses_transferenciasexternas",
                plan_case,
                {
                    "portability_d": f"CASE WHEN UPPER(TRIM(tipotransf)) = 'D' THEN {_num('valor')} ELSE 0.0 END",
                    "portability_r": f"CASE WHEN UPPER(TRIM(tipotransf)) = 'R' THEN {_num('valor')} ELSE 0.0 END",
                },
            )
        )
    count_case = "CASE WHEN UPPER(TRIM(tipo)) = 'VGBL' THEN 'VGBL' WHEN UPPER(TRIM(tipo)) = 'PGBL' THEN 'PGBL' ELSE 'TRAD' END"
    if _has_columns(con, "ses_quantprev_part", ["coenti", "damesano", "tipo", "estoque"]):
        parts.append(row("ses_quantprev_part", count_case, {"participants": _num("estoque")}))
    if _has_columns(con, "ses_quantprev_benef", ["coenti", "damesano", "tipo", "estoque"]):
        parts.append(row("ses_quantprev_benef", count_case, {"beneficiaries": _num("estoque")}))
    return parts


def build_segment_models(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Create the four segment tables in schema gold. Missing SES tables give empty tables."""
    con.execute("CREATE SCHEMA IF NOT EXISTS gold")

    # --- Previdência -------------------------------------------------------------------
    sums = ", ".join(f"SUM({c}) AS {c}" for c in PENSION_COLUMNS)
    parts = _pension_parts(con)
    empty_cols = ", ".join(f"CAST(0.0 AS DOUBLE) AS {c}" for c in PENSION_COLUMNS)
    stacked = (
        " UNION ALL ".join(parts)
        if parts
        else (
            f"SELECT CAST(NULL AS VARCHAR) AS coenti, CAST(NULL AS INTEGER) AS anomes, "
            f"CAST(NULL AS VARCHAR) AS product, {empty_cols} WHERE FALSE"
        )
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE gold.gold_pension_monthly AS
        SELECT
            coenti,
            anomes,
            CAST(anomes // 100 AS INTEGER) AS year,
            CAST(anomes % 100 AS INTEGER) AS month,
            product,
            {sums}
        FROM ({stacked}) s
        WHERE anomes IS NOT NULL AND coenti IS NOT NULL
        GROUP BY coenti, anomes, product
        ORDER BY anomes, coenti, product
        """
    )

    uf_parts: list[str] = []
    for table, product in (("ses_pgbl_uf", "PGBL"), ("ses_prev_uf", "TRAD")):
        if _has_columns(con, table, ["coenti", "damesano", "uf", "contrib"]):
            uf_parts.append(
                f"SELECT {_coenti()} AS coenti, {_anomes()} AS anomes, '{product}' AS product, "
                f"UPPER(TRIM(uf)) AS uf, {_num('contrib')} AS contributions FROM bronze.{table}"
            )
    uf_stacked = (
        " UNION ALL ".join(uf_parts)
        if uf_parts
        else (
            "SELECT CAST(NULL AS VARCHAR) AS coenti, CAST(NULL AS INTEGER) AS anomes, "
            "CAST(NULL AS VARCHAR) AS product, CAST(NULL AS VARCHAR) AS uf, CAST(0.0 AS DOUBLE) AS contributions WHERE FALSE"
        )
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE gold.gold_pension_uf_monthly AS
        SELECT coenti, anomes, CAST(anomes // 100 AS INTEGER) AS year, product, uf,
               SUM(contributions) AS contributions
        FROM ({uf_stacked}) s
        WHERE anomes IS NOT NULL AND uf IS NOT NULL AND uf <> ''
        GROUP BY coenti, anomes, product, uf
        """
    )

    # --- Resseguro: cessões por cessionária ---------------------------------------------
    if _has_columns(
        con,
        "ses_cessoes_recebidas",
        [
            "coenti",
            "damesano",
            "tipo_cessao",
            "gracodigo",
            "cessao",
            "recuperacao",
            "comissao",
            "corretagem",
        ],
    ):
        cessions_src = f"""
            SELECT
                {_coenti()} AS coenti,
                {_anomes()} AS anomes,
                CASE WHEN UPPER(TRIM(tipo_cessao)) LIKE 'RETRO%' THEN 'RETROCESSAO' ELSE 'RESSEGURO' END AS cession_type,
                LPAD(TRIM(CAST(gracodigo AS VARCHAR)), 2, '0') AS lob_group_code,
                {_num("cessao")} AS ceded,
                {_num("recuperacao")} AS recovered,
                {_num("comissao")} AS commission,
                {_num("corretagem")} AS brokerage
            FROM bronze.ses_cessoes_recebidas
        """
    else:
        cessions_src = (
            "SELECT CAST(NULL AS VARCHAR) AS coenti, CAST(NULL AS INTEGER) AS anomes, "
            "CAST(NULL AS VARCHAR) AS cession_type, CAST(NULL AS VARCHAR) AS lob_group_code, "
            "0.0 AS ceded, 0.0 AS recovered, 0.0 AS commission, 0.0 AS brokerage WHERE FALSE"
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE gold.gold_reinsurance_cessions_monthly AS
        SELECT coenti, anomes, CAST(anomes // 100 AS INTEGER) AS year, cession_type, lob_group_code,
               SUM(ceded) AS ceded, SUM(recovered) AS recovered,
               SUM(commission) AS commission, SUM(brokerage) AS brokerage
        FROM ({cessions_src}) s
        WHERE anomes IS NOT NULL AND coenti IS NOT NULL
        GROUP BY coenti, anomes, cession_type, lob_group_code
        """
    )

    # --- Resseguro: operações dos resseguradores locais ----------------------------------
    metric_sums = ", ".join(
        f"SUM(CASE WHEN cmpid = '{acct}' THEN v ELSE 0.0 END) AS {name}"
        for name, acct in REINSURER_ACCOUNTS.items()
    )
    if _has_columns(
        con, "ses_valoresresmovgrupos", ["coenti", "damesano", "cmpid", "gracodigo", "valor"]
    ):
        accts = ", ".join(f"'{a}'" for a in REINSURER_ACCOUNTS.values())
        ops_src = f"""
            SELECT {_coenti()} AS coenti, {_anomes()} AS anomes,
                   LPAD(TRIM(CAST(gracodigo AS VARCHAR)), 2, '0') AS lob_group_code,
                   TRIM(CAST(cmpid AS VARCHAR)) AS cmpid, {_num("valor")} AS v
            FROM bronze.ses_valoresresmovgrupos
            WHERE TRIM(CAST(cmpid AS VARCHAR)) IN ({accts})
        """
    else:
        ops_src = (
            "SELECT CAST(NULL AS VARCHAR) AS coenti, CAST(NULL AS INTEGER) AS anomes, "
            "CAST(NULL AS VARCHAR) AS lob_group_code, CAST(NULL AS VARCHAR) AS cmpid, 0.0 AS v WHERE FALSE"
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE gold.gold_reinsurer_operations_monthly AS
        SELECT coenti, anomes, CAST(anomes // 100 AS INTEGER) AS year, lob_group_code, {metric_sums}
        FROM ({ops_src}) s
        WHERE anomes IS NOT NULL AND coenti IS NOT NULL
        GROUP BY coenti, anomes, lob_group_code
        """
    )

    return [
        "gold_pension_monthly",
        "gold_pension_uf_monthly",
        "gold_reinsurance_cessions_monthly",
        "gold_reinsurer_operations_monthly",
    ]
