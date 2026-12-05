"""Lightweight, GitHub-safe JSON and CSV export generator for dashboards and static sites.

Generates:
- exports/market_summary.json
- exports/rankings_latest.json
- exports/accounting_audit_summary.json
- exports/lob_analytics_yearly.json
- exports/ranking_premio_lob_anual.csv
"""

from __future__ import annotations

import csv
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXPORTS_DIR = PROJECT_ROOT / "exports"

LOB_CSV_COLUMNS = [
    "ref_year",
    "coenti",
    "entity_name",
    "as_reported_group_id",
    "as_reported_group_name",
    "curated_group_id",
    "curated_group_name",
    "lob_group_code",
    "lob_group_name",
    "coramo",
    "line_of_business_name",
    "issued_premium",
    "retained_issued_premium",
    "ceded_reinsurance_premium",
    "retention_ratio_pct",
    "earned_premium",
    "net_earned_premium",
    "total_revenues",
    "incurred_claims",
    "net_incurred_claims",
    "commercial_expenses",
    "other_expenses",
    "total_expenses",
    "technical_result",
    "loss_ratio_pct",
    "net_loss_ratio_pct",
    "expense_ratio_pct",
    "combined_ratio_pct",
    "net_combined_ratio_pct",
    "market_share_total_pct",
    "market_share_lob_pct",
    "net_market_share_total_pct",
    "net_market_share_lob_pct",
    "rank_in_lob",
]


def _clean_number(value: Any, decimals: int = 2) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return round(num, decimals)


def _safe_pct(numerator: float | None, denominator: float | None, decimals: int = 2) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return _clean_number((numerator / denominator) * 100.0, decimals=decimals)


def _normalize_coenti(value: Any) -> str:
    if value is None:
        return ""
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return digits.zfill(5) if digits else str(value).strip()


def _find_table(conn: duckdb.DuckDBPyConnection, candidates: list[str]) -> str | None:
    rows = conn.execute(
        """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_schema NOT IN ('information_schema', 'pg_catalog')
        """
    ).fetchall()
    lower_candidates = [c.lower() for c in candidates]
    for cand in lower_candidates:
        for schema, name in rows:
            if name.lower() == cand:
                return f'"{schema}"."{name}"' if schema != "main" else f'"{name}"'
    for cand in lower_candidates:
        for schema, name in rows:
            if name.lower().endswith(cand):
                return f'"{schema}"."{name}"' if schema != "main" else f'"{name}"'
    return None


def _get_table_columns(conn: duckdb.DuckDBPyConnection, table_ref: str) -> dict[str, str]:
    desc = conn.execute(f"DESCRIBE {table_ref}").fetchall()
    return {row[0].lower(): row[0] for row in desc}


def _pick_column(col_map: dict[str, str], candidates: list[str]) -> str | None:
    for cand in candidates:
        if cand.lower() in col_map:
            return col_map[cand.lower()]
    return None


def _fetch_monthly_series(
    conn: duckdb.DuckDBPyConnection,
    table_ref: str | None,
    date_candidates: list[str],
    coenti_candidates: list[str],
    metric_specs: dict[str, list[str]],
) -> dict[str, dict[str, Any]]:
    if not table_ref:
        return {}
    cols = _get_table_columns(conn, table_ref)
    date_col = _pick_column(cols, date_candidates)
    coenti_col = _pick_column(cols, coenti_candidates)
    if not date_col:
        return {}

    select_exprs = [f'CAST("{date_col}" AS VARCHAR) AS ref_month']
    if coenti_col:
        select_exprs.append(f'COUNT(DISTINCT CAST("{coenti_col}" AS VARCHAR)) AS entity_count')
    else:
        select_exprs.append("NULL AS entity_count")

    active_metrics: list[str] = []
    for alias, candidates in metric_specs.items():
        col = _pick_column(cols, candidates)
        if col:
            select_exprs.append(f'SUM(TRY_CAST("{col}" AS DOUBLE)) AS "{alias}"')
            active_metrics.append(alias)

    if not active_metrics:
        return {}

    query = f"""
        SELECT {", ".join(select_exprs)}
        FROM {table_ref}
        WHERE "{date_col}" IS NOT NULL
        GROUP BY 1
        ORDER BY 1
    """
    result: dict[str, dict[str, Any]] = {}
    for row in conn.execute(query).fetchall():
        month = str(row[0]).strip()
        entry: dict[str, Any] = {}
        if row[1] is not None:
            entry["entity_count"] = int(row[1])
        for idx, alias in enumerate(active_metrics, start=2):
            entry[alias] = _clean_number(row[idx])
        result[month] = entry
    return result


def _fetch_latest_entity_metrics(
    conn: duckdb.DuckDBPyConnection,
    table_ref: str | None,
    date_candidates: list[str],
    coenti_candidates: list[str],
    metric_specs: dict[str, list[str]],
    target_month: str | None = None,
) -> tuple[str | None, dict[str, dict[str, float | None]]]:
    if not table_ref:
        return None, {}
    cols = _get_table_columns(conn, table_ref)
    date_col = _pick_column(cols, date_candidates)
    coenti_col = _pick_column(cols, coenti_candidates)
    if not (date_col and coenti_col):
        return None, {}

    active_metrics: list[tuple[str, str]] = []
    for alias, candidates in metric_specs.items():
        col = _pick_column(cols, candidates)
        if col:
            active_metrics.append((alias, col))
    if not active_metrics:
        return None, {}

    month = target_month
    if not month:
        row = conn.execute(
            f'SELECT MAX(CAST("{date_col}" AS VARCHAR)) FROM {table_ref} '
            f'WHERE "{date_col}" IS NOT NULL'
        ).fetchone()
        month = str(row[0]).strip() if row and row[0] is not None else None
    if not month:
        return None, {}

    agg_exprs = [f'SUM(TRY_CAST("{col}" AS DOUBLE)) AS "{alias}"' for alias, col in active_metrics]
    query = f"""
        SELECT CAST("{coenti_col}" AS VARCHAR) AS coenti, {", ".join(agg_exprs)}
        FROM {table_ref}
        WHERE CAST("{date_col}" AS VARCHAR) = ?
        GROUP BY 1
    """
    data: dict[str, dict[str, float | None]] = {}
    for row in conn.execute(query, [month]).fetchall():
        coenti = _normalize_coenti(row[0])
        if not coenti:
            continue
        data[coenti] = {
            alias: _clean_number(row[idx])
            for idx, (alias, _) in enumerate(active_metrics, start=1)
        }
    return month, data


def _load_entity_groups(conn: duckdb.DuckDBPyConnection) -> dict[str, dict[str, str]]:
    table_ref = _find_table(conn, ["dim_economic_groups"])
    if not table_ref:
        return {}
    rows = conn.execute(
        f"""
        SELECT
            coenti,
            entity_name,
            cnpj,
            official_cogrupo,
            official_nogrupo,
            as_reported_group_id,
            as_reported_group_name,
            resolved_group_id,
            resolved_group_name,
            source_rule
        FROM {table_ref}
        """
    ).fetchall()
    mapping: dict[str, dict[str, str]] = {}
    for row in rows:
        coenti = _normalize_coenti(row[0])
        mapping[coenti] = {
            "coenti": coenti,
            "entity_name": str(row[1] or f"ENTIDADE {coenti}"),
            "cnpj": str(row[2] or ""),
            "official_cogrupo": str(row[3] or ""),
            "official_nogrupo": str(row[4] or ""),
            "as_reported_group_id": str(row[5] or ""),
            "as_reported_group_name": str(row[6] or ""),
            "resolved_group_id": str(row[7] or ""),
            "resolved_group_name": str(row[8] or ""),
            "source_rule": str(row[9] or ""),
        }
    return mapping


def _build_ranking_list(
    records: list[dict[str, Any]],
    metric_key: str,
    top_n: int,
    extra_keys: list[str] | None = None,
) -> list[dict[str, Any]]:
    valid = [r for r in records if r.get(metric_key) is not None]
    valid.sort(key=lambda r: float(r[metric_key]), reverse=True)
    ranked: list[dict[str, Any]] = []
    for idx, rec in enumerate(valid[:top_n], start=1):
        item: dict[str, Any] = {"rank": idx}
        for key in ("coenti", "entity_name", "group_id", "group_name", "entity_count"):
            if key in rec:
                item[key] = rec[key]
        item[metric_key] = rec[metric_key]
        if extra_keys:
            for key in extra_keys:
                if key in rec:
                    item[key] = rec[key]
        ranked.append(item)
    return ranked


