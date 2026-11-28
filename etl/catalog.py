"""Official SUSEP/SES account catalog generator from Ses_campos.csv and Solvency schema."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import duckdb

from etl.config import (
    CATALOG_CSV_PATH,
    CATALOG_MD_PATH,
    DEFAULT_MARKET,
    RAW_EXTRACT_DIR,
    MarketMetadata,
)

TARGET_QUADROS = ("22A", "22P", "23")

QUADRO_LABELS: dict[str, str] = {
    "22A": "Balanço Patrimonial (Ativo)",
    "22P": "Balanço Patrimonial (Passivo e Patrimônio Líquido)",
    "23": "Demonstração do Resultado do Exercício (DRE)",
    "SOLVENCIA": "Solvência e Margem (Ses_pl_margem)",
}

# Canonical Solvency fields from Ses_pl_margem.csv (official SUSEP FIP / SES solvency table)
SOLVENCY_CATALOG_ROWS: list[dict[str, str | int]] = [
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "pl",
        "noitem": "Patrimônio Líquido Contábil (PL)",
        "indent_level": 0,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "AjustesContabeis",
        "noitem": "Ajustes Contábeis para Apuração do PLA",
        "indent_level": 1,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "plajustado",
        "noitem": "Patrimônio Líquido Ajustado (PLA - Critério Anterior / Intermediário)",
        "indent_level": 0,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "AjustesEconomicos",
        "noitem": "Ajustes Econômicos para Apuração do Novo PLA",
        "indent_level": 1,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "NovoPla",
        "noitem": "Patrimônio Líquido Ajustado Vigente (Novo PLA = PL + Ajustes Contábeis + Ajustes Econômicos)",
        "indent_level": 0,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "margem",
        "noitem": "Margem de Solvência (Regra Histórica / Legada)",
        "indent_level": 0,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "CMR",
        "noitem": "Capital Mínimo Requerido (CMR)",
        "indent_level": 0,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "Ses_pl_margem.csv",
    },
    {
        "quadro": "SOLVENCIA",
        "quadro_nome": QUADRO_LABELS["SOLVENCIA"],
        "nuitem": "solvency_ratio",
        "noitem": "Índice de Solvência (PLA Efetivo / CMR)",
        "indent_level": 0,
        "mercado": "TODOS",
        "inivigencia": "199905",
        "fimvigencia": "210001",
        "is_active": "true",
        "source_table": "gold.fact_solvency (derivado de Ses_pl_margem.csv)",
    },
]


@dataclass
class CatalogSummary:
    """Summary counts for the generated SUSEP/SES account catalog."""

    total_rows: int
    counts_by_quadro: dict[str, int]
    active_counts_by_quadro: dict[str, int]
    csv_path: Path
    md_path: Path


def generate_ses_catalog(
    campos_csv_path: Path | None = None,
    output_csv_path: Path = CATALOG_CSV_PATH,
    output_md_path: Path = CATALOG_MD_PATH,
    market: MarketMetadata = DEFAULT_MARKET,
) -> CatalogSummary:
    """Generate official SUSEP account catalog CSV and Markdown from Ses_campos.csv."""
    if campos_csv_path is None:
        campos_csv_path = RAW_EXTRACT_DIR / "Ses_campos.csv"
    campos_csv_path = Path(campos_csv_path)
    if not campos_csv_path.exists():
        raise FileNotFoundError(f"Ses_campos.csv not found at {campos_csv_path}")

    output_csv_path = Path(output_csv_path)
    output_md_path = Path(output_md_path)
    output_csv_path.parent.mkdir(parents=True, exist_ok=True)
    output_md_path.parent.mkdir(parents=True, exist_ok=True)

    path_sql = campos_csv_path.resolve().as_posix().replace("'", "''")
    query = f"""
        SELECT
            TRIM(nuquad) AS quadro,
            TRIM(nuitem) AS nuitem,
            TRIM(noitem) AS noitem,
            LENGTH(RTRIM(noitem)) - LENGTH(TRIM(noitem)) AS indent_level,
            COALESCE(NULLIF(TRIM(mercado), ''), 'TODOS') AS mercado,
            TRIM(inivigencia) AS inivigencia,
            TRIM(fimvigencia) AS fimvigencia
        FROM read_csv(
            '{path_sql}',
            delim=';',
            header=true,
            encoding='cp1252',
            all_varchar=true,
            strict_mode=false
        )
        WHERE TRIM(nuquad) IN ('22A', '22P', '23')
        ORDER BY
            TRIM(nuquad),
            TRY_CAST(TRIM(nuitem) AS INTEGER) NULLS LAST,
            TRIM(nuitem),
            TRIM(inivigencia)
    """

    with duckdb.connect() as con:
        rows_raw = con.execute(query).fetchall()

    records: list[dict[str, str | int]] = []
    for quadro, nuitem, noitem, indent_level, mercado, inivigencia, fimvigencia in rows_raw:
        is_active = "true" if (fimvigencia and fimvigencia >= "202601") else "false"
        records.append(
            {
                "country_code": market.country_code,
                "regulator": market.regulator,
                "reporting_standard": market.reporting_standard,
                "quadro": quadro,
                "quadro_nome": QUADRO_LABELS.get(quadro, quadro),
                "nuitem": nuitem,
                "noitem": noitem,
                "indent_level": int(indent_level or 0),
                "mercado": mercado,
                "inivigencia": inivigencia,
                "fimvigencia": fimvigencia,
                "is_active": is_active,
                "source_table": "Ses_campos.csv",
            }
        )

    for solv in SOLVENCY_CATALOG_ROWS:
        records.append(
            {
                "country_code": market.country_code,
                "regulator": market.regulator,
                "reporting_standard": market.reporting_standard,
                **solv,
            }
        )

    fieldnames = [
        "country_code",
        "regulator",
        "reporting_standard",
        "quadro",
        "quadro_nome",
        "nuitem",
        "noitem",
        "indent_level",
        "mercado",
        "inivigencia",
        "fimvigencia",
        "is_active",
        "source_table",
    ]
    with output_csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    counts_by_quadro: dict[str, int] = {}
    active_counts_by_quadro: dict[str, int] = {}
    for rec in records:
        q = str(rec["quadro"])
        counts_by_quadro[q] = counts_by_quadro.get(q, 0) + 1
        if rec["is_active"] == "true":
            active_counts_by_quadro[q] = active_counts_by_quadro.get(q, 0) + 1

    _write_catalog_markdown(
        records=records,
        counts_by_quadro=counts_by_quadro,
        active_counts_by_quadro=active_counts_by_quadro,
        output_md_path=output_md_path,
    )

    return CatalogSummary(
        total_rows=len(records),
        counts_by_quadro=counts_by_quadro,
        active_counts_by_quadro=active_counts_by_quadro,
        csv_path=output_csv_path,
        md_path=output_md_path,
    )


def _write_catalog_markdown(
    records: list[dict[str, str | int]],
    counts_by_quadro: dict[str, int],
    active_counts_by_quadro: dict[str, int],
    output_md_path: Path,
) -> None:
    lines: list[str] = [
        "# Catálogo Oficial de Contas SES / SUSEP (Quadros 22A, 22P, 23 e Solvência)",
        "",
        "Catálogo gerado automaticamente a partir de `Ses_campos.csv` e do esquema oficial de `Ses_pl_margem.csv` extraídos de `BaseCompleta.zip` (SUSEP/SES).",
        "",
        "## 1. Resumo por Quadro",
        "",
        "| Quadro | Descrição | Total de Contas/Campos | Ativos (vigência >= 202601) |",
        "| --- | --- | ---: | ---: |",
    ]
    for quadro in ("22A", "22P", "23", "SOLVENCIA"):
        lines.append(
            f"| `{quadro}` | {QUADRO_LABELS[quadro]} | "
            f"{counts_by_quadro.get(quadro, 0)} | {active_counts_by_quadro.get(quadro, 0)} |"
        )

    lines.extend(
        [
            "",
            "## 2. Contas Canônicas Utilizadas nos Modelos Analíticos (Gold)",
            "",
            "| Papel Analítico | Quadro | Código (`nuitem`) | Descrição Oficial | Início Vigência | Fim Vigência |",
            "| --- | --- | --- | --- | --- | --- |",
            "| Total do Ativo | `22A` | `1039` | TOTAL DO ATIVO | `199901` | `210001` |",
            "| Total do Passivo + PL | `22P` | `1600` | TOTAL DO PASSIVO | `199901` | `210001` |",
            "| Patrimônio Líquido (vigente) | `22P` | `3333` | PATRIMÔNIO LÍQUIDO | `200301` | `210001` |",
            "| Patrimônio Líquido (histórico) | `22P` | `1555` | PATRIMÔNIO LÍQUIDO | `199901` | `200212` |",
            "| Lucro Líquido / Prejuízo (Seg/Prev/Cap) | `23` | `518` | (=) LUCRO LÍQUIDO / PREJUÍZO | `199901` | `210001` |",
            "| Lucro Líquido / Prejuízo (Resseguro) | `23` | `6579` | (=) LUCRO LÍQUIDO / PREJUÍZO | `200804` | `210001` |",
            "| Novo PLA (Solvência) | `SOLVENCIA` | `NovoPla` | Patrimônio Líquido Ajustado Vigente | `199905` | `210001` |",
            "| CMR (Solvência) | `SOLVENCIA` | `CMR` | Capital Mínimo Requerido | `199905` | `210001` |",
            "",
            "## 3. Esquema de Solvência (`Ses_pl_margem.csv`)",
            "",
            "| Campo (`nuitem`) | Descrição | Início Vigência | Fim Vigência | Origem |",
            "| --- | --- | --- | --- | --- |",
        ]
    )

    for rec in records:
        if rec["quadro"] == "SOLVENCIA":
            lines.append(
                f"| `{rec['nuitem']}` | {rec['noitem']} | `{rec['inivigencia']}` | "
                f"`{rec['fimvigencia']}` | `{rec['source_table']}` |"
            )

    for quadro in ("22A", "22P", "23"):
        q_rows = [r for r in records if r["quadro"] == quadro and r["is_active"] == "true"]
        lines.extend(
            [
                "",
                f"## 4.{TARGET_QUADROS.index(quadro) + 1}. Contas Vigentes do Quadro `{quadro}` ({QUADRO_LABELS[quadro]})",
                "",
                f"Total de contas vigentes exibidas: **{len(q_rows)}** (catálogo completo incluindo contas encerradas disponível em `catalogo_contas_ses.csv`).",
                "",
                "| Código (`nuitem`) | Descrição (`noitem`) | Nível | Início Vigência | Fim Vigência |",
                "| --- | --- | ---: | --- | --- |",
            ]
        )
        for rec in q_rows:
            desc = str(rec["noitem"]).replace("|", "/")
            lines.append(
                f"| `{rec['nuitem']}` | {desc} | {rec['indent_level']} | "
                f"`{rec['inivigencia']}` | `{rec['fimvigencia']}` |"
            )

    output_md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
