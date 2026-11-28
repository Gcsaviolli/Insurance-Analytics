"""Zero-lock read-only DuckDB analytical API and static server for Insurance Analytics."""

from __future__ import annotations

import argparse
import json
import math
import mimetypes
import sys
import threading
import traceback
from datetime import date, datetime
from decimal import Decimal
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import duckdb

_ROOT_DIR = str(Path(__file__).resolve().parents[1])
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from etl.config import DUCKDB_PATH, PROJECT_ROOT

STATIC_DIR = PROJECT_ROOT / "dashboard" / "static"

EXTRA_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}

RULE_PRIORITY: dict[str, int] = {
    "manual_override": 1,
    "cnpj_qsa": 2,
    "susep_official": 3,
    "independent_split": 4,
}


def sanitize_for_json(value: Any) -> Any:
    """Recursively convert Decimals, NaNs, Infinities, and dates into strict JSON types."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, Decimal):
        fval = float(value)
        if math.isnan(fval) or math.isinf(fval):
            return None
        return fval
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [sanitize_for_json(item) for item in value]
    return str(value)


def _num(value: Any, decimals: int = 2) -> float | None:
    """Convert numeric value safely, returning None on NULL/NaN/Inf."""
    if value is None:
        return None
    try:
        fval = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(fval) or math.isinf(fval):
        return None
    return round(fval, decimals)


def _pct(numerator: float | None, denominator: float | None, decimals: int = 2) -> float | None:
    """Safe percentage helper `(numerator / denominator) * 100` when denominator > 0."""
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return _num((numerator / denominator) * 100.0, decimals=decimals)


def _yoy_pct(current: float | None, prior: float | None, decimals: int = 2) -> float | None:
    """Safe YoY growth percentage `((current - prior) / prior) * 100` when prior > 0."""
    if current is None or prior is None or prior <= 0:
        return None
    return _num(((current - prior) / prior) * 100.0, decimals=decimals)


def _normalize_coenti(raw: str | None) -> str:
    if not raw:
        return ""
    digits = "".join(ch for ch in raw.strip() if ch.isdigit())
    return digits.zfill(5) if digits else raw.strip()


def _normalize_lob_group(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = raw.strip()
    if cleaned.isdigit():
        return cleaned.zfill(2)
    return cleaned


class ReadOnlyWarehouse:
    """Thread-safe read-only DuckDB query gateway (`read_only=True` exclusively)."""

    def __init__(self, db_path: Path = DUCKDB_PATH) -> None:
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"DuckDB warehouse not found: {self.db_path}")
        self._lock = threading.Lock()
        self._conn: duckdb.DuckDBPyConnection | None = duckdb.connect(
            str(self.db_path),
            read_only=True,
        )
        self._cache_lock = threading.Lock()
        self._cache_mtime_ns: int = self._current_mtime_ns()
        self._json_cache: dict[tuple[Any, ...], bytes] = {}
        self._entity_dim_cache: dict[str, dict[str, str]] | None = None
        self._year_acct_cache: dict[str, dict[str, tuple[float | None, ...]]] = {}

    def _current_mtime_ns(self) -> int:
        try:
            return self.db_path.stat().st_mtime_ns
        except OSError:
            return 0

    def _ensure_fresh_caches(self) -> None:
        mtime_ns = self._current_mtime_ns()
        with self._cache_lock:
            if mtime_ns != self._cache_mtime_ns:
                self._cache_mtime_ns = mtime_ns
                self._json_cache.clear()
                self._entity_dim_cache = None
                self._year_acct_cache.clear()

    def cached_json_bytes(self, key: tuple[Any, ...], builder: Any) -> bytes:
        """Return UTF-8 JSON bytes with automatic invalidation if DuckDB file mtime changes."""
        self._ensure_fresh_caches()
        with self._cache_lock:
            hit = self._json_cache.get(key)
            if hit is not None:
                return hit

        payload = builder()
        clean_payload = sanitize_for_json(payload)
        encoded = json.dumps(clean_payload, ensure_ascii=False, allow_nan=False).encode("utf-8")

        with self._cache_lock:
            if len(self._json_cache) >= 128:
                self._json_cache.clear()
            self._json_cache[key] = encoded
        return encoded

    def _get_entity_dim_map(self, cur: duckdb.DuckDBPyConnection) -> dict[str, dict[str, str]]:
        """Fast lookup of entity names and group mappings for all entities."""
        self._ensure_fresh_caches()
        with self._cache_lock:
            if self._entity_dim_cache is not None:
                return self._entity_dim_cache

        rows = cur.execute(
            """
            SELECT
                COALESCE(g.coenti, e.coenti) AS coenti,
                COALESCE(g.entity_name, e.entity_name, 'ENTIDADE ' || COALESCE(g.coenti, e.coenti)) AS entity_name,
                COALESCE(NULLIF(g.official_cogrupo, ''), NULLIF(e.official_cogrupo, ''), '99999') AS official_cogrupo,
                COALESCE(NULLIF(g.official_nogrupo, ''), NULLIF(e.official_nogrupo, ''), 'NAO INFORMADO') AS official_nogrupo,
                COALESCE(NULLIF(g.resolved_group_id, ''), 'IND_' || COALESCE(g.coenti, e.coenti)) AS resolved_group_id,
                COALESCE(
                    NULLIF(g.resolved_group_name, ''),
                    g.entity_name,
                    e.entity_name,
                    'ENTIDADE ' || COALESCE(g.coenti, e.coenti)
                ) AS resolved_group_name,
                COALESCE(g.source_rule, 'independent_split') AS source_rule,
                COALESCE(g.reason, '') AS audit_reason
            FROM main.dim_economic_groups g
            FULL OUTER JOIN gold.dim_entities e ON g.coenti = e.coenti
            """
        ).fetchall()

        mapping: dict[str, dict[str, str]] = {}
        for r in rows:
            c = str(r[0])
            mapping[c] = {
                "entity_name": str(r[1]),
                "official_cogrupo": str(r[2]),
                "official_nogrupo": str(r[3]),
                "resolved_group_id": str(r[4]),
                "resolved_group_name": str(r[5]),
                "source_rule": str(r[6]),
                "audit_reason": str(r[7]),
            }
        with self._cache_lock:
            self._entity_dim_cache = mapping
        return mapping

    def _get_year_acct_map(
        self,
        cur: duckdb.DuckDBPyConnection,
        year_str: str,
    ) -> dict[str, tuple[float | None, float | None, float | None, float | None, float | None]]:
        """Per-year latest Balance Sheet, YTD Net Income, and Solvency snapshot by `coenti`."""
        self._ensure_fresh_caches()
        with self._cache_lock:
            cached = self._year_acct_cache.get(year_str)
            if cached is not None:
                return cached

        yr_start = f"{year_str}01"
        yr_end = f"{year_str}12"
        bs_rows = cur.execute(
            """
            SELECT
                coenti,
                arg_max(total_assets, reference_month),
                arg_max(total_equity, reference_month)
            FROM gold.gold_balance_sheet
            WHERE reference_month >= ? AND reference_month <= ?
            GROUP BY coenti
            """,
            [yr_start, yr_end],
        ).fetchall()
        dre_rows = cur.execute(
            """
            SELECT
                coenti,
                arg_max(net_income_ytd, reference_month)
            FROM gold.gold_income_statement
            WHERE reference_month >= ? AND reference_month <= ?
            GROUP BY coenti
            """,
            [yr_start, yr_end],
        ).fetchall()
        solv_rows = cur.execute(
            """
            SELECT
                coenti,
                arg_max(pla, reference_month),
                arg_max(cmr, reference_month)
            FROM gold.gold_solvency
            WHERE reference_month >= ? AND reference_month <= ?
            GROUP BY coenti
            """,
            [yr_start, yr_end],
        ).fetchall()

        bs_map = {str(r[0]): (_num(r[1]), _num(r[2])) for r in bs_rows}
        dre_map = {str(r[0]): _num(r[1]) for r in dre_rows}
        solv_map = {str(r[0]): (_num(r[1]), _num(r[2])) for r in solv_rows}

        all_coentis = set(bs_map) | set(dre_map) | set(solv_map)
        combined: dict[
            str,
            tuple[float | None, float | None, float | None, float | None, float | None],
        ] = {}
        for c in all_coentis:
            assets, equity = bs_map.get(c, (None, None))
            net_inc = dre_map.get(c)
            pla, cmr = solv_map.get(c, (None, None))
            combined[c] = (assets, equity, net_inc, pla, cmr)

        with self._cache_lock:
            self._year_acct_cache[year_str] = combined
        return combined

    def cursor(self) -> duckdb.DuckDBPyConnection:
        """Return an isolated thread-safe cursor backed by the read-only DuckDB connection."""
        with self._lock:
            if self._conn is None:
                self._conn = duckdb.connect(str(self.db_path), read_only=True)
            return self._conn.cursor()

    def close(self) -> None:
        """Release the underlying read-only DuckDB handle."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ------------------------------------------------------------------
    # 1. GET /api/meta
    # ------------------------------------------------------------------
    def get_meta(self) -> dict[str, Any]:
        cur = self.cursor()
        try:
            year_rows = cur.execute(
                """
                SELECT
                    CAST(reference_year AS INTEGER) AS yr,
                    BOOL_OR(is_ytd) AS is_ytd,
                    MAX(CAST(latest_month_in_year AS INTEGER)) AS max_anomes
                FROM gold.gold_lob_yearly
                WHERE reference_year IS NOT NULL
                GROUP BY 1
                ORDER BY 1 DESC
                """
            ).fetchall()

            years = [int(r[0]) for r in year_rows]
            latest_anomes = max((int(r[2]) for r in year_rows if r[2] is not None), default=0)
            full_years = [int(r[0]) for r in year_rows if not r[1]]
            latest_full_year = full_years[0] if full_years else (years[0] if years else 2025)

            macro_rows = cur.execute(
                """
                WITH catalog_macros AS (
                    SELECT DISTINCT
                        lob_group_code AS code,
                        lob_group_name AS name
                    FROM gold.dim_lines_of_business
                    WHERE lob_group_code IS NOT NULL
                ),
                prem_ref AS (
                    SELECT
                        lob_group_code AS code,
                        SUM(issued_premium) AS prem
                    FROM gold.gold_lob_yearly
                    WHERE reference_year = ?
                      AND lob_group_code IS NOT NULL
                    GROUP BY 1
                )
                SELECT
                    c.code,
                    c.name
                FROM catalog_macros c
                LEFT JOIN prem_ref p ON c.code = p.code
                ORDER BY COALESCE(p.prem, -1e18) DESC, c.code ASC
                """,
                [str(latest_full_year)],
            ).fetchall()
            macro_lobs = [{"code": str(r[0]), "name": str(r[1])} for r in macro_rows]

            ramo_rows = cur.execute(
                """
                SELECT
                    coramo,
                    line_of_business_name,
                    lob_group_code,
                    lob_group_name
                FROM gold.dim_lines_of_business
                ORDER BY coramo ASC
                """
            ).fetchall()
            ramos = [
                {
                    "coramo": str(r[0]),
                    "name": str(r[1]),
                    "lob_group_code": str(r[2] or "00"),
                    "lob_group_name": str(r[3] or "00 - Outros"),
                }
                for r in ramo_rows
            ]

            bronze_cnt_row = cur.execute(
                """
                SELECT COUNT(*)
                FROM information_schema.tables
                WHERE table_schema = 'bronze'
                  AND table_name != 'ingestion_metadata'
                """
            ).fetchone()
            total_bronze_tables = int(bronze_cnt_row[0]) if bronze_cnt_row else 0

            bal_max_row = cur.execute(
                "SELECT MAX(CAST(reference_month AS INTEGER)) FROM gold.gold_balance_sheet"
            ).fetchone()
            latest_balance_anomes = int(bal_max_row[0]) if bal_max_row and bal_max_row[0] else 0

            acct_row = cur.execute(
                """
                SELECT
                    ROUND(
                        100.0 * SUM(CASE WHEN is_balanced THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
                        4
                    ) AS balanced_pct,
                    COUNT(*) AS total_checks
                FROM gold.audit_accounting_balance
                """
            ).fetchone()
            accounting_balanced_pct = _num(acct_row[0], 4) if acct_row else None
            total_balance_checks = int(acct_row[1]) if acct_row else 0

            ent_cnt_row = cur.execute("SELECT COUNT(*) FROM main.dim_economic_groups").fetchone()
            entities_mapped = int(ent_cnt_row[0]) if ent_cnt_row else 0

            return {
                "years": years,
                "latest_anomes": latest_anomes,
                "latest_full_year": latest_full_year,
                "macro_lobs": macro_lobs,
                "ramos": ramos,
                "warehouse_stats": {
                    "total_bronze_tables": total_bronze_tables,
                    "latest_balance_anomes": latest_balance_anomes,
                    "accounting_balanced_pct": accounting_balanced_pct,
                    "total_balance_checks": total_balance_checks,
                    "entities_mapped": entities_mapped,
                },
            }
        finally:
            cur.close()

    # ------------------------------------------------------------------
    # 2. GET /api/overview
    # ------------------------------------------------------------------
    def get_overview(
        self,
        year: int = 2025,
        group_mode: str = "curated",
        lob_group: str = "",
        coramo: str = "",
    ) -> dict[str, Any]:
        mode = "as_reported" if group_mode == "as_reported" else "curated"
        year_str = str(year)
        prior_year_str = str(year - 1)
        lob_grp = _normalize_lob_group(lob_group)
        coramo_norm = coramo.strip()

        cur = self.cursor()
        try:
            # Determine YTD status and max_anomes from compact gold_lob_yearly (zone-mapped)
            yr_info = cur.execute(
                """
                SELECT
                    MAX(year_months_available) AS months_cnt,
                    MAX(latest_month_in_year) AS max_month,
                    BOOL_OR(is_ytd) AS is_ytd
                FROM gold.gold_lob_yearly
                WHERE reference_year = ?
                """,
                [year_str],
            ).fetchone()

            months_cnt = int(yr_info[0]) if yr_info and yr_info[0] else 0
            max_month_str = str(yr_info[1]) if yr_info and yr_info[1] else f"{year_str}12"
            max_anomes = int(max_month_str) if max_month_str.isdigit() else year * 100 + 12
            is_ytd = bool(yr_info[2]) if (yr_info and yr_info[2] is not None) else (0 < months_cnt < 12)
            max_month_num = max_month_str[-2:] if len(max_month_str) == 6 else "12"

            # Zone-map friendly month bounds
            trend_min_month = f"{year - 3:04d}{max_month_num}"

            # Build reusable LoB filter SQL fragments
            lob_clauses: list[str] = []
            lob_params: list[Any] = []
            if lob_grp:
                lob_clauses.append("COALESCE(lob_group_code, '00') = ?")
                lob_params.append(lob_grp)
            if coramo_norm:
                lob_clauses.append("TRIM(coramo) = ?")
                lob_params.append(coramo_norm)
            lob_where_sql = (" AND " + " AND ".join(lob_clauses)) if lob_clauses else ""

            # Single scan of prior-year data aggregated by (coenti, lob_group_code, coramo)
            if is_ytd:
                prior_end_month = f"{prior_year_str}{max_month_num}"
                prior_rows = cur.execute(
                    """
                    SELECT
                        coenti,
                        COALESCE(lob_group_code, '00') AS lob_group_code,
                        TRIM(coramo) AS coramo,
                        SUM(issued_premium) AS issued_premium
                    FROM gold.gold_lob_monthly
                    WHERE reference_month >= ? AND reference_month <= ?
                    GROUP BY 1, 2, 3
                    """,
                    [f"{prior_year_str}01", prior_end_month],
                ).fetchall()
                yoy_label = (
                    f"{year_str}01-{max_month_str} vs {prior_year_str}01-{prior_end_month}"
                )
            else:
                prior_rows = cur.execute(
                    """
                    SELECT
                        coenti,
                        COALESCE(lob_group_code, '00') AS lob_group_code,
                        TRIM(coramo) AS coramo,
                        issued_premium
                    FROM gold.gold_lob_yearly
                    WHERE reference_year = ?
                    """,
                    [prior_year_str],
                ).fetchall()
                yoy_label = f"{year_str} vs {prior_year_str}"

            prior_macro_map: dict[str, float] = {}
            prior_ramo_map: dict[str, float] = {}
            prior_entity_map: dict[str, float] = {}
            for pr in prior_rows:
                p_coenti = str(pr[0])
                p_mcode = str(pr[1])
                p_coramo = str(pr[2])
                p_val = float(pr[3] or 0.0)
                prior_macro_map[p_mcode] = prior_macro_map.get(p_mcode, 0.0) + p_val
                prior_ramo_map[p_coramo] = prior_ramo_map.get(p_coramo, 0.0) + p_val
                if (not lob_grp or p_mcode == lob_grp) and (
                    not coramo_norm or p_coramo == coramo_norm
                ):
                    prior_entity_map[p_coenti] = prior_entity_map.get(p_coenti, 0.0) + p_val

            prior_market_issued = sum(prior_entity_map.values()) if prior_entity_map else None

            # Monthly trend: last 36 months using zone-map pushdown `reference_month BETWEEN ...`
            trend_rows = cur.execute(
                f"""
                WITH recent AS (
                    SELECT
                        CAST(reference_month AS INTEGER) AS anomes,
                        SUM(issued_premium) AS issued_premium,
                        SUM(earned_premiums) AS earned_premium,
                        SUM(incurred_claims) AS incurred_claims,
                        SUM(commission_expense) AS commission_expense,
                        SUM(underwriting_result) AS underwriting_result
                    FROM gold.gold_lob_monthly
                    WHERE reference_month >= ? AND reference_month <= ? {lob_where_sql}
                    GROUP BY 1
                    ORDER BY 1 DESC
                    LIMIT 36
                )
                SELECT * FROM recent ORDER BY anomes ASC
                """,
                [trend_min_month, max_month_str, *lob_params],
            ).fetchall()

            monthly_trend: list[dict[str, Any]] = []
            for r in trend_rows:
                m_issued = _num(r[1])
                m_earned = _num(r[2])
                m_claims = _num(r[3])
                m_comm = _num(r[4])
                m_uw = _num(r[5])
                monthly_trend.append(
                    {
                        "anomes": int(r[0]),
                        "issued_premium": m_issued,
                        "earned_premium": m_earned,
                        "incurred_claims": m_claims,
                        "commission_expense": m_comm,
                        "underwriting_result": m_uw,
                        "loss_ratio_pct": _pct(m_claims, m_earned),
                        "expense_ratio_pct": _pct(m_comm, m_earned),
                        "combined_ratio_pct": _pct(
                            (m_claims or 0.0) + (m_comm or 0.0)
                            if (m_claims is not None or m_comm is not None)
                            else None,
                            m_earned,
                        ),
                    }
                )

            # Macro-LoB breakdown across all Macro-LoBs in `year`
            macro_rows = cur.execute(
                """
                SELECT
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    COUNT(DISTINCT coenti) AS entity_count,
                    SUM(issued_premium) AS issued_premium,
                    SUM(earned_premiums) AS earned_premium,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(incurred_claims) AS incurred_claims,
                    SUM(commission_expense) AS commission_expense,
                    SUM(reinsurance_expense) AS reinsurance_expense,
                    SUM(reinsurance_revenue) AS reinsurance_revenue,
                    SUM(reinsurance_net_result) AS reinsurance_net_result,
                    SUM(incurred_claims_cap) AS other_expenses,
                    SUM(total_expenses) AS total_expenses,
                    SUM(underwriting_result) AS underwriting_result
                FROM gold.gold_lob_yearly
                WHERE reference_year = ?
                GROUP BY 1, 2
                ORDER BY issued_premium DESC
                """,
                [year_str],
            ).fetchall()

            unfiltered_year_issued = sum(float(r[3] or 0.0) for r in macro_rows)
            by_macro_lob: list[dict[str, Any]] = []
            for r in macro_rows:
                m_code = str(r[0])
                issued = _num(r[3]) or 0.0
                earned = _num(r[4]) or 0.0
                claims = _num(r[7]) or 0.0
                comm = _num(r[8]) or 0.0
                by_macro_lob.append(
                    {
                        "lob_group_code": m_code,
                        "lob_group_name": str(r[1]),
                        "entity_count": int(r[2]),
                        "issued_premium": issued,
                        "yoy_growth_pct": _yoy_pct(issued, prior_macro_map.get(m_code)),
                        "market_share_pct": _pct(issued, unfiltered_year_issued, decimals=2),
                        "earned_premium": earned,
                        "retained_premiums": _num(r[5]) or 0.0,
                        "total_revenues": _num(r[6]) or 0.0,
                        "incurred_claims": claims,
                        "commission_expense": comm,
                        "reinsurance_expense": _num(r[9]) or 0.0,
                        "reinsurance_revenue": _num(r[10]) or 0.0,
                        "reinsurance_net_result": _num(r[11]) or 0.0,
                        "other_expenses": _num(r[12]) or 0.0,
                        "total_expenses": _num(r[13]) or 0.0,
                        "underwriting_result": _num(r[14]) or 0.0,
                        "loss_ratio_pct": _pct(claims, earned),
                        "expense_ratio_pct": _pct(comm, earned),
                        "combined_ratio_pct": _pct(claims + comm, earned),
                    }
                )

            # Granular Ramo breakdown (filtered by lob_group / coramo when provided)
            ramo_rows = cur.execute(
                f"""
                SELECT
                    TRIM(coramo) AS coramo,
                    COALESCE(line_of_business_name, TRIM(coramo) || ' - Ramo') AS ramo_name,
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    COUNT(DISTINCT coenti) AS entity_count,
                    SUM(issued_premium) AS issued_premium,
                    SUM(earned_premiums) AS earned_premium,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(incurred_claims) AS incurred_claims,
                    SUM(commission_expense) AS commission_expense,
                    SUM(reinsurance_expense) AS reinsurance_expense,
                    SUM(reinsurance_revenue) AS reinsurance_revenue,
                    SUM(reinsurance_net_result) AS reinsurance_net_result,
                    SUM(incurred_claims_cap) AS other_expenses,
                    SUM(total_expenses) AS total_expenses,
                    SUM(underwriting_result) AS underwriting_result
                FROM gold.gold_lob_yearly
                WHERE reference_year = ? {lob_where_sql}
                GROUP BY 1, 2, 3, 4
                ORDER BY issued_premium DESC
                """,
                [year_str, *lob_params],
            ).fetchall()

            filtered_ramo_total_issued = sum(float(r[5] or 0.0) for r in ramo_rows)
            by_ramo: list[dict[str, Any]] = []
            for r in ramo_rows:
                c_code = str(r[0])
                issued = _num(r[5]) or 0.0
                earned = _num(r[6]) or 0.0
                claims = _num(r[9]) or 0.0
                comm = _num(r[10]) or 0.0
                by_ramo.append(
                    {
                        "coramo": c_code,
                        "ramo_name": str(r[1]),
                        "lob_group_code": str(r[2]),
                        "lob_group_name": str(r[3]),
                        "entity_count": int(r[4]),
                        "issued_premium": issued,
                        "yoy_growth_pct": _yoy_pct(issued, prior_ramo_map.get(c_code)),
                        "market_share_pct": _pct(issued, filtered_ramo_total_issued, decimals=2),
                        "earned_premium": earned,
                        "retained_premiums": _num(r[7]) or 0.0,
                        "total_revenues": _num(r[8]) or 0.0,
                        "incurred_claims": claims,
                        "commission_expense": comm,
                        "reinsurance_expense": _num(r[11]) or 0.0,
                        "reinsurance_revenue": _num(r[12]) or 0.0,
                        "reinsurance_net_result": _num(r[13]) or 0.0,
                        "other_expenses": _num(r[14]) or 0.0,
                        "total_expenses": _num(r[15]) or 0.0,
                        "underwriting_result": _num(r[16]) or 0.0,
                        "loss_ratio_pct": _pct(claims, earned),
                        "expense_ratio_pct": _pct(comm, earned),
                        "combined_ratio_pct": _pct(claims + comm, earned),
                    }
                )

            # Entity-level LoB operational totals enriched in memory with cached dimensions & accounting
            ent_lob_rows = cur.execute(
                f"""
                SELECT
                    coenti,
                    SUM(issued_premium) AS issued_premium,
                    SUM(earned_premiums) AS earned_premium,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(incurred_claims) AS incurred_claims,
                    SUM(commission_expense) AS commission_expense,
                    SUM(reinsurance_expense) AS reinsurance_expense,
                    SUM(reinsurance_revenue) AS reinsurance_revenue,
                    SUM(reinsurance_net_result) AS reinsurance_net_result,
                    SUM(incurred_claims_cap) AS other_expenses,
                    SUM(total_expenses) AS total_expenses,
                    SUM(underwriting_result) AS underwriting_result
                FROM gold.gold_lob_yearly
                WHERE reference_year = ? {lob_where_sql}
                GROUP BY 1
                ORDER BY issued_premium DESC, coenti ASC
                """,
                [year_str, *lob_params],
            ).fetchall()

            dim_map = self._get_entity_dim_map(cur)
            acct_map = self._get_year_acct_map(cur, year_str)

            entity_rows: list[tuple[Any, ...]] = []
            for lr in ent_lob_rows:
                c = str(lr[0])
                d_info = dim_map.get(c)
                if d_info is not None:
                    e_name = d_info["entity_name"]
                    off_gid = d_info["official_cogrupo"]
                    off_gname = d_info["official_nogrupo"]
                    res_gid = d_info["resolved_group_id"]
                    res_gname = d_info["resolved_group_name"]
                    s_rule = d_info["source_rule"]
                    a_reason = d_info["audit_reason"]
                else:
                    e_name = f"ENTIDADE {c}"
                    off_gid = "99999"
                    off_gname = "NAO INFORMADO"
                    res_gid = f"IND_{c}"
                    res_gname = e_name
                    s_rule = "independent_split"
                    a_reason = ""
                assets, equity, net_inc, pla, cmr = acct_map.get(
                    c,
                    (None, None, None, None, None),
                )
                entity_rows.append(
                    (
                        c,
                        e_name,
                        off_gid,
                        off_gname,
                        res_gid,
                        res_gname,
                        s_rule,
                        a_reason,
                        lr[1],
                        lr[2],
                        lr[3],
                        lr[4],
                        lr[5],
                        lr[6],
                        lr[7],
                        lr[8],
                        lr[9],
                        lr[10],
                        lr[11],
                        lr[12],
                        assets,
                        equity,
                        net_inc,
                        pla,
                        cmr,
                    )
                )

            total_issued = sum(float(r[8] or 0.0) for r in entity_rows)
            ranking_entities: list[dict[str, Any]] = []
            group_buckets: dict[str, dict[str, Any]] = {}

            cum_share = 0.0
            hhi_entities_sum = 0.0
            for idx, r in enumerate(entity_rows, start=1):
                coenti = str(r[0])
                ent_name = str(r[1])
                off_gid = str(r[2])
                off_gname = str(r[3])
                res_gid = str(r[4])
                res_gname = str(r[5])
                s_rule = str(r[6])
                a_reason = str(r[7])

                grp_id = res_gid if mode == "curated" else off_gid
                grp_name = res_gname if mode == "curated" else off_gname

                issued_raw = float(r[8] or 0.0)
                earned_raw = float(r[9] or 0.0)
                retained_raw = float(r[10] or 0.0)
                revenues_raw = float(r[11] or 0.0)
                claims_raw = float(r[12] or 0.0)
                comm_raw = float(r[13] or 0.0)
                reins_exp_raw = float(r[14] or 0.0)
                reins_rev_raw = float(r[15] or 0.0)
                reins_net_raw = float(r[16] or 0.0)
                other_exp_raw = float(r[17] or 0.0)
                total_exp_raw = float(r[18] or 0.0)
                uw_raw = float(r[19] or 0.0)

                assets = _num(r[20])
                equity = _num(r[21])
                net_inc = _num(r[22])
                pla = _num(r[23])
                cmr = _num(r[24])

                share_exact = (issued_raw / total_issued) * 100.0 if total_issued > 0 else 0.0
                if share_exact > 0:
                    hhi_entities_sum += share_exact * share_exact
                cum_share += share_exact

                prior_ent_issued = prior_entity_map.get(coenti)

                ranking_entities.append(
                    {
                        "rank": idx,
                        "coenti": coenti,
                        "entity_name": ent_name,
                        "group_id": grp_id,
                        "group_name": grp_name,
                        "source_rule": s_rule,
                        "audit_reason": a_reason,
                        "issued_premium": _num(issued_raw) or 0.0,
                        "yoy_growth_pct": _yoy_pct(issued_raw, prior_ent_issued),
                        "market_share_pct": _num(share_exact, 2) if total_issued > 0 else None,
                        "cumulative_share_pct": _num(min(cum_share, 100.0), 2)
                        if total_issued > 0
                        else None,
                        "earned_premium": _num(earned_raw) or 0.0,
                        "retained_premiums": _num(retained_raw) or 0.0,
                        "total_revenues": _num(revenues_raw) or 0.0,
                        "incurred_claims": _num(claims_raw) or 0.0,
                        "commission_expense": _num(comm_raw) or 0.0,
                        "reinsurance_expense": _num(reins_exp_raw) or 0.0,
                        "reinsurance_revenue": _num(reins_rev_raw) or 0.0,
                        "reinsurance_net_result": _num(reins_net_raw) or 0.0,
                        "other_expenses": _num(other_exp_raw) or 0.0,
                        "total_expenses": _num(total_exp_raw) or 0.0,
                        "underwriting_result": _num(uw_raw) or 0.0,
                        "loss_ratio_pct": _pct(claims_raw, earned_raw),
                        "expense_ratio_pct": _pct(comm_raw, earned_raw),
                        "combined_ratio_pct": _pct(claims_raw + comm_raw, earned_raw),
                        "total_assets": assets,
                        "equity": equity,
                        "net_income": net_inc,
                        "pla": pla,
                        "cmr": cmr,
                        "solvency_ratio_pct": _pct(pla, cmr),
                    }
                )

                # Accumulate economic group bucket
                gb = group_buckets.setdefault(
                    grp_id,
                    {
                        "group_id": grp_id,
                        "group_name": grp_name,
                        "entity_count": 0,
                        "rules": set(),
                        "issued_premium": 0.0,
                        "prior_issued": 0.0,
                        "has_prior": False,
                        "earned_premium": 0.0,
                        "retained_premiums": 0.0,
                        "total_revenues": 0.0,
                        "incurred_claims": 0.0,
                        "commission_expense": 0.0,
                        "reinsurance_expense": 0.0,
                        "reinsurance_revenue": 0.0,
                        "reinsurance_net_result": 0.0,
                        "other_expenses": 0.0,
                        "total_expenses": 0.0,
                        "underwriting_result": 0.0,
                        "total_assets": 0.0,
                        "has_assets": False,
                        "equity": 0.0,
                        "has_equity": False,
                        "net_income": 0.0,
                        "has_net_income": False,
                        "pla": 0.0,
                        "has_pla": False,
                        "cmr": 0.0,
                        "has_cmr": False,
                    },
                )
                gb["entity_count"] += 1
                gb["rules"].add(s_rule)
                gb["issued_premium"] += issued_raw
                if prior_ent_issued is not None:
                    gb["prior_issued"] += prior_ent_issued
                    gb["has_prior"] = True
                gb["earned_premium"] += earned_raw
                gb["retained_premiums"] += retained_raw
                gb["total_revenues"] += revenues_raw
                gb["incurred_claims"] += claims_raw
                gb["commission_expense"] += comm_raw
                gb["reinsurance_expense"] += reins_exp_raw
                gb["reinsurance_revenue"] += reins_rev_raw
                gb["reinsurance_net_result"] += reins_net_raw
                gb["other_expenses"] += other_exp_raw
                gb["total_expenses"] += total_exp_raw
                gb["underwriting_result"] += uw_raw
                if assets is not None:
                    gb["total_assets"] += assets
                    gb["has_assets"] = True
                if equity is not None:
                    gb["equity"] += equity
                    gb["has_equity"] = True
                if net_inc is not None:
                    gb["net_income"] += net_inc
                    gb["has_net_income"] = True
                if pla is not None:
                    gb["pla"] += pla
                    gb["has_pla"] = True
                if cmr is not None:
                    gb["cmr"] += cmr
                    gb["has_cmr"] = True

            # Also include prior-year entities belonging to the same economic group even if they had 0 in current year
            if prior_entity_map:
                active_coentis = {str(r[0]) for r in entity_rows}
                for m_coenti, m_prior_val in prior_entity_map.items():
                    if m_coenti not in active_coentis:
                        d_info = dim_map.get(m_coenti)
                        if d_info is not None:
                            m_gid = (
                                d_info["resolved_group_id"]
                                if mode == "curated"
                                else d_info["official_cogrupo"]
                            )
                            if m_gid in group_buckets:
                                group_buckets[m_gid]["prior_issued"] += m_prior_val
                                group_buckets[m_gid]["has_prior"] = True

            sorted_groups = sorted(
                group_buckets.values(),
                key=lambda b: (b["issued_premium"], b["group_name"]),
                reverse=True,
            )

            ranking_groups: list[dict[str, Any]] = []
            cum_grp_share = 0.0
            hhi_groups_sum = 0.0
            for idx, gb in enumerate(sorted_groups, start=1):
                g_issued = gb["issued_premium"]
                g_earned = gb["earned_premium"]
                g_claims = gb["incurred_claims"]
                g_comm = gb["commission_expense"]
                g_pla = _num(gb["pla"]) if gb["has_pla"] else None
                g_cmr = _num(gb["cmr"]) if gb["has_cmr"] else None
                g_share = (g_issued / total_issued) * 100.0 if total_issued > 0 else 0.0
                if g_share > 0:
                    hhi_groups_sum += g_share * g_share
                cum_grp_share += g_share

                rules_sorted = sorted(
                    gb["rules"],
                    key=lambda r_name: (RULE_PRIORITY.get(r_name, 99), r_name),
                )
                primary_rule = rules_sorted[0] if rules_sorted else "susep_official"

                ranking_groups.append(
                    {
                        "rank": idx,
                        "group_id": gb["group_id"],
                        "group_name": gb["group_name"],
                        "entity_count": gb["entity_count"],
                        "member_rules": rules_sorted,
                        "source_rule": primary_rule,
                        "issued_premium": _num(g_issued) or 0.0,
                        "yoy_growth_pct": _yoy_pct(
                            g_issued,
                            gb["prior_issued"] if gb["has_prior"] else None,
                        ),
                        "market_share_pct": _num(g_share, 2) if total_issued > 0 else None,
                        "cumulative_share_pct": _num(min(cum_grp_share, 100.0), 2)
                        if total_issued > 0
                        else None,
                        "earned_premium": _num(g_earned) or 0.0,
                        "retained_premiums": _num(gb["retained_premiums"]) or 0.0,
                        "total_revenues": _num(gb["total_revenues"]) or 0.0,
                        "incurred_claims": _num(g_claims) or 0.0,
                        "commission_expense": _num(g_comm) or 0.0,
                        "reinsurance_expense": _num(gb["reinsurance_expense"]) or 0.0,
                        "reinsurance_revenue": _num(gb["reinsurance_revenue"]) or 0.0,
                        "reinsurance_net_result": _num(gb["reinsurance_net_result"]) or 0.0,
                        "other_expenses": _num(gb["other_expenses"]) or 0.0,
                        "total_expenses": _num(gb["total_expenses"]) or 0.0,
                        "underwriting_result": _num(gb["underwriting_result"]) or 0.0,
                        "loss_ratio_pct": _pct(g_claims, g_earned),
                        "expense_ratio_pct": _pct(g_comm, g_earned),
                        "combined_ratio_pct": _pct(g_claims + g_comm, g_earned),
                        "total_assets": _num(gb["total_assets"]) if gb["has_assets"] else None,
                        "equity": _num(gb["equity"]) if gb["has_equity"] else None,
                        "net_income": _num(gb["net_income"]) if gb["has_net_income"] else None,
                        "pla": g_pla,
                        "cmr": g_cmr,
                        "solvency_ratio_pct": _pct(g_pla, g_cmr),
                    }
                )

            # Market KPIs across active entities in filter
            tot_earned = sum(float(r[9] or 0.0) for r in entity_rows)
            tot_retained = sum(float(r[10] or 0.0) for r in entity_rows)
            tot_revenues = sum(float(r[11] or 0.0) for r in entity_rows)
            tot_claims = sum(float(r[12] or 0.0) for r in entity_rows)
            tot_comm = sum(float(r[13] or 0.0) for r in entity_rows)
            tot_reins_exp = sum(float(r[14] or 0.0) for r in entity_rows)
            tot_reins_rev = sum(float(r[15] or 0.0) for r in entity_rows)
            tot_reins_net = sum(float(r[16] or 0.0) for r in entity_rows)
            tot_other_exp = sum(float(r[17] or 0.0) for r in entity_rows)
            tot_expenses = sum(float(r[18] or 0.0) for r in entity_rows)
            tot_uw = sum(float(r[19] or 0.0) for r in entity_rows)

            assets_vals = [float(r[20]) for r in entity_rows if r[20] is not None]
            equity_vals = [float(r[21]) for r in entity_rows if r[21] is not None]
            net_inc_vals = [float(r[22]) for r in entity_rows if r[22] is not None]
            pla_vals = [float(r[23]) for r in entity_rows if r[23] is not None]
            cmr_vals = [float(r[24]) for r in entity_rows if r[24] is not None]

            tot_assets = _num(sum(assets_vals)) if assets_vals else None
            tot_equity = _num(sum(equity_vals)) if equity_vals else None
            tot_net_income = _num(sum(net_inc_vals)) if net_inc_vals else None
            tot_pla = _num(sum(pla_vals)) if pla_vals else None
            tot_cmr = _num(sum(cmr_vals)) if cmr_vals else None

            top5_ent_issued = sum(float(r[8] or 0.0) for r in entity_rows[:5])
            top5_grp_issued = sum(float(g["issued_premium"] or 0.0) for g in sorted_groups[:5])

            kpis = {
                "year": year,
                "is_ytd": is_ytd,
                "max_anomes": max_anomes,
                "yoy_comparison_label": yoy_label,
                "entity_count": len(ranking_entities),
                "group_count": len(ranking_groups),
                "issued_premium": _num(total_issued) or 0.0,
                "yoy_growth_pct": _yoy_pct(total_issued, prior_market_issued),
                "earned_premium": _num(tot_earned) or 0.0,
                "retained_premiums": _num(tot_retained) or 0.0,
                "total_revenues": _num(tot_revenues) or 0.0,
                "incurred_claims": _num(tot_claims) or 0.0,
                "commission_expense": _num(tot_comm) or 0.0,
                "reinsurance_expense": _num(tot_reins_exp) or 0.0,
                "reinsurance_revenue": _num(tot_reins_rev) or 0.0,
                "reinsurance_net_result": _num(tot_reins_net) or 0.0,
                "other_expenses": _num(tot_other_exp) or 0.0,
                "total_expenses": _num(tot_expenses) or 0.0,
                "underwriting_result": _num(tot_uw) or 0.0,
                "loss_ratio_pct": _pct(tot_claims, tot_earned),
                "expense_ratio_pct": _pct(tot_comm, tot_earned),
                "combined_ratio_pct": _pct(tot_claims + tot_comm, tot_earned),
                "hhi_entities": _num(hhi_entities_sum, 2) if total_issued > 0 else None,
                "top5_share_pct": _pct(top5_ent_issued, total_issued),
                "hhi_groups": _num(hhi_groups_sum, 2) if total_issued > 0 else None,
                "top5_groups_share_pct": _pct(top5_grp_issued, total_issued),
                "total_assets": tot_assets,
                "total_equity": tot_equity,
                "net_income": tot_net_income,
                "solvency_pla": tot_pla,
                "solvency_cmr": tot_cmr,
                "solvency_ratio_pct": _pct(tot_pla, tot_cmr),
            }

            return {
                "filters": {
                    "year": year,
                    "group_mode": mode,
                    "lob_group": lob_grp or None,
                    "coramo": coramo_norm or None,
                },
                "kpis": kpis,
                "monthly_trend": monthly_trend,
                "by_macro_lob": by_macro_lob,
                "by_ramo": by_ramo,
                "ranking_entities": ranking_entities,
                "ranking_groups": ranking_groups,
            }
        finally:
            cur.close()

    # ------------------------------------------------------------------
    # 3. GET /api/entity
    # ------------------------------------------------------------------
    def get_entity(self, coenti: str = "", year: int = 2025) -> dict[str, Any] | None:
        year_str = str(year)
        coenti_norm = _normalize_coenti(coenti)

        cur = self.cursor()
        try:
            if not coenti_norm:
                top_row = cur.execute(
                    """
                    SELECT coenti
                    FROM gold.gold_lob_yearly
                    WHERE reference_year = ?
                    GROUP BY 1
                    ORDER BY SUM(issued_premium) DESC
                    LIMIT 1
                    """,
                    [year_str],
                ).fetchone()
                if not top_row:
                    return None
                coenti_norm = str(top_row[0])

            prof_row = cur.execute(
                """
                SELECT
                    COALESCE(g.coenti, e.coenti) AS coenti,
                    COALESCE(g.entity_name, e.entity_name) AS entity_name,
                    COALESCE(g.cnpj, '') AS cnpj,
                    COALESCE(g.official_cogrupo, e.official_cogrupo, '') AS official_cogrupo,
                    COALESCE(g.official_nogrupo, e.official_nogrupo, '') AS official_nogrupo,
                    COALESCE(g.resolved_group_id, 'IND_' || COALESCE(g.coenti, e.coenti)) AS resolved_group_id,
                    COALESCE(g.resolved_group_name, g.entity_name, e.entity_name) AS resolved_group_name,
                    COALESCE(g.source_rule, 'independent_split') AS source_rule,
                    COALESCE(g.reason, '') AS reason,
                    COALESCE(g.evidence, '') AS evidence,
                    g.effective_from,
                    g.effective_to
                FROM main.dim_economic_groups g
                FULL OUTER JOIN gold.dim_entities e ON g.coenti = e.coenti
                WHERE COALESCE(g.coenti, e.coenti) = ?
                LIMIT 1
                """,
                [coenti_norm],
            ).fetchone()

            if not prof_row:
                return None

            profile = {
                "coenti": str(prof_row[0]),
                "entity_name": str(prof_row[1] or f"ENTIDADE {coenti_norm}"),
                "cnpj": str(prof_row[2] or ""),
                "official_cogrupo": str(prof_row[3] or ""),
                "official_nogrupo": str(prof_row[4] or ""),
                "resolved_group_id": str(prof_row[5] or ""),
                "resolved_group_name": str(prof_row[6] or ""),
                "source_rule": str(prof_row[7] or ""),
                "reason": str(prof_row[8] or ""),
                "evidence": str(prof_row[9] or ""),
                "effective_from": prof_row[10],
                "effective_to": prof_row[11],
            }

            # Accounting & Solvency snapshot for latest month in `year`
            yr_start_month = f"{year_str}01"
            yr_end_month = f"{year_str}12"
            bs_row = cur.execute(
                """
                SELECT
                    b.reference_month,
                    b.total_assets,
                    b.total_liabilities,
                    b.total_liabilities_and_equity,
                    b.total_equity,
                    b.technical_provisions,
                    COALESCE(a.is_balanced, b.is_balanced) AS is_balanced,
                    COALESCE(a.balance_diff, b.balance_diff) AS balance_diff
                FROM gold.gold_balance_sheet b
                LEFT JOIN gold.audit_accounting_balance a
                    ON b.coenti = a.coenti AND b.reference_month = a.reference_month
                WHERE b.coenti = ? AND b.reference_month >= ? AND b.reference_month <= ?
                ORDER BY b.reference_month DESC
                LIMIT 1
                """,
                [coenti_norm, yr_start_month, yr_end_month],
            ).fetchone()

            dre_row = cur.execute(
                """
                SELECT
                    reference_month,
                    net_income_ytd,
                    earned_premiums_ytd,
                    operating_result_ytd,
                    financial_result_ytd
                FROM gold.gold_income_statement
                WHERE coenti = ? AND reference_month >= ? AND reference_month <= ?
                ORDER BY reference_month DESC
                LIMIT 1
                """,
                [coenti_norm, yr_start_month, yr_end_month],
            ).fetchone()

            solv_row = cur.execute(
                """
                SELECT
                    reference_month,
                    pla,
                    cmr,
                    solvency_surplus,
                    is_compliant
                FROM gold.gold_solvency
                WHERE coenti = ? AND reference_month >= ? AND reference_month <= ?
                ORDER BY reference_month DESC
                LIMIT 1
                """,
                [coenti_norm, yr_start_month, yr_end_month],
            ).fetchone()

            acct_months = [
                int(r[0])
                for r in (bs_row, dre_row, solv_row)
                if r is not None and r[0] is not None and str(r[0]).isdigit()
            ]
            acct_anomes = max(acct_months) if acct_months else None
            pla_val = _num(solv_row[1]) if solv_row else None
            cmr_val = _num(solv_row[2]) if solv_row else None

            accounting = {
                "anomes": acct_anomes,
                "total_assets": _num(bs_row[1]) if bs_row else None,
                "total_liabilities": _num(bs_row[2]) if bs_row else None,
                "total_liabilities_and_equity": _num(bs_row[3]) if bs_row else None,
                "equity": _num(bs_row[4]) if bs_row else None,
                "technical_provisions": _num(bs_row[5]) if bs_row else None,
                "is_balanced": bool(bs_row[6]) if (bs_row and bs_row[6] is not None) else None,
                "balance_diff": _num(bs_row[7]) if bs_row else None,
                "ytd_net_income": _num(dre_row[1]) if dre_row else None,
                "ytd_earned_premiums": _num(dre_row[2]) if dre_row else None,
                "ytd_operating_result": _num(dre_row[3]) if dre_row else None,
                "ytd_financial_result": _num(dre_row[4]) if dre_row else None,
                "pla": pla_val,
                "cmr": cmr_val,
                "solvency_surplus": _num(solv_row[3]) if solv_row else None,
                "is_compliant": bool(solv_row[4])
                if (solv_row and solv_row[4] is not None)
                else None,
                "solvency_ratio_pct": _pct(pla_val, cmr_val),
            }

            # Portfolio LoB breakdown for this insurer in `year`
            lob_rows = cur.execute(
                """
                SELECT
                    TRIM(coramo) AS coramo,
                    COALESCE(line_of_business_name, TRIM(coramo) || ' - Ramo') AS ramo_name,
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    issued_premium,
                    market_share_lob_pct,
                    earned_premiums,
                    retained_premiums,
                    total_revenues,
                    incurred_claims,
                    commission_expense,
                    reinsurance_net_result,
                    incurred_claims_cap AS other_expenses,
                    total_expenses,
                    underwriting_result,
                    loss_ratio_pct,
                    expense_ratio_pct,
                    combined_ratio_pct
                FROM gold.gold_lob_yearly
                WHERE coenti = ? AND reference_year = ?
                ORDER BY issued_premium DESC, coramo ASC
                """,
                [coenti_norm, year_str],
            ).fetchall()

            entity_total_issued = sum(float(r[4] or 0.0) for r in lob_rows)
            lob_breakdown: list[dict[str, Any]] = []
            for r in lob_rows:
                issued = _num(r[4]) or 0.0
                lob_breakdown.append(
                    {
                        "coramo": str(r[0]),
                        "ramo_name": str(r[1]),
                        "lob_group_code": str(r[2]),
                        "lob_group_name": str(r[3]),
                        "issued_premium": issued,
                        "portfolio_weight_pct": _pct(issued, entity_total_issued),
                        "lob_market_share_pct": _num(r[5], 2),
                        "earned_premium": _num(r[6]) or 0.0,
                        "retained_premiums": _num(r[7]) or 0.0,
                        "total_revenues": _num(r[8]) or 0.0,
                        "incurred_claims": _num(r[9]) or 0.0,
                        "commission_expense": _num(r[10]) or 0.0,
                        "reinsurance_net_result": _num(r[11]) or 0.0,
                        "other_expenses": _num(r[12]) or 0.0,
                        "total_expenses": _num(r[13]) or 0.0,
                        "underwriting_result": _num(r[14]) or 0.0,
                        "loss_ratio_pct": _num(r[15], 2),
                        "expense_ratio_pct": _num(r[16], 2),
                        "combined_ratio_pct": _num(r[17], 2),
                    }
                )

            # Monthly history (last 24 months up to selected year end)
            max_hist_month = f"{year_str}12"
            hist_rows = cur.execute(
                """
                WITH m_lob AS (
                    SELECT
                        reference_month,
                        SUM(issued_premium) AS issued_premium,
                        SUM(earned_premiums) AS earned_premium,
                        SUM(incurred_claims) AS incurred_claims,
                        SUM(commission_expense) AS commission_expense,
                        SUM(underwriting_result) AS underwriting_result
                    FROM gold.gold_lob_monthly
                    WHERE coenti = ? AND reference_month <= ?
                    GROUP BY 1
                ),
                m_bs AS (
                    SELECT reference_month, total_equity, total_assets
                    FROM gold.gold_balance_sheet
                    WHERE coenti = ? AND reference_month <= ?
                ),
                m_solv AS (
                    SELECT reference_month, pla, cmr
                    FROM gold.gold_solvency
                    WHERE coenti = ? AND reference_month <= ?
                ),
                all_months AS (
                    SELECT reference_month FROM m_lob
                    UNION
                    SELECT reference_month FROM m_bs
                    UNION
                    SELECT reference_month FROM m_solv
                ),
                recent_24 AS (
                    SELECT reference_month
                    FROM all_months
                    ORDER BY reference_month DESC
                    LIMIT 24
                )
                SELECT
                    CAST(r.reference_month AS INTEGER) AS anomes,
                    l.issued_premium,
                    l.earned_premium,
                    l.incurred_claims,
                    l.commission_expense,
                    l.underwriting_result,
                    b.total_equity,
                    s.pla,
                    s.cmr
                FROM recent_24 r
                LEFT JOIN m_lob l ON r.reference_month = l.reference_month
                LEFT JOIN m_bs b ON r.reference_month = b.reference_month
                LEFT JOIN m_solv s ON r.reference_month = s.reference_month
                ORDER BY anomes ASC
                """,
                [
                    coenti_norm,
                    max_hist_month,
                    coenti_norm,
                    max_hist_month,
                    coenti_norm,
                    max_hist_month,
                ],
            ).fetchall()

            monthly_history: list[dict[str, Any]] = []
            for r in hist_rows:
                h_issued = _num(r[1])
                h_earned = _num(r[2])
                h_claims = _num(r[3])
                h_comm = _num(r[4])
                h_uw = _num(r[5])
                h_eq = _num(r[6])
                h_pla = _num(r[7])
                h_cmr = _num(r[8])
                monthly_history.append(
                    {
                        "anomes": int(r[0]),
                        "issued_premium": h_issued,
                        "earned_premium": h_earned,
                        "incurred_claims": h_claims,
                        "commission_expense": h_comm,
                        "underwriting_result": h_uw,
                        "loss_ratio_pct": _pct(h_claims, h_earned),
                        "combined_ratio_pct": _pct(
                            (h_claims or 0.0) + (h_comm or 0.0)
                            if (h_claims is not None or h_comm is not None)
                            else None,
                            h_earned,
                        ),
                        "equity": h_eq,
                        "pla": h_pla,
                        "cmr": h_cmr,
                        "solvency_ratio_pct": _pct(h_pla, h_cmr),
                    }
                )

            return {
                "year": year,
                "profile": profile,
                "accounting": accounting,
                "lob_breakdown": lob_breakdown,
                "monthly_history": monthly_history,
            }
        finally:
            cur.close()

    # ------------------------------------------------------------------
    # 4. GET /api/groups_audit
    # ------------------------------------------------------------------
    def get_groups_audit(self, rule: str = "", q: str = "") -> dict[str, Any]:
        rule_norm = rule.strip()
        q_norm = q.strip().lower()

        cur = self.cursor()
        try:
            rule_counts_rows = cur.execute(
                """
                SELECT source_rule, COUNT(*)
                FROM main.audit_economic_groups
                GROUP BY 1
                """
            ).fetchall()

            summary_by_rule: dict[str, int] = {
                "susep_official": 0,
                "independent_split": 0,
                "manual_override": 0,
                "cnpj_qsa": 0,
            }
            for r in rule_counts_rows:
                if r[0]:
                    summary_by_rule[str(r[0])] = int(r[1])

            acct_summary_row = cur.execute(
                """
                SELECT
                    COUNT(*) AS total_checks,
                    SUM(CASE WHEN is_balanced THEN 1 ELSE 0 END) AS balanced_count,
                    SUM(CASE WHEN NOT is_balanced THEN 1 ELSE 0 END) AS unbalanced_count,
                    ROUND(
                        100.0 * SUM(CASE WHEN is_balanced THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
                        4
                    ) AS balanced_pct,
                    MIN(CAST(reference_month AS INTEGER)) AS min_anomes,
                    MAX(CAST(reference_month AS INTEGER)) AS max_anomes
                FROM gold.audit_accounting_balance
                """
            ).fetchone()

            accounting_validation = {
                "total_checks": int(acct_summary_row[0]) if acct_summary_row else 0,
                "balanced_count": int(acct_summary_row[1] or 0) if acct_summary_row else 0,
                "unbalanced_count": int(acct_summary_row[2] or 0) if acct_summary_row else 0,
                "balanced_pct": _num(acct_summary_row[3], 4) if acct_summary_row else None,
                "min_anomes": int(acct_summary_row[4])
                if acct_summary_row and acct_summary_row[4]
                else None,
                "max_anomes": int(acct_summary_row[5])
                if acct_summary_row and acct_summary_row[5]
                else None,
                "tolerance_brl": 1.0,
            }

            where_clauses: list[str] = []
            params: list[Any] = []
            if rule_norm:
                where_clauses.append("a.source_rule = ?")
                params.append(rule_norm)
            if q_norm:
                like_pat = f"%{q_norm}%"
                where_clauses.append(
                    "("
                    "LOWER(COALESCE(a.coenti, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.entity_name, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.cnpj, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.official_cogrupo, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.official_nogrupo, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.resolved_group_id, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.resolved_group_name, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.reason, '')) LIKE ? OR "
                    "LOWER(COALESCE(a.evidence, '')) LIKE ?"
                    ")"
                )
                params.extend([like_pat] * 9)

            where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

            audit_rows = cur.execute(
                f"""
                WITH prem AS (
                    SELECT
                        coenti,
                        SUM(CASE WHEN reference_year = '2025' THEN issued_premium ELSE 0.0 END) AS prem_2025,
                        SUM(CASE WHEN reference_year = '2026' THEN issued_premium ELSE 0.0 END) AS prem_2026
                    FROM gold.gold_lob_yearly
                    WHERE reference_year IN ('2025', '2026')
                    GROUP BY 1
                )
                SELECT
                    a.coenti,
                    a.entity_name,
                    a.cnpj,
                    a.official_cogrupo,
                    a.official_nogrupo,
                    a.resolved_group_id,
                    a.resolved_group_name,
                    a.source_rule,
                    a.reason,
                    a.evidence,
                    a.effective_from,
                    a.effective_to,
                    a.updated_at,
                    COALESCE(p.prem_2025, 0.0) AS prem_2025,
                    COALESCE(p.prem_2026, 0.0) AS prem_2026
                FROM main.audit_economic_groups a
                LEFT JOIN prem p ON a.coenti = p.coenti
                {where_sql}
                ORDER BY
                    COALESCE(p.prem_2025, 0.0) DESC,
                    COALESCE(p.prem_2026, 0.0) DESC,
                    a.coenti ASC
                """,
                params,
            ).fetchall()

            rows: list[dict[str, Any]] = []
            for r in audit_rows:
                p25 = _num(r[13]) or 0.0
                p26 = _num(r[14]) or 0.0
                rows.append(
                    {
                        "coenti": str(r[0] or ""),
                        "entity_name": str(r[1] or ""),
                        "cnpj": str(r[2] or ""),
                        "official_cogrupo": str(r[3] or ""),
                        "official_nogrupo": str(r[4] or ""),
                        "resolved_group_id": str(r[5] or ""),
                        "resolved_group_name": str(r[6] or ""),
                        "source_rule": str(r[7] or ""),
                        "reason": str(r[8] or ""),
                        "evidence": str(r[9] or ""),
                        "effective_from": r[10],
                        "effective_to": r[11],
                        "updated_at": r[12],
                        "issued_premium_2025": p25,
                        "issued_premium_2026": p26,
                        "issued_premium": p25 if p25 != 0.0 else p26,
                    }
                )

            return {
                "total_entities": sum(summary_by_rule.values()),
                "filtered_count": len(rows),
                "summary_by_rule": summary_by_rule,
                "accounting_validation": accounting_validation,
                "rows": rows,
            }
        finally:
            cur.close()


class InsuranceAnalyticsHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP server carrying a `ReadOnlyWarehouse` instance."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        db_path: Path = DUCKDB_PATH,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        self.warehouse = ReadOnlyWarehouse(db_path=db_path)
        self.static_dir = Path(static_dir)
        super().__init__(server_address, DashboardRequestHandler)

    def server_close(self) -> None:
        try:
            self.warehouse.close()
        finally:
            super().server_close()


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving `/api/*` analytical JSON and static UI assets."""

    server: InsuranceAnalyticsHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")

    def _send_json_bytes(
        self,
        body: bytes,
        status: int = HTTPStatus.OK,
        head_only: bool = False,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_cors_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def _send_json(
        self,
        payload: Any,
        status: int = HTTPStatus.OK,
        head_only: bool = False,
    ) -> None:
        clean_payload = sanitize_for_json(payload)
        body = json.dumps(clean_payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._send_json_bytes(body, status=status, head_only=head_only)

    def _serve_static_file(self, rel_path: str, head_only: bool = False) -> None:
        static_root = self.server.static_dir.resolve()
        candidate = (static_root / rel_path).resolve()
        if not candidate.is_relative_to(static_root) or not candidate.is_file():
            self._send_json(
                {"error": "Not found", "path": rel_path},
                status=HTTPStatus.NOT_FOUND,
                head_only=head_only,
            )
            return

        content_type = EXTRA_MIME_TYPES.get(candidate.suffix.lower())
        if not content_type:
            guessed, _ = mimetypes.guess_type(str(candidate))
            content_type = guessed or "application/octet-stream"

        data = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._send_cors_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.end_headers()

    def do_HEAD(self) -> None:
        self._dispatch(head_only=True)

    def do_GET(self) -> None:
        self._dispatch(head_only=False)

    def _dispatch(self, head_only: bool = False) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query, keep_blank_values=True)

        def _param(name: str, default: str = "") -> str:
            vals = qs.get(name)
            return vals[0].strip() if vals else default

        def _int_param(name: str, default: int) -> int:
            raw = _param(name, "")
            if not raw:
                return default
            try:
                return int(raw)
            except ValueError as exc:
                raise ValueError(f"Invalid integer parameter '{name}': {raw!r}") from exc

        try:
            if path == "/api/health":
                self._send_json({"status": "ok"}, head_only=head_only)
                return

            if path == "/api/meta":
                body = self.server.warehouse.cached_json_bytes(
                    ("meta",),
                    self.server.warehouse.get_meta,
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path == "/api/overview":
                year = _int_param("year", 2025)
                group_mode = _param("group_mode", "curated")
                lob_group = _param("lob_group", "")
                coramo = _param("coramo", "")
                body = self.server.warehouse.cached_json_bytes(
                    ("overview", year, group_mode, lob_group, coramo),
                    lambda: self.server.warehouse.get_overview(
                        year=year,
                        group_mode=group_mode,
                        lob_group=lob_group,
                        coramo=coramo,
                    ),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path == "/api/entity":
                year = _int_param("year", 2025)
                coenti = _param("coenti", "")
                norm_key = _normalize_coenti(coenti)
                if norm_key:
                    mtime_ns = self.server.warehouse._current_mtime_ns()
                    with self.server.warehouse._cache_lock:
                        cached_ent = (
                            self.server.warehouse._json_cache.get(("entity", norm_key, year))
                            if mtime_ns == self.server.warehouse._cache_mtime_ns
                            else None
                        )
                    if cached_ent is not None:
                        self._send_json_bytes(cached_ent, head_only=head_only)
                        return
                    entity_data_check = self.server.warehouse.get_entity(coenti=norm_key, year=year)
                    if entity_data_check is None:
                        self._send_json(
                            {"error": f"Entity not found: {coenti!r}"},
                            status=HTTPStatus.NOT_FOUND,
                            head_only=head_only,
                        )
                        return
                    body = self.server.warehouse.cached_json_bytes(
                        ("entity", norm_key, year),
                        lambda: entity_data_check,
                    )
                    self._send_json_bytes(body, head_only=head_only)
                    return

                entity_data = self.server.warehouse.get_entity(coenti="", year=year)
                if entity_data is None:
                    self._send_json(
                        {"error": f"Entity not found: {coenti!r}"},
                        status=HTTPStatus.NOT_FOUND,
                        head_only=head_only,
                    )
                    return
                self._send_json(entity_data, head_only=head_only)
                return

            if path == "/api/groups_audit":
                rule = _param("rule", "")
                q = _param("q", "")
                body = self.server.warehouse.cached_json_bytes(
                    ("groups_audit", rule, q.lower()),
                    lambda: self.server.warehouse.get_groups_audit(rule=rule, q=q),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path.startswith("/api/"):
                self._send_json(
                    {"error": f"Unknown API endpoint: {path}"},
                    status=HTTPStatus.NOT_FOUND,
                    head_only=head_only,
                )
                return

            # Static asset routing (`/` -> `index.html`, `/static/...` or `/<asset>`)
            if path in ("", "/", "/index.html"):
                self._serve_static_file("index.html", head_only=head_only)
                return

            if path.startswith("/static/"):
                rel = path.removeprefix("/static/").lstrip("/")
                self._serve_static_file(rel, head_only=head_only)
                return

            self._serve_static_file(path.lstrip("/"), head_only=head_only)

        except ValueError as exc:
            self._send_json(
                {"error": str(exc)},
                status=HTTPStatus.BAD_REQUEST,
                head_only=head_only,
            )
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json(
                {"error": f"Internal server error: {exc}"},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
                head_only=head_only,
            )


def create_server(
    host: str = "127.0.0.1",
    port: int = 8795,
    db_path: Path = DUCKDB_PATH,
    static_dir: Path = STATIC_DIR,
) -> InsuranceAnalyticsHTTPServer:
    """Instantiate a configured `InsuranceAnalyticsHTTPServer` without blocking."""
    return InsuranceAnalyticsHTTPServer(
        server_address=(host, port),
        db_path=Path(db_path),
        static_dir=Path(static_dir),
    )


def run_server(
    host: str = "127.0.0.1",
    port: int = 8795,
    db_path: Path = DUCKDB_PATH,
    static_dir: Path = STATIC_DIR,
) -> int:
    """Start the analytical HTTP server and block until interrupted."""
    server = create_server(host=host, port=port, db_path=db_path, static_dir=static_dir)
    bound_host, bound_port = server.server_address[:2]
    print(
        f"[dashboard] Insurance Analytics server listening on http://{bound_host}:{bound_port} "
        f"(DuckDB read_only=True: {db_path})"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[dashboard] Shutting down server...")
    finally:
        server.server_close()
    return 0


def main() -> int:
    """Standalone CLI entry point for `python -m dashboard.server`."""
    parser = argparse.ArgumentParser(description="Insurance Analytics Dashboard Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8795)
    parser.add_argument("--db-path", default=str(DUCKDB_PATH))
    args = parser.parse_args()
    return run_server(host=args.host, port=args.port, db_path=Path(args.db_path))


if __name__ == "__main__":
    raise SystemExit(main())