def _aggregate_by_group(
    entity_records: list[dict[str, Any]],
    group_id_field: str,
    group_name_field: str,
) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    sum_metrics = (
        "premiums",
        "annual_issued_premium",
        "retained_issued_premium",
        "ceded_reinsurance_premium",
        "annual_earned_premium",
        "net_earned_premium",
        "annual_incurred_claims",
        "net_incurred_claims",
        "annual_commercial_expenses",
        "annual_cap_net_claims",
        "annual_total_revenues",
        "annual_total_expenses",
        "annual_technical_result",
        "assets",
        "equity",
        "net_income",
        "pla",
        "cmr",
    )
    for rec in entity_records:
        gid = rec.get(group_id_field) or f"IND_{rec['coenti']}"
        gname = rec.get(group_name_field) or rec["entity_name"]
        bucket = grouped.setdefault(
            gid,
            {
                "group_id": gid,
                "group_name": gname,
                "entity_count": 0,
                **{m: 0.0 for m in sum_metrics},
                **{f"_has_{m}": False for m in sum_metrics},
            },
        )
        bucket["entity_count"] += 1
        for metric in sum_metrics:
            val = rec.get(metric)
            if val is not None:
                bucket[metric] += float(val)
                bucket[f"_has_{metric}"] = True

    total_annual_issued = sum(
        bucket["annual_issued_premium"]
        for bucket in grouped.values()
        if bucket["_has_annual_issued_premium"]
    )
    total_annual_retained = sum(
        bucket["retained_issued_premium"]
        for bucket in grouped.values()
        if bucket["_has_retained_issued_premium"]
    )

    result: list[dict[str, Any]] = []
    for bucket in grouped.values():
        pla = _clean_number(bucket["pla"]) if bucket["_has_pla"] else None
        cmr = _clean_number(bucket["cmr"]) if bucket["_has_cmr"] else None
        solvency_ratio = (
            _clean_number(pla / cmr, decimals=4)
            if pla is not None and cmr is not None and cmr > 0
            else None
        )
        ann_issued = (
            _clean_number(bucket["annual_issued_premium"])
            if bucket["_has_annual_issued_premium"]
            else None
        )
        ann_retained = (
            _clean_number(bucket["retained_issued_premium"])
            if bucket["_has_retained_issued_premium"]
            else None
        )
        ann_ceded = (
            _clean_number(bucket["ceded_reinsurance_premium"])
            if bucket["_has_ceded_reinsurance_premium"]
            else None
        )
        ann_earned = (
            _clean_number(bucket["annual_earned_premium"])
            if bucket["_has_annual_earned_premium"]
            else None
        )
        ann_net_earned = (
            _clean_number(bucket["net_earned_premium"])
            if bucket["_has_net_earned_premium"]
            else None
        )
        ann_claims = (
            _clean_number(bucket["annual_incurred_claims"])
            if bucket["_has_annual_incurred_claims"]
            else None
        )
        ann_net_claims = (
            _clean_number(bucket["net_incurred_claims"])
            if bucket["_has_net_incurred_claims"]
            else None
        )
        ann_comm = (
            bucket["annual_commercial_expenses"]
            if bucket["_has_annual_commercial_expenses"]
            else 0.0
        )
        ann_cap_net = (
            bucket["annual_cap_net_claims"] if bucket["_has_annual_cap_net_claims"] else 0.0
        )
        net_combined = (
            _safe_pct(
                (ann_net_claims or 0.0) + ann_comm + ann_cap_net,
                ann_net_earned,
                decimals=2,
            )
            if ann_net_claims is not None and ann_net_earned is not None
            else None
        )
        result.append(
            {
                "group_id": bucket["group_id"],
                "group_name": bucket["group_name"],
                "entity_count": bucket["entity_count"],
                "premiums": _clean_number(bucket["premiums"]) if bucket["_has_premiums"] else None,
                "annual_issued_premium": ann_issued,
                "retained_issued_premium": ann_retained,
                "ceded_reinsurance_premium": ann_ceded,
                "retention_ratio_pct": _safe_pct(ann_retained, ann_issued, decimals=2),
                "net_earned_premium": ann_net_earned,
                "net_incurred_claims": ann_net_claims,
                "market_share_pct": _safe_pct(ann_issued, total_annual_issued, decimals=4),
                "net_market_share_pct": _safe_pct(
                    ann_retained, total_annual_retained, decimals=4
                ),
                "loss_ratio_pct": _safe_pct(ann_claims, ann_earned, decimals=2),
                "net_loss_ratio_pct": _safe_pct(ann_net_claims, ann_net_earned, decimals=2),
                "net_combined_ratio_pct": net_combined,
                "annual_total_revenues": (
                    _clean_number(bucket["annual_total_revenues"])
                    if bucket["_has_annual_total_revenues"]
                    else None
                ),
                "annual_total_expenses": (
                    _clean_number(bucket["annual_total_expenses"])
                    if bucket["_has_annual_total_expenses"]
                    else None
                ),
                "annual_technical_result": (
                    _clean_number(bucket["annual_technical_result"])
                    if bucket["_has_annual_technical_result"]
                    else None
                ),
                "assets": _clean_number(bucket["assets"]) if bucket["_has_assets"] else None,
                "equity": _clean_number(bucket["equity"]) if bucket["_has_equity"] else None,
                "net_income": (
                    _clean_number(bucket["net_income"]) if bucket["_has_net_income"] else None
                ),
                "pla": pla,
                "cmr": cmr,
                "solvency_ratio": solvency_ratio,
            }
        )
    return result


def _compute_lob_financials(row_sums: dict[str, float]) -> dict[str, float | None]:
    issued = _clean_number(row_sums["issued_premium"]) or 0.0
    retained_issued = _clean_number(row_sums.get("retained_issued_premium", issued)) or 0.0
    ceded_reins = _clean_number(row_sums.get("ceded_reinsurance_premium", 0.0)) or 0.0
    earned = _clean_number(row_sums["earned_premium"]) or 0.0
    net_earned = _clean_number(row_sums.get("net_earned_premium", earned)) or 0.0
    revenues = _clean_number(row_sums["total_revenues"]) or 0.0
    claims = _clean_number(row_sums["incurred_claims"]) or 0.0
    net_claims = _clean_number(row_sums.get("net_incurred_claims", claims)) or 0.0
    comm = _clean_number(row_sums["commercial_expenses"]) or 0.0
    net_comm = _clean_number(row_sums.get("net_commercial_expenses", comm)) or 0.0
    other_exp = _clean_number(row_sums["other_expenses"]) or 0.0
    cap_net = _clean_number(row_sums.get("cap_net_claims", 0.0)) or 0.0
    total_exp = _clean_number(row_sums["total_expenses"]) or 0.0
    tech_res = _clean_number(row_sums["technical_result"]) or 0.0

    retention_ratio = _safe_pct(retained_issued, issued, decimals=2)
    loss_ratio = _safe_pct(claims, earned, decimals=2)
    net_loss_ratio = _safe_pct(net_claims, net_earned, decimals=2)
    commercial_expense_ratio = _safe_pct(comm, earned, decimals=2)
    net_commercial_expense_ratio = _safe_pct(net_comm, net_earned, decimals=2)
    other_expense_ratio = _safe_pct(other_exp, earned, decimals=2)
    expense_ratio = commercial_expense_ratio
    combined_ratio = _safe_pct(claims + comm + other_exp, earned, decimals=2)
    net_combined_ratio = _safe_pct(net_claims + net_comm + cap_net, net_earned, decimals=2)
    technical_margin = _safe_pct(tech_res, earned, decimals=2)
    net_technical_margin = _safe_pct(tech_res, net_earned, decimals=2)
    return {
        "issued_premium": issued,
        "retained_issued_premium": retained_issued,
        "ceded_reinsurance_premium": ceded_reins,
        "retention_ratio_pct": retention_ratio,
        "earned_premium": earned,
        "net_earned_premium": net_earned,
        "total_revenues": revenues,
        "incurred_claims": claims,
        "net_incurred_claims": net_claims,
        "commercial_expenses": comm,
        "net_commercial_expenses": net_comm,
        "other_expenses": other_exp,
        "total_expenses": total_exp,
        "technical_result": tech_res,
        "loss_ratio_pct": loss_ratio,
        "net_loss_ratio_pct": net_loss_ratio,
        "commercial_expense_ratio_pct": commercial_expense_ratio,
        "net_commercial_expense_ratio_pct": net_commercial_expense_ratio,
        "other_expense_ratio_pct": other_expense_ratio,
        "expense_ratio_pct": expense_ratio,
        "combined_ratio_pct": combined_ratio,
        "net_combined_ratio_pct": net_combined_ratio,
        "technical_margin_pct": technical_margin,
        "net_technical_margin_pct": net_technical_margin,
    }


