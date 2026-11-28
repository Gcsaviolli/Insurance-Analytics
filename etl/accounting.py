"""Accounting validation and data quality checks for SUSEP/SES financial data."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb

from etl.config import DUCKDB_PATH


@dataclass
class AccountingAuditReport:
    """Structured results of Balance Sheet, validity date, and Solvency checks."""

    tolerance: float
    total_entity_months_checked: int
    balanced_count: int
    mismatch_count: int
    pass_rate_pct: float
    max_abs_diff: float
    top_mismatches: list[dict[str, Any]] = field(default_factory=list)

    # Validity date check (Ses_balanco vs Ses_campos inivigencia/fimvigencia)
    validity_total_rows: int = 0
    validity_in_window_rows: int = 0
    validity_out_of_window_rows: int = 0
    validity_unknown_account_rows: int = 0
    validity_in_window_pct: float = 0.0

    # Solvency (PLA / CMR) completeness
    solvency_total_rows: int = 0
    solvency_missing_pla_rows: int = 0
    solvency_missing_cmr_rows: int = 0
    solvency_positive_cmr_rows: int = 0
    solvency_compliant_rows: int = 0
    solvency_non_compliant_rows: int = 0
    solvency_latest_month: str | None = None
    solvency_latest_entities: int = 0
    solvency_latest_compliant: int = 0


def run_accounting_validation(
    db_path: Path = DUCKDB_PATH,
    tolerance: float = 1.0,
    top_mismatches_limit: int = 20,
) -> AccountingAuditReport:
    """Run accounting identity, validity date, and solvency completeness audits."""
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB warehouse not found: {db_path}")

    with duckdb.connect(str(db_path)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS gold")

        # 1. Ativo == Passivo + PL check (materialized in gold.audit_accounting_balance)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.audit_accounting_balance AS
            SELECT
                country_code,
                regulator,
                currency,
                reporting_standard,
                reference_month,
                coenti,
                total_assets,
                total_liabilities_and_equity,
                total_equity,
                total_liabilities,
                balance_diff,
                ABS(balance_diff) AS abs_diff,
                {float(tolerance)} AS tolerance,
                (ABS(balance_diff) <= {float(tolerance)}) AS is_balanced
            FROM gold.gold_balance_sheet
            WHERE total_assets IS NOT NULL
              AND total_liabilities_and_equity IS NOT NULL
            ORDER BY abs_diff DESC, reference_month DESC, coenti
            """
        )
        con.execute(
            "CREATE OR REPLACE VIEW main.audit_accounting_balance AS "
            "SELECT * FROM gold.audit_accounting_balance"
        )

        bs_stats = con.execute(
            """
            SELECT
                COUNT(*) AS total_checked,
                COALESCE(SUM(CASE WHEN is_balanced THEN 1 ELSE 0 END), 0) AS balanced_cnt,
                COALESCE(SUM(CASE WHEN NOT is_balanced THEN 1 ELSE 0 END), 0) AS mismatch_cnt,
                COALESCE(MAX(abs_diff), 0.0) AS max_abs_diff
            FROM gold.audit_accounting_balance
            """
        ).fetchone()
        total_checked = int(bs_stats[0] or 0)
        balanced_cnt = int(bs_stats[1] or 0)
        mismatch_cnt = int(bs_stats[2] or 0)
        max_abs_diff = round(float(bs_stats[3] or 0.0), 2)
        pass_rate_pct = round((balanced_cnt / total_checked) * 100.0, 4) if total_checked else 0.0

        mismatch_rows = con.execute(
            """
            SELECT reference_month, coenti, total_assets, total_liabilities_and_equity, balance_diff
            FROM gold.audit_accounting_balance
            WHERE NOT is_balanced
            ORDER BY abs_diff DESC, reference_month DESC
            LIMIT ?
            """,
            [top_mismatches_limit],
        ).fetchall()
        top_mismatches = [
            {
                "reference_month": str(r[0]),
                "coenti": str(r[1]),
                "total_assets": round(float(r[2]), 2),
                "total_liabilities_and_equity": round(float(r[3]), 2),
                "balance_diff": round(float(r[4]), 2),
            }
            for r in mismatch_rows
        ]

        # 2. Validity date check (inivigencia / fimvigencia) for SES_Balanco (>= 199901)
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.audit_validity_dates AS
            WITH valid_windows AS (
                SELECT DISTINCT
                    quadro,
                    account_id,
                    inivigencia,
                    fimvigencia
                FROM gold.dim_accounts
                WHERE quadro IN ('22A', '22P', '23')
            ),
            known_accounts AS (
                SELECT DISTINCT quadro, account_id
                FROM valid_windows
            ),
            classified AS (
                SELECT
                    b.quadro,
                    CASE
                        WHEN EXISTS (
                            SELECT 1
                            FROM valid_windows w
                            WHERE w.quadro = b.quadro
                              AND w.account_id = b.cmpid
                              AND b.damesano BETWEEN w.inivigencia AND w.fimvigencia
                        ) THEN 'valid_in_window'
                        WHEN EXISTS (
                            SELECT 1
                            FROM known_accounts k
                            WHERE k.quadro = b.quadro
                              AND k.account_id = b.cmpid
                        ) THEN 'out_of_validity_window'
                        ELSE 'unknown_account_id'
                    END AS validity_status
                FROM bronze.ses_balanco b
                WHERE b.quadro IN ('22A', '22P', '23')
                  AND b.damesano >= '199901'
            )
            SELECT
                quadro,
                validity_status,
                COUNT(*) AS row_count
            FROM classified
            GROUP BY quadro, validity_status
            ORDER BY quadro, validity_status
            """
        )
        con.execute(
            "CREATE OR REPLACE VIEW main.audit_validity_dates AS "
            "SELECT * FROM gold.audit_validity_dates"
        )

        val_rows = con.execute(
            "SELECT validity_status, SUM(row_count) FROM gold.audit_validity_dates GROUP BY 1"
        ).fetchall()
        val_map = {str(r[0]): int(r[1]) for r in val_rows}
        val_in = val_map.get("valid_in_window", 0)
        val_out = val_map.get("out_of_validity_window", 0)
        val_unk = val_map.get("unknown_account_id", 0)
        val_total = val_in + val_out + val_unk
        val_pct = round((val_in / val_total) * 100.0, 4) if val_total else 0.0

        # 3. PLA / CMR Solvency completeness
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.audit_solvency_completeness AS
            SELECT
                reference_month,
                COUNT(*) AS entity_count,
                SUM(CASE WHEN pla IS NULL THEN 1 ELSE 0 END) AS missing_pla_count,
                SUM(CASE WHEN cmr IS NULL THEN 1 ELSE 0 END) AS missing_cmr_count,
                SUM(CASE WHEN cmr > 0 THEN 1 ELSE 0 END) AS positive_cmr_count,
                SUM(CASE WHEN is_compliant IS TRUE THEN 1 ELSE 0 END) AS compliant_count,
                SUM(CASE WHEN is_compliant IS FALSE THEN 1 ELSE 0 END) AS non_compliant_count
            FROM gold.gold_solvency
            GROUP BY reference_month
            ORDER BY reference_month
            """
        )
        con.execute(
            "CREATE OR REPLACE VIEW main.audit_solvency_completeness AS "
            "SELECT * FROM gold.audit_solvency_completeness"
        )

        solv_totals = con.execute(
            """
            SELECT
                COALESCE(SUM(entity_count), 0),
                COALESCE(SUM(missing_pla_count), 0),
                COALESCE(SUM(missing_cmr_count), 0),
                COALESCE(SUM(positive_cmr_count), 0),
                COALESCE(SUM(compliant_count), 0),
                COALESCE(SUM(non_compliant_count), 0)
            FROM gold.audit_solvency_completeness
            """
        ).fetchone()

        latest_solv = con.execute(
            """
            SELECT reference_month, entity_count, compliant_count
            FROM gold.audit_solvency_completeness
            ORDER BY reference_month DESC
            LIMIT 1
            """
        ).fetchone()

    return AccountingAuditReport(
        tolerance=tolerance,
        total_entity_months_checked=total_checked,
        balanced_count=balanced_cnt,
        mismatch_count=mismatch_cnt,
        pass_rate_pct=pass_rate_pct,
        max_abs_diff=max_abs_diff,
        top_mismatches=top_mismatches,
        validity_total_rows=val_total,
        validity_in_window_rows=val_in,
        validity_out_of_window_rows=val_out,
        validity_unknown_account_rows=val_unk,
        validity_in_window_pct=val_pct,
        solvency_total_rows=int(solv_totals[0] or 0),
        solvency_missing_pla_rows=int(solv_totals[1] or 0),
        solvency_missing_cmr_rows=int(solv_totals[2] or 0),
        solvency_positive_cmr_rows=int(solv_totals[3] or 0),
        solvency_compliant_rows=int(solv_totals[4] or 0),
        solvency_non_compliant_rows=int(solv_totals[5] or 0),
        solvency_latest_month=str(latest_solv[0]) if latest_solv else None,
        solvency_latest_entities=int(latest_solv[1]) if latest_solv else 0,
        solvency_latest_compliant=int(latest_solv[2]) if latest_solv else 0,
    )
