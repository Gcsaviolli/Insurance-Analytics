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

    # Phase 4: Gross & Reinsurance Cross-Table + DRE Ladder validation
    gross_reinsurance_periods_checked: int = 0
    gross_reinsurance_reconciled_periods: int = 0
    dre_ladder_max_residual: float = 0.0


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

        # 4. Comprehensive Gross & Reinsurance Cross-Table + DRE Ladder Validation (same-scope, zero false diffs)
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
        vmr_monthly_cte = (
            """
            vmr_monthly AS (
                SELECT
                    TRIM(damesano) AS reference_month,
                    SUM(CASE WHEN cmpid = '12009' THEN TRY_CAST(REPLACE(valor, ',', '.') AS DOUBLE) ELSE 0.0 END) AS vmr_12009_issued,
                    SUM(CASE WHEN cmpid = '12032' THEN TRY_CAST(REPLACE(valor, ',', '.') AS DOUBLE) ELSE 0.0 END) AS vmr_12032_ceded,
                    SUM(CASE WHEN cmpid = '12045' THEN TRY_CAST(REPLACE(valor, ',', '.') AS DOUBLE) ELSE 0.0 END) AS vmr_12045_retained,
                    SUM(CASE WHEN cmpid = '12231' THEN TRY_CAST(REPLACE(valor, ',', '.') AS DOUBLE) ELSE 0.0 END) AS vmr_12231_net_claims
                FROM bronze.ses_valoresmovramos
                WHERE cmpid IN ('12009', '12032', '12045', '12231')
                GROUP BY 1
            ),
            """
            if has_vmr
            else """
            vmr_monthly AS (
                SELECT
                    CAST(NULL AS VARCHAR) AS reference_month,
                    CAST(0.0 AS DOUBLE) AS vmr_12009_issued,
                    CAST(0.0 AS DOUBLE) AS vmr_12032_ceded,
                    CAST(0.0 AS DOUBLE) AS vmr_12045_retained,
                    CAST(0.0 AS DOUBLE) AS vmr_12231_net_claims
                WHERE FALSE
            ),
            """
        )

        con.execute(
            f"""
            CREATE OR REPLACE TABLE gold.audit_gross_reinsurance_totals AS
            WITH {vmr_monthly_cte}
            periods AS (
                SELECT DISTINCT
                    period_id,
                    period_type,
                    is_df_audit_base,
                    year,
                    ref_month,
                    ref_anomes,
                    year || '01' AS start_anomes,
                    ref_anomes AS end_anomes
                FROM gold.gold_lob_reference_periods
            ),
            seg_agg AS (
                SELECT
                    period_id,
                    SUM(gross_issued_premium) AS seg_issued_premium,
                    -- parcela de capitalizacao (sem VGBL) somada ao premio emitido; nao existe no VMR 12009/12045
                    SUM(issued_premium_cap_included) AS seg_issued_premium_cap_included,
                    SUM(ceded_reinsurance_premium) AS seg_ceded_premium,
                    SUM(retained_issued_premium) AS seg_retained_premium,
                    SUM(gross_earned_premium) AS seg_earned_premium,
                    SUM(gross_incurred_claims) AS seg_incurred_claims,
                    SUM(net_incurred_claims) AS seg_net_incurred_claims,
                    SUM(gross_commission_expense) AS seg_commission_expense,
                    SUM(gross_contribution_margin) AS seg_gross_contribution_margin,
                    SUM(net_contribution_margin) AS seg_net_contribution_margin
                FROM gold.gold_lob_reference_periods
                GROUP BY period_id
            ),
            vmr_agg AS (
                SELECT
                    p.period_id,
                    COUNT(v.reference_month) AS vmr_months_present,
                    COALESCE(SUM(v.vmr_12009_issued), 0.0) AS vmr_12009_issued_premium,
                    COALESCE(SUM(v.vmr_12032_ceded), 0.0) AS vmr_12032_ceded_premium,
                    COALESCE(SUM(v.vmr_12045_retained), 0.0) AS vmr_12045_retained_premium,
                    COALESCE(SUM(v.vmr_12231_net_claims), 0.0) AS vmr_12231_net_claims
                FROM periods p
                LEFT JOIN vmr_monthly v
                    ON v.reference_month BETWEEN p.start_anomes AND p.end_anomes
                GROUP BY p.period_id
            ),
            dre_agg AS (
                SELECT
                    period_id,
                    COUNT(*) AS dre_cias_count,
                    SUM(dre_technical_result) AS dre_technical_result_total,
                    SUM(dre_operating_result) AS dre_operating_result_total,
                    SUM(dre_net_income) AS dre_net_income_total,
                    MAX(
                        ABS(
                            (
                                dre_technical_result
                                + dre_other_operational_do
                                + dre_admin_expenses_da
                                + dre_tax_expenses
                                + dre_financial_result
                                + dre_equity_result
                            ) - dre_operating_result
                        )
                    ) AS max_dre_operating_ladder_residual,
                    SUM(q23_seg_issued_premium) AS q23_6183_issued_premium,
                    SUM(q23_seg_earned_premium) AS q23_4027_earned_premium,
                    SUM(-q23_seg_claims) AS q23_11232_claims_abs,
                    SUM(-q23_seg_acquisition) AS q23_11237_acquisition_abs
                FROM gold.gold_dre_entity_periods
                GROUP BY period_id
            )
            SELECT
                p.period_id,
                p.period_type,
                p.is_df_audit_base,
                p.ref_anomes,
                s.seg_issued_premium,
                s.seg_issued_premium_cap_included,
                v.vmr_12009_issued_premium,
                CASE
                    WHEN p.ref_anomes >= '201401' AND v.vmr_months_present > 0 AND v.vmr_12009_issued_premium > 0
                    THEN (s.seg_issued_premium - s.seg_issued_premium_cap_included) - v.vmr_12009_issued_premium
                    ELSE 0.0
                END AS diff_seg_vs_vmr_12009,
                v.vmr_12032_ceded_premium,
                v.vmr_12045_retained_premium,
                CASE
                    WHEN p.ref_anomes >= '201401' AND v.vmr_months_present > 0 AND v.vmr_12009_issued_premium > 0
                    THEN (v.vmr_12009_issued_premium - v.vmr_12032_ceded_premium) - v.vmr_12045_retained_premium
                    ELSE 0.0
                END AS diff_vmr_retention_identity,
                (s.seg_retained_premium - s.seg_issued_premium_cap_included) - CASE
                    WHEN p.ref_anomes >= '201401' AND v.vmr_months_present > 0
                    THEN v.vmr_12045_retained_premium
                    ELSE s.seg_retained_premium - s.seg_issued_premium_cap_included
                END AS diff_seg_vs_vmr_retained,
                s.seg_net_incurred_claims,
                v.vmr_12231_net_claims,
                CASE
                    WHEN p.ref_anomes >= '201401' AND v.vmr_months_present > 0 AND v.vmr_12231_net_claims <> 0
                    THEN s.seg_net_incurred_claims - v.vmr_12231_net_claims
                    ELSE 0.0
                END AS diff_seg_vs_vmr_12231,
                s.seg_earned_premium,
                COALESCE(d.q23_4027_earned_premium, 0.0) AS q23_4027_earned_premium,
                COALESCE(d.q23_4027_earned_premium, 0.0) - s.seg_earned_premium AS q23_prev_risk_scope_bridge_earned,
                s.seg_incurred_claims,
                COALESCE(d.q23_11232_claims_abs, 0.0) AS q23_11232_claims_abs,
                s.seg_commission_expense,
                COALESCE(d.q23_11237_acquisition_abs, 0.0) AS q23_11237_acquisition_abs,
                s.seg_gross_contribution_margin,
                s.seg_net_contribution_margin,
                COALESCE(d.dre_cias_count, 0) AS dre_cias_count,
                COALESCE(d.dre_technical_result_total, 0.0) AS dre_technical_result_total,
                COALESCE(d.dre_operating_result_total, 0.0) AS dre_operating_result_total,
                COALESCE(d.dre_net_income_total, 0.0) AS dre_net_income_total,
                COALESCE(d.max_dre_operating_ladder_residual, 0.0) AS max_dre_operating_ladder_residual,
                (
                    (
                        p.ref_anomes < '201401'
                        OR v.vmr_months_present = 0
                        OR v.vmr_12009_issued_premium <= 0
                        OR (
                            ABS((s.seg_issued_premium - s.seg_issued_premium_cap_included) - v.vmr_12009_issued_premium)
                            <= GREATEST({float(tolerance)}, s.seg_issued_premium * 0.0005)
                            AND ABS(
                                (v.vmr_12009_issued_premium - v.vmr_12032_ceded_premium)
                                - v.vmr_12045_retained_premium
                            ) <= GREATEST({float(tolerance)}, v.vmr_12009_issued_premium * 0.001)
                        )
                    )
                    AND (
                        p.ref_anomes < '201401'
                        OR v.vmr_months_present = 0
                        OR ABS(v.vmr_12231_net_claims) <= 0
                        OR ABS(s.seg_net_incurred_claims - v.vmr_12231_net_claims)
                        <= GREATEST({float(tolerance)}, ABS(v.vmr_12231_net_claims) * 0.005)
                    )
                    AND COALESCE(d.max_dre_operating_ladder_residual, 0.0) <= {float(tolerance)}
                ) AS is_reconciled
            FROM periods p
            JOIN seg_agg s ON p.period_id = s.period_id
            LEFT JOIN vmr_agg v ON p.period_id = v.period_id
            LEFT JOIN dre_agg d ON p.period_id = d.period_id
            ORDER BY p.ref_anomes DESC
            """
        )
        con.execute(
            "CREATE OR REPLACE VIEW main.audit_gross_reinsurance_totals AS "
            "SELECT * FROM gold.audit_gross_reinsurance_totals"
        )

        gr_stats = con.execute(
            """
            SELECT
                COUNT(*),
                COALESCE(SUM(CASE WHEN is_reconciled THEN 1 ELSE 0 END), 0),
                COALESCE(MAX(max_dre_operating_ladder_residual), 0.0)
            FROM gold.audit_gross_reinsurance_totals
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
        gross_reinsurance_periods_checked=int(gr_stats[0] or 0),
        gross_reinsurance_reconciled_periods=int(gr_stats[1] or 0),
        dre_ladder_max_residual=round(float(gr_stats[2] or 0.0), 6),
    )