def _fetch_yearly_lob_rows(
    conn: duckdb.DuckDBPyConnection,
    max_years: int = 3,
) -> tuple[str | None, list[str], list[dict[str, Any]]]:
    """Fetch Entity x Year x LoB yearly aggregates from gold_lob_yearly or gold_insurance_operations."""
    lob_table = _find_table(
        conn,
        [
            "gold_lob_yearly",
            "vw_lob_yearly",
            "gold_insurance_operations",
            "ses_seguros",
            "raw_ses_seguros",
        ],
    )
    if not lob_table:
        return None, [], []

    cols = _get_table_columns(conn, lob_table)
    year_col = _pick_column(cols, ["ref_year", "reference_year", "year", "ano"])
    month_col = _pick_column(cols, ["reference_month", "damesano"])
    coenti_col = _pick_column(cols, ["coenti", "cod_enti"])
    coramo_col = _pick_column(cols, ["coramo", "ramo_code", "lob_code"])
    ramo_name_col = _pick_column(
        cols, ["line_of_business_name", "noramo", "ramo_name", "lob_name"]
    )
    lob_grp_code_col = _pick_column(cols, ["lob_group_code", "gracodigo", "group_code"])
    lob_grp_name_col = _pick_column(
        cols, ["lob_group_name", "granome", "macro_lob_name", "group_name"]
    )

    if not coenti_col or not (year_col or month_col):
        return None, [], []

    year_expr = (
        f'CAST("{year_col}" AS VARCHAR)'
        if year_col
        else f'LEFT(CAST("{month_col}" AS VARCHAR), 4)'
    )

    # Pick financial columns with exact official SUSEP fallbacks
    issued_col = _pick_column(
        cols,
        [
            "issued_premium",
            "issued_premiums",
            "premio_emitido",
            "premio_de_seguros",
            "direct_premiums",
            "premio_direto",
        ],
    )
    earned_col = _pick_column(cols, ["earned_premium", "earned_premiums", "premio_ganho"])
    revenues_col = _pick_column(
        cols, ["total_revenues", "operational_revenues", "receitas_totais"]
    )
    claims_col = _pick_column(
        cols, ["incurred_claims", "sinistro_ocorrido", "sinistros_ocorridos"]
    )
    comm_col = _pick_column(
        cols,
        [
            "commercial_expenses",
            "commission_expense",
            "acquisition_expenses",
            "desp_com",
            "despesas_comerciais",
        ],
    )
    other_exp_col = _pick_column(
        cols, ["other_expenses", "outras_despesas"]
    )
    total_exp_col = _pick_column(cols, ["total_expenses", "despesas_totais"])
    tech_res_col = _pick_column(
        cols,
        [
            "technical_result",
            "underwriting_result",
            "resultado_tecnico",
            "resultado_operacional",
        ],
    )
    retained_issued_col = _pick_column(cols, ["retained_issued_premium"])
    ceded_reins_col = _pick_column(cols, ["ceded_reinsurance_premium"])
    net_earned_col = _pick_column(cols, ["net_earned_premium"])
    net_claims_col = _pick_column(cols, ["net_incurred_claims"])
    cap_claims_col = _pick_column(cols, ["incurred_claims_cap"])
    cap_recov_col = _pick_column(cols, ["claims_recovery_cap"])
    reins_exp_col = _pick_column(cols, ["reinsurance_expense"])
    reins_rev_col = _pick_column(cols, ["reinsurance_revenue"])
    net_comm_col = _pick_column(cols, ["net_commission_expense"])

    if not issued_col:
        return None, [], []

    years_rows = conn.execute(
        f"""
        SELECT DISTINCT {year_expr} AS yr
        FROM {lob_table}
        WHERE {year_expr} IS NOT NULL AND LENGTH(TRIM({year_expr})) = 4
        ORDER BY yr DESC
        LIMIT {int(max_years)}
        """
    ).fetchall()
    selected_years = sorted(str(r[0]).strip() for r in years_rows if r[0])
    if not selected_years:
        return lob_table.replace('"', ""), [], []

    def _sum_expr(col_name: str | None) -> str:
        if not col_name:
            return "0.0"
        return f'COALESCE(SUM(TRY_CAST("{col_name}" AS DOUBLE)), 0.0)'

    coramo_expr = f'COALESCE(CAST("{coramo_col}" AS VARCHAR), \'0000\')' if coramo_col else "'0000'"
    ramo_name_expr = (
        f'COALESCE(MAX(CAST("{ramo_name_col}" AS VARCHAR)), \'NAO INFORMADO\')'
        if ramo_name_col
        else "'NAO INFORMADO'"
    )
    grp_code_expr = (
        f'COALESCE(MAX(CAST("{lob_grp_code_col}" AS VARCHAR)), \'00\')'
        if lob_grp_code_col
        else "'00'"
    )
    grp_name_expr = (
        f'COALESCE(MAX(CAST("{lob_grp_name_col}" AS VARCHAR)), \'OUTROS RAMOS\')'
        if lob_grp_name_col
        else "'OUTROS RAMOS'"
    )

    placeholders = ", ".join("?" for _ in selected_years)
    query = f"""
        SELECT
            {year_expr} AS ref_year,
            CAST("{coenti_col}" AS VARCHAR) AS coenti,
            {coramo_expr} AS coramo,
            {ramo_name_expr} AS line_of_business_name,
            {grp_code_expr} AS lob_group_code,
            {grp_name_expr} AS lob_group_name,
            {_sum_expr(issued_col)} AS issued_premium,
            {_sum_expr(earned_col)} AS earned_premium,
            {_sum_expr(revenues_col)} AS total_revenues,
            {_sum_expr(claims_col)} AS incurred_claims,
            {_sum_expr(comm_col)} AS commercial_expenses,
            {_sum_expr(other_exp_col)} AS other_expenses,
            {_sum_expr(total_exp_col)} AS total_expenses,
            {_sum_expr(tech_res_col)} AS technical_result,
            {_sum_expr(retained_issued_col)} AS retained_issued_premium,
            {_sum_expr(ceded_reins_col)} AS ceded_reinsurance_premium,
            {_sum_expr(net_earned_col)} AS net_earned_premium,
            {_sum_expr(net_claims_col)} AS net_incurred_claims,
            {_sum_expr(cap_claims_col)} AS incurred_claims_cap,
            {_sum_expr(cap_recov_col)} AS claims_recovery_cap,
            {_sum_expr(reins_exp_col)} AS reinsurance_expense,
            {_sum_expr(reins_rev_col)} AS reinsurance_revenue,
            {_sum_expr(net_comm_col)} AS net_commission_expense
        FROM {lob_table}
        WHERE {year_expr} IN ({placeholders})
        GROUP BY 1, 2, 3
    """
    rows: list[dict[str, Any]] = []
    for r in conn.execute(query, selected_years).fetchall():
        issued = float(r[6] or 0.0)
        earned = float(r[7] or 0.0)
        revenues = float(r[8] or 0.0) if revenues_col else (earned if earned_col else issued)
        claims = float(r[9] or 0.0)
        comm = float(r[10] or 0.0)
        if total_exp_col and not other_exp_col:
            total_exp = float(r[12] or 0.0)
            other_exp = total_exp - claims - comm
        else:
            other_exp = float(r[11] or 0.0)
            total_exp = float(r[12] or 0.0) if total_exp_col else (claims + comm + other_exp)
        tech_res = float(r[13] or 0.0) if tech_res_col else (revenues - total_exp)

        reins_exp = float(r[20] or 0.0)
        reins_rev = float(r[21] or 0.0)
        ceded_reins = (
            float(r[15] or 0.0) if ceded_reins_col else max(reins_exp, 0.0)
        )
        retained_issued = (
            float(r[14] or 0.0) if retained_issued_col else (issued - ceded_reins)
        )
        net_earned = (
            float(r[16] or 0.0) if net_earned_col else (earned - reins_exp)
        )
        net_claims = (
            float(r[17] or 0.0) if net_claims_col else (claims - reins_rev)
        )
        cap_net = float(r[18] or 0.0) - float(r[19] or 0.0)
        # Aquisição retida: bruta menos a comissão de resseguro rateada no modelo gold.
        net_comm = float(r[22] or 0.0) if net_comm_col else comm

        rows.append(
            {
                "ref_year": str(r[0]).strip(),
                "coenti": _normalize_coenti(r[1]),
                "coramo": str(r[2]).strip(),
                "line_of_business_name": str(r[3]).strip() or "NAO INFORMADO",
                "lob_group_code": str(r[4]).strip() or "00",
                "lob_group_name": str(r[5]).strip() or "OUTROS RAMOS",
                "issued_premium": issued,
                "retained_issued_premium": retained_issued,
                "ceded_reinsurance_premium": ceded_reins,
                "earned_premium": earned,
                "net_earned_premium": net_earned,
                "total_revenues": revenues,
                "incurred_claims": claims,
                "net_incurred_claims": net_claims,
                "commercial_expenses": comm,
                "net_commercial_expenses": net_comm,
                "other_expenses": other_exp,
                "cap_net_claims": cap_net,
                "total_expenses": total_exp,
                "technical_result": tech_res,
            }
        )

    return lob_table.replace('"', ""), selected_years, rows


