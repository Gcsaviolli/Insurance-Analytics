"""Bronze layer ingestion: loads 100% of SUSEP BaseCompleta.zip CSVs into DuckDB and Parquet."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from etl.config import (
    DEFAULT_MARKET,
    DUCKDB_PATH,
    PARQUET_DIR,
    RAW_EXTRACT_DIR,
    MarketMetadata,
)

# LimiteRetProxVig.csv is published by SUSEP without a header row.
HEADERLESS_SCHEMAS: dict[str, list[str]] = {
    "limiteretproxvig": ["coenti", "noenti", "coramo", "valor", "damesano"],
}

# Tables with explicit typed numeric columns for high-performance analytics in DuckDB.
TYPED_NUMERIC_COLUMNS: dict[str, set[str]] = {
    "ses_balanco": {"valor"},
    "ses_pl_margem": {
        "plajustado",
        "margem",
        "pl",
        "ajustescontabeis",
        "ajusteseconomicos",
        "novopla",
        "cmr",
    },
    "ses_seguros": {
        "premio_direto",
        "premio_de_seguros",
        "premio_retido",
        "premio_ganho",
        "sinistro_direto",
        "sinistro_retido",
        "desp_com",
        "premio_emitido2",
        "premio_emitido_cap",
        "despesa_resseguros",
        "sinistro_ocorrido",
        "receita_resseguro",
        "sinistros_ocorridos_cap",
        "recuperacao_sinistros_ocorridos_cap",
        "rvne",
        "conveniodpvat",
        "consorciosefundos",
    },
}

# Optional ORDER BY clauses to optimize DuckDB row-group zonemaps for analytical queries.
TABLE_SORT_KEYS: dict[str, str] = {
    "ses_balanco": "damesano, quadro, coenti, cmpid",
    "ses_pl_margem": "damesano, coenti",
    "ses_seguros": "damesano, coenti, coramo",
}


@dataclass
class IngestedTableInfo:
    """Summary metadata for a single ingested Bronze table."""

    table_name: str
    source_file: str
    row_count: int
    column_count: int
    parquet_path: str
    elapsed_seconds: float


def normalize_table_name(filename: str) -> str:
    """Convert a CSV filename into a clean lowercase SQL identifier."""
    stem = Path(filename).stem.lower()
    return re.sub(r"[^a-z0-9_]+", "_", stem).strip("_")


def _normalize_col_name(col: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", col.strip()).strip("_").lower()
    return cleaned or "col"


def _sql_quote_ident(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def _sql_quote_str(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


def _build_read_csv_sql(csv_path: Path, table_name: str) -> str:
    path_sql = _sql_quote_str(csv_path.resolve().as_posix())
    if table_name in HEADERLESS_SCHEMAS:
        cols = HEADERLESS_SCHEMAS[table_name]
        cols_dict = ", ".join(f"{_sql_quote_str(c)}: 'VARCHAR'" for c in cols)
        return (
            f"read_csv({path_sql}, delim=';', header=false, encoding='cp1252', "
            f"columns={{{cols_dict}}}, strict_mode=false, null_padding=true)"
        )
    return (
        f"read_csv({path_sql}, delim=';', header=true, encoding='cp1252', "
        f"all_varchar=true, strict_mode=false, null_padding=true)"
    )


def _ingest_single_csv(
    con: duckdb.DuckDBPyConnection,
    csv_path: Path,
    parquet_bronze_dir: Path,
    export_parquet: bool,
) -> IngestedTableInfo:
    t0 = time.perf_counter()
    table_name = normalize_table_name(csv_path.name)
    read_sql = _build_read_csv_sql(csv_path, table_name)

    # Probe raw column names from the CSV reader
    raw_cols = [desc[0] for desc in con.execute(f"SELECT * FROM {read_sql} LIMIT 0").description]

    # Deduplicate normalized column names if any CSV has duplicate headers
    seen: dict[str, int] = {}
    select_exprs: list[str] = []
    numeric_cols = TYPED_NUMERIC_COLUMNS.get(table_name, set())

    for raw_col in raw_cols:
        norm = _normalize_col_name(raw_col)
        if norm in seen:
            seen[norm] += 1
            norm = f"{norm}_{seen[norm]}"
        else:
            seen[norm] = 1

        q_raw = _sql_quote_ident(raw_col)
        q_norm = _sql_quote_ident(norm)

        if norm in numeric_cols:
            expr = (
                f"TRY_CAST(REPLACE(NULLIF(TRIM({q_raw}), ''), ',', '.') AS DOUBLE) AS {q_norm}"
            )
        elif table_name == "ses_campos" and norm == "noitem":
            # Preserve leading indentation spaces in Ses_campos.noitem for hierarchy detection
            expr = f"RTRIM({q_raw}) AS {q_norm}"
        else:
            expr = f"TRIM({q_raw}) AS {q_norm}"
        select_exprs.append(expr)

    order_clause = ""
    if table_name in TABLE_SORT_KEYS:
        order_clause = f" ORDER BY {TABLE_SORT_KEYS[table_name]}"

    full_table = f"bronze.{_sql_quote_ident(table_name)}"
    con.execute(
        f"CREATE OR REPLACE TABLE {full_table} AS "
        f"SELECT {', '.join(select_exprs)} FROM {read_sql}{order_clause}"
    )
    # Expose a convenience view in main schema so both `bronze.ses_balanco` and `SES_Balanco` work
    con.execute(
        f"CREATE OR REPLACE VIEW main.{_sql_quote_ident(table_name)} AS SELECT * FROM {full_table}"
    )

    row_count = int(con.execute(f"SELECT COUNT(*) FROM {full_table}").fetchone()[0])

    parquet_path_str = ""
    if export_parquet:
        parquet_file = parquet_bronze_dir / f"{table_name}.parquet"
        parquet_sql = _sql_quote_str(parquet_file.resolve().as_posix())
        con.execute(
            f"COPY {full_table} TO {parquet_sql} (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        parquet_path_str = str(parquet_file)

    elapsed = time.perf_counter() - t0
    return IngestedTableInfo(
        table_name=table_name,
        source_file=csv_path.name,
        row_count=row_count,
        column_count=len(raw_cols),
        parquet_path=parquet_path_str,
        elapsed_seconds=round(elapsed, 3),
    )


def ingest_bronze_layer(
    extract_dir: Path = RAW_EXTRACT_DIR,
    db_path: Path = DUCKDB_PATH,
    parquet_dir: Path = PARQUET_DIR,
    export_parquet: bool = True,
    market: MarketMetadata = DEFAULT_MARKET,
) -> list[IngestedTableInfo]:
    """Ingest 100% of extracted SUSEP CSV files into DuckDB bronze schema and Parquet."""
    extract_dir = Path(extract_dir)
    db_path = Path(db_path)
    parquet_dir = Path(parquet_dir)

    csv_files = sorted(extract_dir.glob("*.csv"), key=lambda p: p.name.lower())
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {extract_dir}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    parquet_bronze_dir = parquet_dir / "bronze"
    if export_parquet:
        parquet_bronze_dir.mkdir(parents=True, exist_ok=True)

    ingested: list[IngestedTableInfo] = []
    ingested_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    with duckdb.connect(str(db_path)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS bronze")
        con.execute("CREATE SCHEMA IF NOT EXISTS gold")

        for csv_path in csv_files:
            info = _ingest_single_csv(
                con=con,
                csv_path=csv_path,
                parquet_bronze_dir=parquet_bronze_dir,
                export_parquet=export_parquet,
            )
            ingested.append(info)
            print(
                f"[ingest] bronze.{info.table_name}: {info.row_count:,} rows, "
                f"{info.column_count} cols ({info.elapsed_seconds:.2f}s)",
                flush=True,
            )

        con.execute(
            """
            CREATE OR REPLACE TABLE bronze.ingestion_metadata (
                table_name VARCHAR,
                source_file VARCHAR,
                row_count BIGINT,
                column_count INTEGER,
                parquet_path VARCHAR,
                elapsed_seconds DOUBLE,
                ingested_at_utc VARCHAR,
                country_code VARCHAR,
                regulator VARCHAR,
                currency VARCHAR,
                reporting_standard VARCHAR
            )
            """
        )
        con.executemany(
            """
            INSERT INTO bronze.ingestion_metadata VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    item.table_name,
                    item.source_file,
                    item.row_count,
                    item.column_count,
                    item.parquet_path,
                    item.elapsed_seconds,
                    ingested_at,
                    market.country_code,
                    market.regulator,
                    market.currency,
                    market.reporting_standard,
                )
                for item in ingested
            ],
        )

    return ingested
