"""Fase 5, passo 1: descoberta das bases de previdência e de resseguro já carregadas no bronze.

Lê o DuckDB do projeto em modo somente leitura e grava um relatório em Markdown com, para
cada tabela: colunas e tipos, linhas, período coberto, número de companhias, os totais das
colunas de valor por ano (acumulado até o último mês de cada ano) e uma amostra de linhas.
O relatório é o insumo para desenhar os modelos gold dos segmentos Previdência e Resseguro.

Uso:
    .venv\\Scripts\\python.exe audit\\descobrir_previdencia_resseguro.py
Saída:
    audit/descoberta_previdencia_resseguro.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from etl.config import DUCKDB_PATH

OUT = ROOT / "audit" / "descoberta_previdencia_resseguro.md"

# Tabelas do SES ligadas a previdência e a resseguro (Documentacao_das_tabelas.rtf da SUSEP).
TABELAS = {
    "Previdência": [
        "ses_contrib_benef",        # contribuições e benefícios por tipo de produto
        "ses_pgbl_contrib",         # PGBL: contribuições por UF
        "ses_pgbl_uf",
        "ses_pgbl_fundos",          # PGBL: provisão (fundos)
        "ses_pgbl_resgates",
        "ses_vgbl_fundos",          # VGBL: provisão matemática de benefícios a conceder
        "ses_vgbl_resgates",
        "ses_prev_uf",
        "ses_prev_cap_uf",
        "ses_prev_trad_resgates",   # previdência tradicional: resgates
        "ses_prov_segprev",         # seguradoras: provisão das operações de previdência
        "ses_transferenciasexternas",  # portabilidades externas
        "ses_quantprev_part",
        "ses_quantprev_benef",
    ],
    "Resseguro": [
        "ses_cessoes_recebidas",    # resseguro e retrocessão por cessionária (quadros 51 e 51R)
        "ses_limite_ret",
        "limiteretproxvig",
    ],
}

PERIOD_CANDIDATES = ("damesano", "anomes", "dataref")
ENTITY_CANDIDATES = ("coenti", "codenti", "cod_entidade")
NUMERIC_TYPES = ("DOUBLE", "DECIMAL", "BIGINT", "INTEGER", "HUGEINT", "FLOAT", "REAL")


def _fmt_bi(v: float | None) -> str:
    if v is None:
        return "N/D"
    return f"{float(v) / 1e9:,.3f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _table_exists(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    return bool(con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'bronze' AND lower(table_name) = ?",
        [name.lower()],
    ).fetchone()[0])


def _describe(con: duckdb.DuckDBPyConnection, name: str) -> list[str]:
    lines: list[str] = [f"### `bronze.{name}`", ""]
    cols = con.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'bronze' AND lower(table_name) = ? ORDER BY ordinal_position",
        [name.lower()],
    ).fetchall()
    lower = {c.lower(): c for c, _ in cols}
    period = next((lower[c] for c in PERIOD_CANDIDATES if c in lower), None)
    entity = next((lower[c] for c in ENTITY_CANDIDATES if c in lower), None)
    numeric = [c for c, t in cols if t.upper().startswith(NUMERIC_TYPES) and c.lower() not in PERIOD_CANDIDATES]
    # Valores que vieram como texto com vírgula decimal também contam como valor.
    text_values = [c for c, t in cols if t.upper().startswith("VARCHAR") and c.lower() in (
        "valor", "contrib", "benef", "cessao", "recuperacao", "fundos", "resg_total", "resg_parcial",
        "quantidade", "valorcontribuicoes",
    )]

    n = con.execute(f'SELECT COUNT(*) FROM bronze."{name}"').fetchone()[0]
    lines.append(f"- Linhas: {n:,}".replace(",", "."))
    lines.append("- Colunas: " + ", ".join(f"`{c}` ({t})" for c, t in cols))
    if entity:
        ents = con.execute(f'SELECT COUNT(DISTINCT "{entity}") FROM bronze."{name}"').fetchone()[0]
        lines.append(f"- Companhias distintas (`{entity}`): {ents}")
    if period:
        lo, hi = con.execute(f'SELECT MIN(TRIM(CAST("{period}" AS VARCHAR))), MAX(TRIM(CAST("{period}" AS VARCHAR))) FROM bronze."{name}"').fetchone()
        lines.append(f"- Período (`{period}`): {lo} a {hi}")

    value_cols = numeric + text_values
    if period and value_cols:
        exprs = ", ".join(
            f'SUM(TRY_CAST(REPLACE(REPLACE(CAST("{c}" AS VARCHAR), \'.\', \'\'), \',\', \'.\') AS DOUBLE)) AS "{c}"'
            if c in text_values else f'SUM("{c}") AS "{c}"'
            for c in value_cols
        )
        # Soma por ano, só do último mês disponível de cada ano (as bases costumam ser acumuladas no ano)
        rows = con.execute(
            f"""
            WITH t AS (SELECT *, TRIM(CAST("{period}" AS VARCHAR)) AS _p FROM bronze."{name}"),
            last_m AS (SELECT LEFT(_p, 4) AS ano, MAX(_p) AS ultimo FROM t GROUP BY 1)
            SELECT l.ano, l.ultimo, {exprs}
            FROM t JOIN last_m l ON t._p = l.ultimo
            GROUP BY 1, 2 ORDER BY 1 DESC LIMIT 6
            """
        ).fetchall()
        if rows:
            lines += ["", "Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:", ""]
            lines.append("| Ano | Mês | " + " | ".join(value_cols) + " |")
            lines.append("|---|---|" + "---|" * len(value_cols))
            for r in rows:
                lines.append(f"| {r[0]} | {r[1]} | " + " | ".join(_fmt_bi(v) for v in r[2:]) + " |")
        # Mesmo total somando todos os meses do último ano: se for muito maior, a base é mensal.
        last_year = con.execute(f'SELECT MAX(LEFT(TRIM(CAST("{period}" AS VARCHAR)), 4)) FROM bronze."{name}"').fetchone()[0]
        if last_year and value_cols:
            c0 = value_cols[0]
            expr0 = (f'SUM(TRY_CAST(REPLACE(REPLACE(CAST("{c0}" AS VARCHAR), \'.\', \'\'), \',\', \'.\') AS DOUBLE))'
                     if c0 in text_values else f'SUM("{c0}")')
            tot = con.execute(
                f'SELECT {expr0} FROM bronze."{name}" WHERE LEFT(TRIM(CAST("{period}" AS VARCHAR)), 4) = ?',
                [last_year],
            ).fetchone()[0]
            lines.append(f"\nSoma de todos os meses de {last_year} em `{c0}`: R$ {_fmt_bi(tot)} bi")

    for extra in ("tipoprod", "tipo_cessao", "grupo", "tipotransf", "tipoplano"):
        if extra in lower:
            vals = con.execute(
                f'SELECT TRIM(CAST("{lower[extra]}" AS VARCHAR)) AS v, COUNT(*) FROM bronze."{name}" GROUP BY 1 ORDER BY 2 DESC LIMIT 15'
            ).fetchall()
            lines.append(f"\nValores de `{lower[extra]}`: " + ", ".join(f"{v} ({c})" for v, c in vals))

    sample = con.execute(f'SELECT * FROM bronze."{name}" LIMIT 5').fetchall()
    if sample:
        lines += ["", "Amostra:", "", "| " + " | ".join(c for c, _ in cols) + " |", "|" + "---|" * len(cols)]
        for r in sample:
            lines.append("| " + " | ".join(str(v) for v in r) + " |")
    lines.append("")
    return lines


def build_report(db_path: Path = DUCKDB_PATH) -> str:
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        out = [
            "# Descoberta: bases de previdência e resseguro (Fase 5)",
            "",
            f"Gerado a partir de `{db_path.name}`. Somente leitura.",
            "",
        ]
        for segmento, tabelas in TABELAS.items():
            out += [f"## {segmento}", ""]
            for t in tabelas:
                if not _table_exists(con, t):
                    out += [f"### `bronze.{t}`", "", "- Não carregada no bronze.", ""]
                    continue
                try:
                    out += _describe(con, t)
                except duckdb.Error as exc:  # relatório de descoberta: registra e segue
                    out += [f"### `bronze.{t}`", "", f"- Erro ao ler: {exc}", ""]
        # Quadro 23 por tipo de companhia: quanto da DRE de mercado é de resseguradores
        try:
            rows = con.execute(
                """
                SELECT period_id, entity_reporting_type, COUNT(*), SUM(dre_technical_result), SUM(dre_net_income)
                FROM gold.gold_dre_entity_periods
                WHERE RIGHT(period_id, 2) = '12'
                GROUP BY 1, 2 ORDER BY 1 DESC, 2 LIMIT 8
                """
            ).fetchall()
            out += ["## DRE (Quadro 23) por tipo de companhia", "",
                    "| Competência | Tipo | Companhias | Resultado técnico (R$ bi) | Lucro (R$ bi) |",
                    "|---|---|---|---|---|"]
            out += [f"| {r[0]} | {r[1]} | {r[2]} | {_fmt_bi(r[3])} | {_fmt_bi(r[4])} |" for r in rows]
            out.append("")
        except duckdb.Error as exc:
            out += ["## DRE (Quadro 23) por tipo de companhia", "", f"- Erro ao ler: {exc}", ""]
        return "\n".join(out)
    finally:
        con.close()


def main() -> None:
    OUT.write_text(build_report(), encoding="utf-8")
    print(f"Relatório gravado em {OUT}")


if __name__ == "__main__":
    main()