def _empty_fin_bucket() -> dict[str, float]:
    return {
        "issued_premium": 0.0,
        "retained_issued_premium": 0.0,
        "ceded_reinsurance_premium": 0.0,
        "earned_premium": 0.0,
        "net_earned_premium": 0.0,
        "total_revenues": 0.0,
        "incurred_claims": 0.0,
        "net_incurred_claims": 0.0,
        "commercial_expenses": 0.0,
        "net_commercial_expenses": 0.0,
        "other_expenses": 0.0,
        "cap_net_claims": 0.0,
        "total_expenses": 0.0,
        "technical_result": 0.0,
    }


def _add_fin(bucket: dict[str, float], row: dict[str, Any]) -> None:
    for key in (
        "issued_premium",
        "retained_issued_premium",
        "ceded_reinsurance_premium",
        "earned_premium",
        "net_earned_premium",
        "total_revenues",
        "incurred_claims",
        "net_incurred_claims",
        "commercial_expenses",
        "net_commercial_expenses",
        "other_expenses",
        "cap_net_claims",
        "total_expenses",
        "technical_result",
    ):
        bucket[key] += float(row.get(key, 0.0))


def _build_lob_exports(
    conn: duckdb.DuckDBPyConnection,
    entity_groups: dict[str, dict[str, str]],
    out_dir: Path,
    generated_at: str,
    top_n: int,
) -> tuple[dict[str, Any], str | None, dict[str, dict[str, float]]]:
    """Build lob_analytics_yearly.json, ranking_premio_lob_anual.csv, and latest-year entity map."""
    source_table, selected_years, lob_rows = _fetch_yearly_lob_rows(conn, max_years=3)
    latest_year = selected_years[-1] if selected_years else None

    years_payload: dict[str, Any] = {}
    csv_records: list[dict[str, Any]] = []
    latest_year_entity_totals: dict[str, dict[str, float]] = {}

    for year in selected_years:
        y_rows = [r for r in lob_rows if r["ref_year"] == year]
        market_bucket = _empty_fin_bucket()
        macro_buckets: dict[str, dict[str, Any]] = {}
        ramo_buckets: dict[str, dict[str, Any]] = {}
        entity_buckets: dict[str, dict[str, float]] = {}
        as_rep_buckets: dict[str, dict[str, Any]] = {}
        curated_buckets: dict[str, dict[str, Any]] = {}
        macro_entity_buckets: dict[str, dict[str, dict[str, float]]] = {}
        macro_curated_buckets: dict[str, dict[str, dict[str, Any]]] = {}

        for row in y_rows:
            _add_fin(market_bucket, row)
            coenti = row["coenti"]
            grp = entity_groups.get(coenti, {})
            as_rep_id = grp.get("as_reported_group_id") or "SUSEP_99999"
            as_rep_name = grp.get("as_reported_group_name") or "NAO INFORMADO"
            cur_id = grp.get("resolved_group_id") or f"IND_{coenti}"
            cur_name = grp.get("resolved_group_name") or grp.get("entity_name") or f"ENTIDADE {coenti}"

            # Macro-LoB totals
            mg_code = row["lob_group_code"]
            if mg_code not in macro_buckets:
                macro_buckets[mg_code] = {
                    "lob_group_code": mg_code,
                    "lob_group_name": row["lob_group_name"],
                    "fin": _empty_fin_bucket(),
                }
            _add_fin(macro_buckets[mg_code]["fin"], row)

            # Ramo totals
            coramo = row["coramo"]
            if coramo not in ramo_buckets:
                ramo_buckets[coramo] = {
                    "coramo": coramo,
                    "line_of_business_name": row["line_of_business_name"],
                    "lob_group_code": mg_code,
                    "lob_group_name": row["lob_group_name"],
                    "fin": _empty_fin_bucket(),
                }
            _add_fin(ramo_buckets[coramo]["fin"], row)

            # Entity totals
            ent_b = entity_buckets.setdefault(coenti, _empty_fin_bucket())
            _add_fin(ent_b, row)

            # Economic group totals (as_reported & curated)
            ar_b = as_rep_buckets.setdefault(
                as_rep_id,
                {
                    "group_id": as_rep_id,
                    "group_name": as_rep_name,
                    "entities": set(),
                    "fin": _empty_fin_bucket(),
                },
            )
            ar_b["entities"].add(coenti)
            _add_fin(ar_b["fin"], row)

            cu_b = curated_buckets.setdefault(
                cur_id,
                {
                    "group_id": cur_id,
                    "group_name": cur_name,
                    "entities": set(),
                    "fin": _empty_fin_bucket(),
                },
            )
            cu_b["entities"].add(coenti)
            _add_fin(cu_b["fin"], row)

            # Macro-LoB x Entity and Macro-LoB x Curated Group
            me_map = macro_entity_buckets.setdefault(mg_code, {})
            me_b = me_map.setdefault(coenti, _empty_fin_bucket())
            _add_fin(me_b, row)

            mc_map = macro_curated_buckets.setdefault(mg_code, {})
            mc_b = mc_map.setdefault(
                cur_id,
                {
                    "group_id": cur_id,
                    "group_name": cur_name,
                    "entities": set(),
                    "fin": _empty_fin_bucket(),
                },
            )
            mc_b["entities"].add(coenti)
            _add_fin(mc_b["fin"], row)

        market_fin = _compute_lob_financials(market_bucket)
        total_issued = market_bucket["issued_premium"]
        total_retained = market_bucket["retained_issued_premium"]

        # Build by_macro_lob
        by_macro_lob: list[dict[str, Any]] = []
        for mg_code, item in macro_buckets.items():
            fin = _compute_lob_financials(item["fin"])
            lob_issued = item["fin"]["issued_premium"]
            lob_retained = item["fin"]["retained_issued_premium"]

            # Top 10 entities within this Macro-LoB
            top_ent_list: list[dict[str, Any]] = []
            for coenti, e_fin_raw in macro_entity_buckets.get(mg_code, {}).items():
                e_fin = _compute_lob_financials(e_fin_raw)
                grp = entity_groups.get(coenti, {})
                top_ent_list.append(
                    {
                        "coenti": coenti,
                        "entity_name": grp.get("entity_name") or f"ENTIDADE {coenti}",
                        "curated_group_name": (
                            grp.get("resolved_group_name")
                            or grp.get("entity_name")
                            or f"ENTIDADE {coenti}"
                        ),
                        "issued_premium": e_fin["issued_premium"],
                        "retained_issued_premium": e_fin["retained_issued_premium"],
                        "ceded_reinsurance_premium": e_fin["ceded_reinsurance_premium"],
                        "retention_ratio_pct": e_fin["retention_ratio_pct"],
                        "lob_market_share_pct": _safe_pct(
                            e_fin_raw["issued_premium"], lob_issued, decimals=4
                        ),
                        "lob_net_market_share_pct": _safe_pct(
                            e_fin_raw["retained_issued_premium"], lob_retained, decimals=4
                        ),
                        "loss_ratio_pct": e_fin["loss_ratio_pct"],
                        "net_loss_ratio_pct": e_fin["net_loss_ratio_pct"],
                        "net_combined_ratio_pct": e_fin["net_combined_ratio_pct"],
                        "technical_result": e_fin["technical_result"],
                    }
                )
            top_ent_list.sort(key=lambda x: float(x["issued_premium"] or 0.0), reverse=True)
            for idx, entry in enumerate(top_ent_list[:10], start=1):
                entry["rank"] = idx

            # Top 10 curated groups within this Macro-LoB
            top_grp_list: list[dict[str, Any]] = []
            for g_item in macro_curated_buckets.get(mg_code, {}).values():
                g_fin = _compute_lob_financials(g_item["fin"])
                top_grp_list.append(
                    {
                        "group_id": g_item["group_id"],
                        "group_name": g_item["group_name"],
                        "entity_count": len(g_item["entities"]),
                        "issued_premium": g_fin["issued_premium"],
                        "retained_issued_premium": g_fin["retained_issued_premium"],
                        "ceded_reinsurance_premium": g_fin["ceded_reinsurance_premium"],
                        "retention_ratio_pct": g_fin["retention_ratio_pct"],
                        "lob_market_share_pct": _safe_pct(
                            g_item["fin"]["issued_premium"], lob_issued, decimals=4
                        ),
                        "lob_net_market_share_pct": _safe_pct(
                            g_item["fin"]["retained_issued_premium"], lob_retained, decimals=4
                        ),
                        "loss_ratio_pct": g_fin["loss_ratio_pct"],
                        "net_loss_ratio_pct": g_fin["net_loss_ratio_pct"],
                        "net_combined_ratio_pct": g_fin["net_combined_ratio_pct"],
                        "technical_result": g_fin["technical_result"],
                    }
                )
            top_grp_list.sort(key=lambda x: float(x["issued_premium"] or 0.0), reverse=True)
            for idx, entry in enumerate(top_grp_list[:10], start=1):
                entry["rank"] = idx

            by_macro_lob.append(
                {
                    "lob_group_code": mg_code,
                    "lob_group_name": item["lob_group_name"],
                    **fin,
                    "market_share_pct": _safe_pct(lob_issued, total_issued, decimals=4),
                    "net_market_share_pct": _safe_pct(lob_retained, total_retained, decimals=4),
                    "top_entities": top_ent_list[:10],
                    "top_groups_curated": top_grp_list[:10],
                }
            )
        by_macro_lob.sort(key=lambda x: float(x["issued_premium"] or 0.0), reverse=True)

        # Build by_ramo
        by_ramo: list[dict[str, Any]] = []
        for coramo, item in ramo_buckets.items():
            fin = _compute_lob_financials(item["fin"])
            by_ramo.append(
                {
                    "coramo": coramo,
                    "line_of_business_name": item["line_of_business_name"],
                    "lob_group_code": item["lob_group_code"],
                    "lob_group_name": item["lob_group_name"],
                    **fin,
                    "market_share_pct": _safe_pct(
                        item["fin"]["issued_premium"], total_issued, decimals=4
                    ),
                    "net_market_share_pct": _safe_pct(
                        item["fin"]["retained_issued_premium"], total_retained, decimals=4
                    ),
                }
            )
        by_ramo.sort(key=lambda x: float(x["issued_premium"] or 0.0), reverse=True)

        # Build rankings by entity, as_reported group, curated group
        rank_entities: list[dict[str, Any]] = []
        for coenti, e_raw in entity_buckets.items():
            e_fin = _compute_lob_financials(e_raw)
            grp = entity_groups.get(coenti, {})
            rank_entities.append(
                {
                    "coenti": coenti,
                    "entity_name": grp.get("entity_name") or f"ENTIDADE {coenti}",
                    "as_reported_group_name": grp.get("as_reported_group_name") or "NAO INFORMADO",
                    "curated_group_name": (
                        grp.get("resolved_group_name")
                        or grp.get("entity_name")
                        or f"ENTIDADE {coenti}"
                    ),
                    **e_fin,
                    "market_share_pct": _safe_pct(
                        e_raw["issued_premium"], total_issued, decimals=4
                    ),
                    "net_market_share_pct": _safe_pct(
                        e_raw["retained_issued_premium"], total_retained, decimals=4
                    ),
                }
            )
        rank_entities.sort(key=lambda x: float(x["issued_premium"] or 0.0), reverse=True)
        for idx, entry in enumerate(rank_entities, start=1):
            entry["rank"] = idx

        def _format_group_ranks(
            buckets: dict[str, dict[str, Any]], denom: float, net_denom: float
        ) -> list[dict[str, Any]]:
            items: list[dict[str, Any]] = []
            for b in buckets.values():
                g_fin = _compute_lob_financials(b["fin"])
                items.append(
                    {
                        "group_id": b["group_id"],
                        "group_name": b["group_name"],
                        "entity_count": len(b["entities"]),
                        **g_fin,
                        "market_share_pct": _safe_pct(
                            b["fin"]["issued_premium"], denom, decimals=4
                        ),
                        "net_market_share_pct": _safe_pct(
                            b["fin"]["retained_issued_premium"], net_denom, decimals=4
                        ),
                    }
                )
            items.sort(key=lambda rec: float(rec["issued_premium"] or 0.0), reverse=True)
            for idx, entry in enumerate(items, start=1):
                entry["rank"] = idx
            return items[:top_n]

        macro_share_sum = _clean_number(
            sum(float(x["market_share_pct"] or 0.0) for x in by_macro_lob), decimals=2
        )
        macro_net_share_sum = _clean_number(
            sum(float(x["net_market_share_pct"] or 0.0) for x in by_macro_lob), decimals=2
        )
        years_payload[year] = {
            "market_totals": {
                **market_fin,
                "entity_count": len(entity_buckets),
                "market_share_sum_pct": macro_share_sum,
                "net_market_share_sum_pct": macro_net_share_sum,
            },
            "by_macro_lob": by_macro_lob,
            "by_ramo": by_ramo,
            "ranking_by_entity": rank_entities[:top_n],
            "ranking_by_group_as_reported": _format_group_ranks(
                as_rep_buckets, total_issued, total_retained
            ),
            "ranking_by_group_curated": _format_group_ranks(
                curated_buckets, total_issued, total_retained
            ),
        }

        if year == latest_year:
            latest_year_entity_totals = entity_buckets

        # Populate CSV rows for latest 2 years (e.g. latest full year + latest YTD year)
        if year in selected_years[-2:]:
            ramo_totals_map = {
                coramo: item["fin"]["issued_premium"] for coramo, item in ramo_buckets.items()
            }
            ramo_net_totals_map = {
                coramo: item["fin"]["retained_issued_premium"]
                for coramo, item in ramo_buckets.items()
            }
            # Group y_rows by coramo to compute rank_in_lob
            rows_by_ramo: dict[str, list[dict[str, Any]]] = {}
            for row in y_rows:
                rows_by_ramo.setdefault(row["coramo"], []).append(row)
            for coramo, r_list in rows_by_ramo.items():
                r_list.sort(key=lambda x: float(x["issued_premium"]), reverse=True)
                lob_total_issued = ramo_totals_map.get(coramo, 0.0)
                lob_total_retained = ramo_net_totals_map.get(coramo, 0.0)
                for rank_idx, row in enumerate(r_list, start=1):
                    coenti = row["coenti"]
                    grp = entity_groups.get(coenti, {})
                    fin = _compute_lob_financials(row)
                    ms_tot = _safe_pct(row["issued_premium"], total_issued, decimals=4)
                    ms_lob = _safe_pct(row["issued_premium"], lob_total_issued, decimals=4)
                    nms_tot = _safe_pct(
                        row["retained_issued_premium"], total_retained, decimals=4
                    )
                    nms_lob = _safe_pct(
                        row["retained_issued_premium"], lob_total_retained, decimals=4
                    )
                    csv_records.append(
                        {
                            "ref_year": year,
                            "coenti": coenti,
                            "entity_name": grp.get("entity_name") or f"ENTIDADE {coenti}",
                            "as_reported_group_id": (
                                grp.get("as_reported_group_id") or "SUSEP_99999"
                            ),
                            "as_reported_group_name": (
                                grp.get("as_reported_group_name") or "NAO INFORMADO"
                            ),
                            "curated_group_id": grp.get("resolved_group_id") or f"IND_{coenti}",
                            "curated_group_name": (
                                grp.get("resolved_group_name")
                                or grp.get("entity_name")
                                or f"ENTIDADE {coenti}"
                            ),
                            "lob_group_code": row["lob_group_code"],
                            "lob_group_name": row["lob_group_name"],
                            "coramo": coramo,
                            "line_of_business_name": row["line_of_business_name"],
                            "issued_premium": fin["issued_premium"],
                            "retained_issued_premium": fin["retained_issued_premium"],
                            "ceded_reinsurance_premium": fin["ceded_reinsurance_premium"],
                            "retention_ratio_pct": (
                                ""
                                if fin["retention_ratio_pct"] is None
                                else fin["retention_ratio_pct"]
                            ),
                            "earned_premium": fin["earned_premium"],
                            "net_earned_premium": fin["net_earned_premium"],
                            "total_revenues": fin["total_revenues"],
                            "incurred_claims": fin["incurred_claims"],
                            "net_incurred_claims": fin["net_incurred_claims"],
                            "commercial_expenses": fin["commercial_expenses"],
                            "other_expenses": fin["other_expenses"],
                            "total_expenses": fin["total_expenses"],
                            "technical_result": fin["technical_result"],
                            "loss_ratio_pct": (
                                "" if fin["loss_ratio_pct"] is None else fin["loss_ratio_pct"]
                            ),
                            "net_loss_ratio_pct": (
                                ""
                                if fin["net_loss_ratio_pct"] is None
                                else fin["net_loss_ratio_pct"]
                            ),
                            "expense_ratio_pct": (
                                "" if fin["expense_ratio_pct"] is None else fin["expense_ratio_pct"]
                            ),
                            "combined_ratio_pct": (
                                ""
                                if fin["combined_ratio_pct"] is None
                                else fin["combined_ratio_pct"]
                            ),
                            "net_combined_ratio_pct": (
                                ""
                                if fin["net_combined_ratio_pct"] is None
                                else fin["net_combined_ratio_pct"]
                            ),
                            "market_share_total_pct": "" if ms_tot is None else ms_tot,
                            "market_share_lob_pct": "" if ms_lob is None else ms_lob,
                            "net_market_share_total_pct": "" if nms_tot is None else nms_tot,
                            "net_market_share_lob_pct": "" if nms_lob is None else nms_lob,
                            "rank_in_lob": rank_idx,
                        }
                    )

    lob_json_payload = {
        "metadata": {
            "generated_at": generated_at,
            "country_code": "BR",
            "regulator": "SUSEP",
            "currency": "BRL",
            "source_table": source_table,
            "latest_year": latest_year,
            "years_included": selected_years,
            "top_n": top_n,
        },
        "years": years_payload,
    }

    lob_json_path = out_dir / "lob_analytics_yearly.json"
    lob_json_path.write_text(
        json.dumps(lob_json_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    csv_records.sort(
        key=lambda r: (
            str(r["ref_year"]),
            str(r["lob_group_code"]),
            str(r["coramo"]),
            int(r["rank_in_lob"]),
        )
    )
    lob_csv_path = out_dir / "ranking_premio_lob_anual.csv"
    with lob_csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=LOB_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(csv_records)

    return (
        {
            "lob_analytics_yearly": str(lob_json_path),
            "ranking_premio_lob_anual": str(lob_csv_path),
            "lob_csv_rows": len(csv_records),
            "lob_years_included": selected_years,
        },
        latest_year,
        latest_year_entity_totals,
    )


def _build_accounting_audit_summary(
    conn: duckdb.DuckDBPyConnection,
    bs_table: str | None,
    solv_table: str | None,
    generated_at: str,
) -> dict[str, Any]:
    flags: list[dict[str, Any]] = []
    balance_summary: dict[str, Any] = {
        "source_table": None,
        "total_entity_months_checked": 0,
        "balanced_count": 0,
        "mismatch_count": 0,
        "pass_rate_pct": None,
        "max_abs_diff": None,
        "tolerance": 1.0,
        "top_mismatches": [],
    }

    audit_table = _find_table(
        conn,
        [
            "audit_accounting_balance",
            "accounting_validation",
            "gold_accounting_audit",
            "audit_balance_sheet",
        ],
    )
    target_table = audit_table or bs_table
    if target_table:
        cols = _get_table_columns(conn, target_table)
        date_col = _pick_column(cols, ["reference_month", "damesano"])
        coenti_col = _pick_column(cols, ["coenti", "cod_enti"])
        assets_col = _pick_column(cols, ["total_assets", "ativo_total", "ativo", "assets"])
        liab_col = _pick_column(
            cols, ["total_liabilities", "passivo_total", "passivo", "liabilities"]
        )
        eq_col = _pick_column(
            cols, ["total_equity", "patrimonio_liquido", "pl", "equity"]
        )
        passivo_pl_col = _pick_column(
            cols, ["total_liabilities_and_equity", "passivo_mais_pl", "passivo_pl"]
        )
        diff_col = _pick_column(cols, ["balance_diff", "diff", "diferenca", "abs_diff"])

        if date_col and coenti_col and (
            diff_col or (assets_col and (passivo_pl_col or (liab_col and eq_col)))
        ):
            balance_summary["source_table"] = target_table.replace('"', "")
            if diff_col:
                diff_expr = f'TRY_CAST("{diff_col}" AS DOUBLE)'
            elif passivo_pl_col:
                diff_expr = (
                    f'TRY_CAST("{assets_col}" AS DOUBLE) - TRY_CAST("{passivo_pl_col}" AS DOUBLE)'
                )
            else:
                diff_expr = (
                    f'TRY_CAST("{assets_col}" AS DOUBLE) - '
                    f'(COALESCE(TRY_CAST("{liab_col}" AS DOUBLE), 0) + '
                    f'COALESCE(TRY_CAST("{eq_col}" AS DOUBLE), 0))'
                )

            stats_row = conn.execute(
                f"""
                WITH checks AS (
                    SELECT
                        CAST("{date_col}" AS VARCHAR) AS ref_month,
                        CAST("{coenti_col}" AS VARCHAR) AS coenti,
                        {diff_expr} AS diff_val
                    FROM {target_table}
                    WHERE "{date_col}" IS NOT NULL
                )
                SELECT
                    COUNT(*) AS total_checked,
                    SUM(CASE WHEN ABS(diff_val) <= 1.0 THEN 1 ELSE 0 END) AS balanced,
                    SUM(CASE WHEN ABS(diff_val) > 1.0 THEN 1 ELSE 0 END) AS mismatched,
                    MAX(ABS(diff_val)) AS max_abs_diff
                FROM checks
                WHERE diff_val IS NOT NULL
                """
            ).fetchone()

            if stats_row and stats_row[0]:
                total_checked = int(stats_row[0])
                balanced = int(stats_row[1] or 0)
                mismatched = int(stats_row[2] or 0)
                balance_summary["total_entity_months_checked"] = total_checked
                balance_summary["balanced_count"] = balanced
                balance_summary["mismatch_count"] = mismatched
                balance_summary["pass_rate_pct"] = _clean_number(
                    (balanced / total_checked) * 100.0, decimals=2
                )
                balance_summary["max_abs_diff"] = _clean_number(stats_row[3], decimals=2)

                if mismatched > 0:
                    flags.append(
                        {
                            "code": "BALANCE_SHEET_MISMATCH",
                            "severity": "warning",
                            "count": mismatched,
                            "message": (
                                f"{mismatched} registros apresentaram diferenca "
                                "superior a R$ 1,00 em Ativo = Passivo + PL."
                            ),
                        }
                    )
                    top_rows = conn.execute(
                        f"""
                        WITH checks AS (
                            SELECT
                                CAST("{date_col}" AS VARCHAR) AS ref_month,
                                CAST("{coenti_col}" AS VARCHAR) AS coenti,
                                {diff_expr} AS diff_val
                            FROM {target_table}
                            WHERE "{date_col}" IS NOT NULL
                        )
                        SELECT ref_month, coenti, diff_val
                        FROM checks
                        WHERE ABS(diff_val) > 1.0
                        ORDER BY ABS(diff_val) DESC
                        LIMIT 20
                        """
                    ).fetchall()
                    balance_summary["top_mismatches"] = [
                        {
                            "reference_month": str(r[0]),
                            "coenti": _normalize_coenti(r[1]),
                            "diff": _clean_number(r[2], decimals=2),
                        }
                        for r in top_rows
                    ]

    solvency_summary: dict[str, Any] = {
        "source_table": None,
        "total_records": 0,
        "missing_pla_count": 0,
        "missing_cmr_count": 0,
        "below_100pct_solvency_count": 0,
    }
    if solv_table:
        cols = _get_table_columns(conn, solv_table)
        pla_col = _pick_column(cols, ["pla", "plajustado", "pl_ajustado"])
        cmr_col = _pick_column(cols, ["cmr", "capital_minimo_requerido", "margem_solvencia"])
        if pla_col and cmr_col:
            solvency_summary["source_table"] = solv_table.replace('"', "")
            s_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_rows,
                    SUM(CASE WHEN TRY_CAST("{pla_col}" AS DOUBLE) IS NULL THEN 1 ELSE 0 END),
                    SUM(CASE WHEN TRY_CAST("{cmr_col}" AS DOUBLE) IS NULL THEN 1 ELSE 0 END),
                    SUM(
                        CASE
                            WHEN TRY_CAST("{cmr_col}" AS DOUBLE) > 0
                             AND TRY_CAST("{pla_col}" AS DOUBLE) < TRY_CAST("{cmr_col}" AS DOUBLE)
                            THEN 1 ELSE 0
                        END
                    )
                FROM {solv_table}
                """
            ).fetchone()
            if s_row:
                solvency_summary["total_records"] = int(s_row[0] or 0)
                solvency_summary["missing_pla_count"] = int(s_row[1] or 0)
                solvency_summary["missing_cmr_count"] = int(s_row[2] or 0)
                solvency_summary["below_100pct_solvency_count"] = int(s_row[3] or 0)
                if solvency_summary["below_100pct_solvency_count"] > 0:
                    flags.append(
                        {
                            "code": "SOLVENCY_BELOW_100_PCT",
                            "severity": "info",
                            "count": solvency_summary["below_100pct_solvency_count"],
                            "message": (
                                "Registros historicos com PLA inferior ao CMR (indice < 100%)."
                            ),
                        }
                    )

    groups_summary: dict[str, Any] = {
        "total_entities": 0,
        "missing_cnpj_count": 0,
        "counts_by_source_rule": {},
    }
    groups_table = _find_table(conn, ["dim_economic_groups"])
    if groups_table:
        g_rows = conn.execute(
            f"SELECT source_rule, COUNT(*) FROM {groups_table} GROUP BY 1 ORDER BY 1"
        ).fetchall()
        groups_summary["counts_by_source_rule"] = {str(r[0]): int(r[1]) for r in g_rows}
        totals = conn.execute(
            f"""
            SELECT
                COUNT(*),
                SUM(CASE WHEN cnpj IS NULL OR TRIM(cnpj) = '' THEN 1 ELSE 0 END)
            FROM {groups_table}
            """
        ).fetchone()
        if totals:
            groups_summary["total_entities"] = int(totals[0] or 0)
            groups_summary["missing_cnpj_count"] = int(totals[1] or 0)

    return {
        "generated_at": generated_at,
        "country_code": "BR",
        "regulator": "SUSEP",
        "currency": "BRL",
        "balance_sheet_equation_check": balance_summary,
        "solvency_completeness": solvency_summary,
        "economic_groups_resolution": groups_summary,
        "data_quality_flags": flags,
    }


def run_exports_pipeline(
    db_path: str | Path,
    exports_dir: str | Path | None = None,
    top_n: int = 50,
    max_months_history: int = 120,
) -> dict[str, Any]:
    """Generate lightweight JSON and CSV exports from the DuckDB warehouse."""
    db_file = Path(db_path)
    out_dir = Path(exports_dir) if exports_dir else DEFAULT_EXPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(UTC).isoformat()

    conn = duckdb.connect(str(db_file), read_only=True)
    try:
        bs_table = _find_table(
            conn,
            ["gold_balance_sheet", "vw_balance_sheet", "balance_sheet"],
        )
        dre_table = _find_table(
            conn,
            ["gold_income_statement", "gold_dre", "vw_income_statement", "income_statement"],
        )
        solv_table = _find_table(
            conn,
            ["gold_solvency", "vw_solvency", "ses_pl_margem", "raw_ses_pl_margem"],
        )
        ops_table = _find_table(
            conn,
            [
                "gold_lob_monthly",
                "gold_insurance_operations",
                "gold_seguros",
                "vw_insurance_operations",
                "ses_seguros",
                "raw_ses_seguros",
            ],
        )

        date_cols = ["reference_month", "damesano", "data_ref"]
        coenti_cols = ["coenti", "cod_enti"]

        # 1. Monthly market totals
        bs_monthly = _fetch_monthly_series(
            conn,
            bs_table,
            date_cols,
            coenti_cols,
            {
                "total_assets": ["total_assets", "ativo_total", "ativo", "assets"],
                "total_liabilities": [
                    "total_liabilities",
                    "passivo_total",
                    "passivo",
                    "liabilities",
                ],
                "total_equity": ["total_equity", "patrimonio_liquido", "pl", "equity"],
            },
        )
        dre_monthly = _fetch_monthly_series(
            conn,
            dre_table,
            date_cols,
            coenti_cols,
            {
                "net_income": [
                    "net_income_monthly",
                    "net_income",
                    "lucro_liquido",
                    "resultado_liquido",
                    "net_income_ytd",
                ],
            },
        )
        solv_monthly = _fetch_monthly_series(
            conn,
            solv_table,
            date_cols,
            coenti_cols,
            {
                "pla": ["pla", "plajustado", "pl_ajustado"],
                "cmr": ["cmr", "capital_minimo_requerido", "margem_solvencia"],
            },
        )
        ops_monthly = _fetch_monthly_series(
            conn,
            ops_table,
            date_cols,
            coenti_cols,
            {
                "direct_premiums": [
                    "issued_premium",
                    "issued_premiums",
                    "direct_premiums",
                    "premio_emitido",
                    "premio_direto",
                ],
            },
        )

        all_months = sorted(
            set(bs_monthly) | set(dre_monthly) | set(solv_monthly) | set(ops_monthly)
        )
        if max_months_history and len(all_months) > max_months_history:
            all_months = all_months[-max_months_history:]

        monthly_totals: list[dict[str, Any]] = []
        for month in all_months:
            bs_m = bs_monthly.get(month, {})
            dre_m = dre_monthly.get(month, {})
            solv_m = solv_monthly.get(month, {})
            ops_m = ops_monthly.get(month, {})
            entity_counts = [
                m["entity_count"]
                for m in (bs_m, dre_m, solv_m, ops_m)
                if m.get("entity_count") is not None
            ]
            monthly_totals.append(
                {
                    "reference_month": month,
                    "entity_count": max(entity_counts) if entity_counts else 0,
                    "total_assets": bs_m.get("total_assets"),
                    "total_liabilities": bs_m.get("total_liabilities"),
                    "total_equity": bs_m.get("total_equity"),
                    "net_income": dre_m.get("net_income"),
                    "direct_premiums": ops_m.get("direct_premiums"),
                    "pla": solv_m.get("pla"),
                    "cmr": solv_m.get("cmr"),
                }
            )

        latest_month = all_months[-1] if all_months else None
        entity_groups = _load_entity_groups(conn)
        distinct_as_reported = len(
            {g["as_reported_group_id"] for g in entity_groups.values() if g["as_reported_group_id"]}
        )
        distinct_curated = len(
            {g["resolved_group_id"] for g in entity_groups.values() if g["resolved_group_id"]}
        )

        market_summary = {
            "metadata": {
                "generated_at": generated_at,
                "country_code": "BR",
                "regulator": "SUSEP",
                "currency": "BRL",
                "reporting_standard": "BR_SUSEP",
                "latest_reference_month": latest_month,
                "months_included": len(monthly_totals),
                "total_registered_entities": len(entity_groups),
                "economic_groups_as_reported": distinct_as_reported,
                "economic_groups_curated": distinct_curated,
            },
            "latest_month_snapshot": monthly_totals[-1] if monthly_totals else None,
            "monthly_totals": monthly_totals,
        }

        # 2. Yearly LoB analytics (JSON + CSV) & latest-year entity totals
        lob_export_meta, latest_lob_year, latest_year_entity_totals = _build_lob_exports(
            conn=conn,
            entity_groups=entity_groups,
            out_dir=out_dir,
            generated_at=generated_at,
            top_n=top_n,
        )

        # 3. Rankings latest (by entity, by group as_reported, by group curated)
        bs_month, bs_latest = _fetch_latest_entity_metrics(
            conn,
            bs_table,
            date_cols,
            coenti_cols,
            {
                "assets": ["total_assets", "ativo_total", "ativo", "assets"],
                "equity": ["total_equity", "patrimonio_liquido", "pl", "equity"],
            },
        )
        dre_month, dre_latest = _fetch_latest_entity_metrics(
            conn,
            dre_table,
            date_cols,
            coenti_cols,
            {
                "net_income": [
                    "net_income_ytd",
                    "net_income",
                    "lucro_liquido",
                    "resultado_liquido",
                    "net_income_monthly",
                ],
            },
        )
        solv_month, solv_latest = _fetch_latest_entity_metrics(
            conn,
            solv_table,
            date_cols,
            coenti_cols,
            {
                "pla": ["pla", "plajustado", "pl_ajustado"],
                "cmr": ["cmr", "capital_minimo_requerido", "margem_solvencia"],
            },
        )
        ops_month, ops_latest = _fetch_latest_entity_metrics(
            conn,
            ops_table,
            date_cols,
            coenti_cols,
            {
                "premiums": [
                    "issued_premium",
                    "issued_premiums",
                    "direct_premiums",
                    "premio_emitido",
                    "premio_direto",
                ],
            },
        )

        total_ann_issued_all = sum(
            v["issued_premium"] for v in latest_year_entity_totals.values()
        )
        total_ann_retained_all = sum(
            v["retained_issued_premium"] for v in latest_year_entity_totals.values()
        )

        active_coentis = sorted(
            set(bs_latest)
            | set(dre_latest)
            | set(solv_latest)
            | set(ops_latest)
            | set(latest_year_entity_totals)
        )
        entity_records: list[dict[str, Any]] = []
        for coenti in active_coentis:
            grp = entity_groups.get(coenti, {})
            pla = solv_latest.get(coenti, {}).get("pla")
            cmr = solv_latest.get(coenti, {}).get("cmr")
            solvency_ratio = (
                _clean_number(pla / cmr, decimals=4)
                if pla is not None and cmr is not None and cmr > 0
                else None
            )
            yr_raw = latest_year_entity_totals.get(coenti)
            ann_issued = _clean_number(yr_raw["issued_premium"]) if yr_raw else None
            ann_retained = _clean_number(yr_raw["retained_issued_premium"]) if yr_raw else None
            ann_ceded = _clean_number(yr_raw["ceded_reinsurance_premium"]) if yr_raw else None
            ann_earned = _clean_number(yr_raw["earned_premium"]) if yr_raw else None
            ann_net_earned = _clean_number(yr_raw["net_earned_premium"]) if yr_raw else None
            ann_claims = _clean_number(yr_raw["incurred_claims"]) if yr_raw else None
            ann_net_claims = _clean_number(yr_raw["net_incurred_claims"]) if yr_raw else None
            ann_comm = _clean_number(yr_raw["commercial_expenses"]) if yr_raw else None
            ann_cap_net = _clean_number(yr_raw["cap_net_claims"]) if yr_raw else None
            net_combined = (
                _safe_pct(
                    (ann_net_claims or 0.0) + (ann_comm or 0.0) + (ann_cap_net or 0.0),
                    ann_net_earned,
                    decimals=2,
                )
                if yr_raw
                else None
            )
            entity_records.append(
                {
                    "coenti": coenti,
                    "entity_name": grp.get("entity_name") or f"ENTIDADE {coenti}",
                    "as_reported_group_id": grp.get("as_reported_group_id") or "SUSEP_99999",
                    "as_reported_group_name": grp.get("as_reported_group_name") or "NAO INFORMADO",
                    "resolved_group_id": grp.get("resolved_group_id") or f"IND_{coenti}",
                    "resolved_group_name": (
                        grp.get("resolved_group_name")
                        or grp.get("entity_name")
                        or f"ENTIDADE {coenti}"
                    ),
                    "premiums": ops_latest.get(coenti, {}).get("premiums"),
                    "annual_issued_premium": ann_issued,
                    "retained_issued_premium": ann_retained,
                    "ceded_reinsurance_premium": ann_ceded,
                    "retention_ratio_pct": _safe_pct(ann_retained, ann_issued, decimals=2),
                    "annual_earned_premium": ann_earned,
                    "net_earned_premium": ann_net_earned,
                    "annual_incurred_claims": ann_claims,
                    "net_incurred_claims": ann_net_claims,
                    "annual_commercial_expenses": ann_comm,
                    "annual_cap_net_claims": ann_cap_net,
                    "market_share_pct": _safe_pct(ann_issued, total_ann_issued_all, decimals=4),
                    "net_market_share_pct": _safe_pct(
                        ann_retained, total_ann_retained_all, decimals=4
                    ),
                    "loss_ratio_pct": _safe_pct(ann_claims, ann_earned, decimals=2),
                    "net_loss_ratio_pct": _safe_pct(ann_net_claims, ann_net_earned, decimals=2),
                    "net_combined_ratio_pct": net_combined,
                    "annual_total_revenues": (
                        _clean_number(yr_raw["total_revenues"]) if yr_raw else None
                    ),
                    "annual_total_expenses": (
                        _clean_number(yr_raw["total_expenses"]) if yr_raw else None
                    ),
                    "annual_technical_result": (
                        _clean_number(yr_raw["technical_result"]) if yr_raw else None
                    ),
                    "assets": bs_latest.get(coenti, {}).get("assets"),
                    "equity": bs_latest.get(coenti, {}).get("equity"),
                    "net_income": dre_latest.get(coenti, {}).get("net_income"),
                    "pla": pla,
                    "cmr": cmr,
                    "solvency_ratio": solvency_ratio,
                }
            )

        as_reported_groups = _aggregate_by_group(
            entity_records, "as_reported_group_id", "as_reported_group_name"
        )
        curated_groups = _aggregate_by_group(
            entity_records, "resolved_group_id", "resolved_group_name"
        )

        def _build_metric_rankings(records: list[dict[str, Any]]) -> dict[str, Any]:
            return {
                "annual_issued_premium": _build_ranking_list(
                    records,
                    "annual_issued_premium",
                    top_n,
                    extra_keys=[
                        "retained_issued_premium",
                        "ceded_reinsurance_premium",
                        "retention_ratio_pct",
                        "net_earned_premium",
                        "net_incurred_claims",
                        "market_share_pct",
                        "net_market_share_pct",
                        "loss_ratio_pct",
                        "net_loss_ratio_pct",
                        "net_combined_ratio_pct",
                        "annual_total_revenues",
                        "annual_total_expenses",
                        "annual_technical_result",
                    ],
                ),
                "retained_issued_premium": _build_ranking_list(
                    records,
                    "retained_issued_premium",
                    top_n,
                    extra_keys=[
                        "annual_issued_premium",
                        "ceded_reinsurance_premium",
                        "retention_ratio_pct",
                        "net_market_share_pct",
                        "net_loss_ratio_pct",
                        "net_combined_ratio_pct",
                        "annual_technical_result",
                    ],
                ),
                "premiums": _build_ranking_list(records, "premiums", top_n),
                "assets": _build_ranking_list(records, "assets", top_n),
                "equity": _build_ranking_list(records, "equity", top_n),
                "net_income": _build_ranking_list(records, "net_income", top_n),
                "solvency_pla": _build_ranking_list(
                    records, "pla", top_n, extra_keys=["cmr", "solvency_ratio"]
                ),
            }

        rankings_latest = {
            "metadata": {
                "generated_at": generated_at,
                "country_code": "BR",
                "regulator": "SUSEP",
                "currency": "BRL",
                "top_n": top_n,
                "latest_annual_lob_year": latest_lob_year,
                "reference_months": {
                    "balance_sheet": bs_month,
                    "income_statement": dre_month,
                    "solvency": solv_month,
                    "insurance_operations": ops_month,
                },
            },
            "by_entity": _build_metric_rankings(entity_records),
            "by_group_as_reported": _build_metric_rankings(as_reported_groups),
            "by_group_curated": _build_metric_rankings(curated_groups),
        }

        # 4. Accounting audit summary
        accounting_audit_summary = _build_accounting_audit_summary(
            conn, bs_table, solv_table, generated_at
        )

        # Write JSON files
        market_path = out_dir / "market_summary.json"
        rankings_path = out_dir / "rankings_latest.json"
        audit_path = out_dir / "accounting_audit_summary.json"

        market_path.write_text(
            json.dumps(market_summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        rankings_path.write_text(
            json.dumps(rankings_latest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        audit_path.write_text(
            json.dumps(accounting_audit_summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        return {
            "latest_reference_month": latest_month,
            "latest_annual_lob_year": latest_lob_year,
            "files": {
                "market_summary": str(market_path),
                "rankings_latest": str(rankings_path),
                "accounting_audit_summary": str(audit_path),
                "lob_analytics_yearly": lob_export_meta["lob_analytics_yearly"],
                "ranking_premio_lob_anual": lob_export_meta["ranking_premio_lob_anual"],
            },
            "active_entities_ranked": len(entity_records),
            "lob_csv_rows": lob_export_meta["lob_csv_rows"],
        }
    finally:
        conn.close()
