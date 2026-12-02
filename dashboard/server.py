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

from etl.config import DUCKDB_PATH, EXPORTS_DIR, PROJECT_ROOT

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

MONTH_ABBR_PT: dict[str, str] = {
    "01": "Jan",
    "02": "Fev",
    "03": "Mar",
    "04": "Abr",
    "05": "Mai",
    "06": "Jun",
    "07": "Jul",
    "08": "Ago",
    "09": "Set",
    "10": "Out",
    "11": "Nov",
    "12": "Dez",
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
    """Safe YoY growth percentage `((current - prior) / abs(prior)) * 100` when prior > 0."""
    if current is None or prior is None or prior <= 0:
        return None
    return _num(((current - prior) / prior) * 100.0, decimals=decimals)


def _signed_yoy_pct(current: float | None, prior: float | None, decimals: int = 2) -> float | None:
    """Safe YoY % for signed metrics like Resultado Tecnico using `abs(prior)` denominator."""
    if current is None or prior is None or prior == 0:
        return None
    return _num(((current - prior) / abs(prior)) * 100.0, decimals=decimals)


def _normalize_basis(raw: str | None) -> str:
    return "net" if (raw or "").strip().lower() == "net" else "gross"


def _basis_metrics(
    basis: str,
    gross_issued: float,
    ceded_prem: float,
    retained_issued: float,
    gross_earned: float,
    net_earned: float,
    gross_claims: float,
    net_claims: float,
    commission: float,
    other_expenses: float,
    cap_other_expenses: float,
    underwriting_result: float,
) -> dict[str, Any]:
    """Compute primary metrics for `gross` or `net` basis plus comparative reinsurance fields."""
    retention_ratio = _pct(retained_issued, gross_issued)
    gross_lr = _pct(gross_claims, gross_earned)
    net_lr = _pct(net_claims, net_earned)
    gross_comm = _pct(commission, gross_earned)
    net_comm = _pct(commission, net_earned)
    gross_other_ratio = _pct(other_expenses, gross_earned)
    net_other_ratio = _pct(cap_other_expenses, net_earned)
    gross_comb_pure = _pct(gross_claims + commission, gross_earned)
    gross_comb_unified = _pct(gross_claims + commission + other_expenses, gross_earned)
    net_comb = _pct(net_claims + commission + cap_other_expenses, net_earned)
    gross_margin = _pct(underwriting_result, gross_earned)
    net_margin = _pct(underwriting_result, net_earned)

    is_net = basis == "net"
    return {
        "basis": basis,
        "issued_premium": _num(retained_issued if is_net else gross_issued) or 0.0,
        "earned_premium": _num(net_earned if is_net else gross_earned) or 0.0,
        "incurred_claims": _num(net_claims if is_net else gross_claims) or 0.0,
        "gross_issued_premium": _num(gross_issued) or 0.0,
        "retained_issued_premium": _num(retained_issued) or 0.0,
        "ceded_reinsurance_premium": _num(ceded_prem) or 0.0,
        "retention_ratio_pct": retention_ratio,
        "gross_earned_premium": _num(gross_earned) or 0.0,
        "net_earned_premium": _num(net_earned) or 0.0,
        "gross_incurred_claims": _num(gross_claims) or 0.0,
        "net_incurred_claims": _num(net_claims) or 0.0,
        "loss_ratio_pct": net_lr if is_net else gross_lr,
        "gross_loss_ratio_pct": gross_lr,
        "net_loss_ratio_pct": net_lr,
        "commercial_expense_ratio_pct": net_comm if is_net else gross_comm,
        "expense_ratio_pct": net_comm if is_net else gross_comm,
        "other_expense_ratio_pct": net_other_ratio if is_net else gross_other_ratio,
        "combined_ratio_pct": net_comb if is_net else gross_comb_unified,
        "gross_combined_ratio_pct": gross_comb_pure,
        "net_combined_ratio_pct": net_comb,
        "technical_margin_pct": net_margin if is_net else gross_margin,
        "net_technical_margin_pct": net_margin,
    }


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


def _normalize_period_id(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = raw.strip()
    if len(cleaned) == 6 and cleaned.isdigit():
        return f"{cleaned[:4]}-{cleaned[4:]}"
    return cleaned


def _format_period_label(period_type: str, year: int, ref_month: str) -> str:
    mon = MONTH_ABBR_PT.get(ref_month, ref_month)
    if period_type == "DEC_12M":
        return f"Dez/{year} (12m)"
    if period_type == "JUN_6M":
        return f"Jun/{year} (6m)"
    months = int(ref_month) if ref_month.isdigit() else 0
    return f"{mon}/{year} (YTD {months}m)"


class ReadOnlyWarehouse:
    """Thread-safe read-only DuckDB query gateway (`read_only=True` exclusively)."""

    def __init__(
        self,
        db_path: Path = DUCKDB_PATH,
        exports_dir: Path = EXPORTS_DIR,
    ) -> None:
        self.db_path = Path(db_path)
        self.exports_dir = Path(exports_dir)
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
        self._period_acct_cache: dict[tuple[str, str], dict[str, tuple[float | None, ...]]] = {}
        self._ref_periods_cache: list[dict[str, Any]] | None = None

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
                self._period_acct_cache.clear()
                self._ref_periods_cache = None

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
            if len(self._json_cache) >= 256:
                self._json_cache.clear()
            self._json_cache[key] = encoded
        return encoded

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

    def _get_reference_periods(self, cur: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
        """Load all reference periods (DEC_12M, JUN_6M, LATEST_YTD) sorted newest first."""
        self._ensure_fresh_caches()
        with self._cache_lock:
            if self._ref_periods_cache is not None:
                return self._ref_periods_cache

        rows = cur.execute(
            """
            SELECT
                period_id,
                period_type,
                CAST(year AS INTEGER) AS yr,
                ref_month,
                CAST(ref_anomes AS INTEGER) AS ref_anomes,
                MAX(months_included) AS months_count
            FROM gold.gold_lob_reference_periods
            GROUP BY 1, 2, 3, 4, 5
            ORDER BY ref_anomes DESC, period_id DESC
            """
        ).fetchall()

        periods: list[dict[str, Any]] = []
        for r in rows:
            pid = str(r[0])
            ptype = str(r[1])
            yr = int(r[2])
            rmon = str(r[3]).zfill(2)
            ranomes = int(r[4])
            mcnt = int(r[5])
            periods.append(
                {
                    "period_id": pid,
                    "label": _format_period_label(ptype, yr, rmon),
                    "period_type": ptype,
                    "year": yr,
                    "ref_month": rmon,
                    "ref_anomes": ranomes,
                    "months_count": mcnt,
                    "is_ytd": ptype == "LATEST_YTD",
                }
            )
        with self._cache_lock:
            self._ref_periods_cache = periods
        return periods

    def _resolve_period(
        self,
        cur: duckdb.DuckDBPyConnection,
        period: str = "",
        year: int | None = None,
    ) -> dict[str, Any]:
        """Resolve `period` or backward-compatible `year` to a concrete reference period."""
        periods = self._get_reference_periods(cur)
        if not periods:
            raise ValueError("No reference periods found in gold.gold_lob_reference_periods")

        by_id = {p["period_id"]: p for p in periods}
        norm_period = _normalize_period_id(period)
        if norm_period:
            matched = by_id.get(norm_period)
            if matched is None:
                raise ValueError(f"Unknown reference period: {period!r}")
            return matched

        if year is not None:
            dec_id = f"{year}-12"
            if dec_id in by_id:
                return by_id[dec_id]
            for p in periods:
                if p["year"] == year:
                    return p
            raise ValueError(f"No reference period available for year {year}")

        for p in periods:
            if p["period_type"] == "DEC_12M":
                return p
        return periods[0]

    def _get_entity_dim_map(self, cur: duckdb.DuckDBPyConnection) -> dict[str, dict[str, str]]:
        """Fast lookup of entity names and economic group mappings for all entities."""
        self._ensure_fresh_caches()
        with self._cache_lock:
            if self._entity_dim_cache is not None:
                return self._entity_dim_cache

        rows = cur.execute(
            """
            SELECT
                COALESCE(g.coenti, e.coenti) AS coenti,
                COALESCE(
                    g.entity_name,
                    e.entity_name,
                    'ENTIDADE ' || COALESCE(g.coenti, e.coenti)
                ) AS entity_name,
                COALESCE(
                    NULLIF(g.official_cogrupo, ''),
                    NULLIF(e.official_cogrupo, ''),
                    '99999'
                ) AS official_cogrupo,
                COALESCE(
                    NULLIF(g.official_nogrupo, ''),
                    NULLIF(e.official_nogrupo, ''),
                    'NAO INFORMADO'
                ) AS official_nogrupo,
                COALESCE(
                    NULLIF(g.resolved_group_id, ''),
                    'IND_' || COALESCE(g.coenti, e.coenti)
                ) AS resolved_group_id,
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

    def _get_period_acct_map(
        self,
        cur: duckdb.DuckDBPyConnection,
        year_str: str,
        end_anomes_str: str,
    ) -> dict[str, tuple[float | None, float | None, float | None, float | None, float | None]]:
        """Latest Balance Sheet, YTD Net Income, and Solvency snapshot up to `end_anomes_str`."""
        self._ensure_fresh_caches()
        cache_key = (year_str, end_anomes_str)
        with self._cache_lock:
            cached = self._period_acct_cache.get(cache_key)
            if cached is not None:
                return cached

        yr_start = f"{year_str}01"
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
            [yr_start, end_anomes_str],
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
            [yr_start, end_anomes_str],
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
            [yr_start, end_anomes_str],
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
            if len(self._period_acct_cache) >= 32:
                self._period_acct_cache.clear()
            self._period_acct_cache[cache_key] = combined
        return combined

    # ------------------------------------------------------------------
    # 1. GET /api/meta
    # ------------------------------------------------------------------
    def get_meta(self) -> dict[str, Any]:
        cur = self.cursor()
        try:
            reference_periods = self._get_reference_periods(cur)
            default_period = next(
                (p["period_id"] for p in reference_periods if p["period_type"] == "DEC_12M"),
                reference_periods[0]["period_id"] if reference_periods else "2025-12",
            )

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
                    FROM gold.gold_lob_reference_periods
                    WHERE period_id = ?
                      AND lob_group_code IS NOT NULL
                    GROUP BY 1
                )
                SELECT c.code, c.name
                FROM catalog_macros c
                LEFT JOIN prem_ref p ON c.code = p.code
                ORDER BY COALESCE(p.prem, -1e18) DESC, c.code ASC
                """,
                [default_period],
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
                "default_period": default_period,
                "reference_periods": reference_periods,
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
        period: str = "",
        year: int | None = None,
        group_mode: str = "curated",
        lob_group: str = "",
        coramo: str = "",
        basis: str = "gross",
    ) -> dict[str, Any]:
        mode = "as_reported" if group_mode == "as_reported" else "curated"
        basis_mode = _normalize_basis(basis)
        is_net = basis_mode == "net"
        lob_grp = _normalize_lob_group(lob_group)
        coramo_norm = coramo.strip()

        cur = self.cursor()
        try:
            pinfo = self._resolve_period(cur, period=period, year=year)
            period_id: str = pinfo["period_id"]
            period_type: str = pinfo["period_type"]
            period_label: str = pinfo["label"]
            p_year: int = pinfo["year"]
            ref_month: str = pinfo["ref_month"]
            ref_anomes: int = pinfo["ref_anomes"]
            ref_anomes_str = str(ref_anomes)
            year_str = str(p_year)
            prior_year_str = str(p_year - 1)
            is_ytd: bool = bool(pinfo["is_ytd"])
            months_count: int = int(pinfo["months_count"])

            trend_min_month = f"{p_year - 3:04d}{ref_month}"

            lob_clauses: list[str] = []
            lob_params: list[Any] = []
            if lob_grp:
                lob_clauses.append("COALESCE(lob_group_code, '00') = ?")
                lob_params.append(lob_grp)
            if coramo_norm:
                lob_clauses.append("TRIM(coramo) = ?")
                lob_params.append(coramo_norm)
            lob_where_sql = (" AND " + " AND ".join(lob_clauses)) if lob_clauses else ""

            prem_col = "retained_issued_premium" if is_net else "issued_premium"

            # Apples-to-apples prior period comparison matching active basis (Gross vs Gross, Net vs Net)
            if period_type in ("DEC_12M", "JUN_6M"):
                prior_period_id = f"{prior_year_str}-{ref_month}"
                prior_rows = cur.execute(
                    f"""
                    SELECT
                        coenti,
                        COALESCE(lob_group_code, '00') AS lob_group_code,
                        TRIM(coramo) AS coramo,
                        {prem_col} AS basis_premium,
                        underwriting_result
                    FROM gold.gold_lob_reference_periods
                    WHERE period_id = ?
                    """,
                    [prior_period_id],
                ).fetchall()
                yoy_label = f"{period_id} vs {prior_period_id}"
            else:
                prior_end_anomes = f"{prior_year_str}{ref_month}"
                prior_rows = cur.execute(
                    f"""
                    SELECT
                        coenti,
                        COALESCE(lob_group_code, '00') AS lob_group_code,
                        TRIM(coramo) AS coramo,
                        SUM({prem_col}) AS basis_premium,
                        SUM(underwriting_result) AS underwriting_result
                    FROM gold.gold_lob_monthly
                    WHERE reference_month >= ? AND reference_month <= ?
                    GROUP BY 1, 2, 3
                    """,
                    [f"{prior_year_str}01", prior_end_anomes],
                ).fetchall()
                yoy_label = (
                    f"{year_str}01-{ref_anomes_str} vs {prior_year_str}01-{prior_end_anomes}"
                )

            prior_macro_issued: dict[str, float] = {}
            prior_macro_uw: dict[str, float] = {}
            prior_ramo_issued: dict[str, float] = {}
            prior_ramo_uw: dict[str, float] = {}
            prior_entity_issued: dict[str, float] = {}
            prior_entity_uw: dict[str, float] = {}
            for pr in prior_rows:
                p_coenti = str(pr[0])
                p_mcode = str(pr[1])
                p_coramo = str(pr[2])
                p_iss = float(pr[3] or 0.0)
                p_uw = float(pr[4] or 0.0)
                prior_macro_issued[p_mcode] = prior_macro_issued.get(p_mcode, 0.0) + p_iss
                prior_macro_uw[p_mcode] = prior_macro_uw.get(p_mcode, 0.0) + p_uw
                prior_ramo_issued[p_coramo] = prior_ramo_issued.get(p_coramo, 0.0) + p_iss
                prior_ramo_uw[p_coramo] = prior_ramo_uw.get(p_coramo, 0.0) + p_uw
                if (not lob_grp or p_mcode == lob_grp) and (
                    not coramo_norm or p_coramo == coramo_norm
                ):
                    prior_entity_issued[p_coenti] = prior_entity_issued.get(p_coenti, 0.0) + p_iss
                    prior_entity_uw[p_coenti] = prior_entity_uw.get(p_coenti, 0.0) + p_uw

            prior_market_issued = sum(prior_entity_issued.values()) if prior_entity_issued else None
            prior_market_uw = sum(prior_entity_uw.values()) if prior_entity_uw else None

            # Monthly trend: last 36 months ending <= ref_anomes_str
            trend_rows = cur.execute(
                f"""
                WITH recent AS (
                    SELECT
                        CAST(reference_month AS INTEGER) AS anomes,
                        SUM(issued_premium) AS gross_issued,
                        SUM(ceded_reinsurance_premium) AS ceded_prem,
                        SUM(retained_issued_premium) AS retained_issued,
                        SUM(earned_premiums) AS gross_earned,
                        SUM(net_earned_premium) AS net_earned,
                        SUM(incurred_claims) AS gross_claims,
                        SUM(net_incurred_claims) AS net_claims,
                        SUM(commission_expense) AS commission_expense,
                        SUM(other_expenses) AS other_expenses,
                        SUM(incurred_claims_cap - claims_recovery_cap) AS cap_other_expenses,
                        SUM(underwriting_result) AS underwriting_result
                    FROM gold.gold_lob_monthly
                    WHERE reference_month >= ? AND reference_month <= ? {lob_where_sql}
                    GROUP BY 1
                    ORDER BY 1 DESC
                    LIMIT 36
                )
                SELECT * FROM recent ORDER BY anomes ASC
                """,
                [trend_min_month, ref_anomes_str, *lob_params],
            ).fetchall()

            monthly_trend: list[dict[str, Any]] = []
            for r in trend_rows:
                bm = _basis_metrics(
                    basis=basis_mode,
                    gross_issued=float(r[1] or 0.0),
                    ceded_prem=float(r[2] or 0.0),
                    retained_issued=float(r[3] or 0.0),
                    gross_earned=float(r[4] or 0.0),
                    net_earned=float(r[5] or 0.0),
                    gross_claims=float(r[6] or 0.0),
                    net_claims=float(r[7] or 0.0),
                    commission=float(r[8] or 0.0),
                    other_expenses=float(r[9] or 0.0),
                    cap_other_expenses=float(r[10] or 0.0),
                    underwriting_result=float(r[11] or 0.0),
                )
                monthly_trend.append(
                    {
                        "anomes": int(r[0]),
                        "commission_expense": _num(r[8]),
                        "other_expenses": _num(r[9]),
                        "underwriting_result": _num(r[11]),
                        **bm,
                    }
                )

            # Macro-LoB breakdown across all Macro-LoBs for `period_id`
            macro_rows = cur.execute(
                f"""
                SELECT
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    COUNT(DISTINCT coenti) AS entity_count,
                    SUM(issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(earned_premiums) AS gross_earned,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(incurred_claims) AS gross_claims,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(commission_expense) AS commission_expense,
                    SUM(reinsurance_expense) AS reinsurance_expense,
                    SUM(reinsurance_revenue) AS reinsurance_revenue,
                    SUM(reinsurance_net_result) AS reinsurance_net_result,
                    SUM(other_expenses) AS other_expenses,
                    SUM(incurred_claims_cap - claims_recovery_cap) AS cap_other_expenses,
                    SUM(total_expenses) AS total_expenses,
                    SUM(underwriting_result) AS underwriting_result
                FROM gold.gold_lob_reference_periods
                WHERE period_id = ?
                GROUP BY 1, 2
                ORDER BY SUM({prem_col}) DESC
                """,
                [period_id],
            ).fetchall()

            unfiltered_period_issued = sum(
                float((r[5] if is_net else r[3]) or 0.0) for r in macro_rows
            )
            by_macro_lob: list[dict[str, Any]] = []
            for r in macro_rows:
                m_code = str(r[0])
                gross_iss = float(r[3] or 0.0)
                ceded_p = float(r[4] or 0.0)
                ret_iss = float(r[5] or 0.0)
                basis_iss = ret_iss if is_net else gross_iss
                uw = float(r[19] or 0.0)
                bm = _basis_metrics(
                    basis=basis_mode,
                    gross_issued=gross_iss,
                    ceded_prem=ceded_p,
                    retained_issued=ret_iss,
                    gross_earned=float(r[6] or 0.0),
                    net_earned=float(r[7] or 0.0),
                    gross_claims=float(r[10] or 0.0),
                    net_claims=float(r[11] or 0.0),
                    commission=float(r[12] or 0.0),
                    other_expenses=float(r[16] or 0.0),
                    cap_other_expenses=float(r[17] or 0.0),
                    underwriting_result=uw,
                )
                by_macro_lob.append(
                    {
                        "lob_group_code": m_code,
                        "lob_group_name": str(r[1]),
                        "entity_count": int(r[2]),
                        "yoy_growth_pct": _yoy_pct(basis_iss, prior_macro_issued.get(m_code)),
                        "underwriting_result_yoy_pct": _signed_yoy_pct(
                            uw,
                            prior_macro_uw.get(m_code),
                        ),
                        "market_share_pct": _pct(basis_iss, unfiltered_period_issued, decimals=2),
                        "retained_premiums": _num(r[8]) or 0.0,
                        "total_revenues": _num(r[9]) or 0.0,
                        "commission_expense": _num(r[12]) or 0.0,
                        "reinsurance_expense": _num(r[13]) or 0.0,
                        "reinsurance_revenue": _num(r[14]) or 0.0,
                        "reinsurance_net_result": _num(r[15]) or 0.0,
                        "other_expenses": _num(r[16]) or 0.0,
                        "total_expenses": _num(r[18]) or 0.0,
                        "underwriting_result": _num(uw) or 0.0,
                        **bm,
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
                    SUM(issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(earned_premiums) AS gross_earned,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(incurred_claims) AS gross_claims,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(commission_expense) AS commission_expense,
                    SUM(reinsurance_expense) AS reinsurance_expense,
                    SUM(reinsurance_revenue) AS reinsurance_revenue,
                    SUM(reinsurance_net_result) AS reinsurance_net_result,
                    SUM(other_expenses) AS other_expenses,
                    SUM(incurred_claims_cap - claims_recovery_cap) AS cap_other_expenses,
                    SUM(total_expenses) AS total_expenses,
                    SUM(underwriting_result) AS underwriting_result
                FROM gold.gold_lob_reference_periods
                WHERE period_id = ? {lob_where_sql}
                GROUP BY 1, 2, 3, 4
                ORDER BY SUM({prem_col}) DESC
                """,
                [period_id, *lob_params],
            ).fetchall()

            filtered_ramo_total_issued = sum(
                float((r[7] if is_net else r[5]) or 0.0) for r in ramo_rows
            )
            by_ramo: list[dict[str, Any]] = []
            for r in ramo_rows:
                c_code = str(r[0])
                gross_iss = float(r[5] or 0.0)
                ceded_p = float(r[6] or 0.0)
                ret_iss = float(r[7] or 0.0)
                basis_iss = ret_iss if is_net else gross_iss
                uw = float(r[21] or 0.0)
                bm = _basis_metrics(
                    basis=basis_mode,
                    gross_issued=gross_iss,
                    ceded_prem=ceded_p,
                    retained_issued=ret_iss,
                    gross_earned=float(r[8] or 0.0),
                    net_earned=float(r[9] or 0.0),
                    gross_claims=float(r[12] or 0.0),
                    net_claims=float(r[13] or 0.0),
                    commission=float(r[14] or 0.0),
                    other_expenses=float(r[18] or 0.0),
                    cap_other_expenses=float(r[19] or 0.0),
                    underwriting_result=uw,
                )
                by_ramo.append(
                    {
                        "coramo": c_code,
                        "ramo_name": str(r[1]),
                        "lob_group_code": str(r[2]),
                        "lob_group_name": str(r[3]),
                        "entity_count": int(r[4]),
                        "yoy_growth_pct": _yoy_pct(basis_iss, prior_ramo_issued.get(c_code)),
                        "underwriting_result_yoy_pct": _signed_yoy_pct(
                            uw,
                            prior_ramo_uw.get(c_code),
                        ),
                        "market_share_pct": _pct(basis_iss, filtered_ramo_total_issued, decimals=2),
                        "retained_premiums": _num(r[10]) or 0.0,
                        "total_revenues": _num(r[11]) or 0.0,
                        "commission_expense": _num(r[14]) or 0.0,
                        "reinsurance_expense": _num(r[15]) or 0.0,
                        "reinsurance_revenue": _num(r[16]) or 0.0,
                        "reinsurance_net_result": _num(r[17]) or 0.0,
                        "other_expenses": _num(r[18]) or 0.0,
                        "total_expenses": _num(r[20]) or 0.0,
                        "underwriting_result": _num(uw) or 0.0,
                        **bm,
                    }
                )

            # Entity-level LoB totals enriched in memory with cached dimensions & period accounting
            ent_lob_rows = cur.execute(
                f"""
                SELECT
                    coenti,
                    SUM(issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(earned_premiums) AS gross_earned,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(incurred_claims) AS gross_claims,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(commission_expense) AS commission_expense,
                    SUM(reinsurance_expense) AS reinsurance_expense,
                    SUM(reinsurance_revenue) AS reinsurance_revenue,
                    SUM(reinsurance_net_result) AS reinsurance_net_result,
                    SUM(other_expenses) AS other_expenses,
                    SUM(incurred_claims_cap - claims_recovery_cap) AS cap_other_expenses,
                    SUM(total_expenses) AS total_expenses,
                    SUM(underwriting_result) AS underwriting_result
                FROM gold.gold_lob_reference_periods
                WHERE period_id = ? {lob_where_sql}
                GROUP BY 1
                ORDER BY SUM({prem_col}) DESC, coenti ASC
                """,
                [period_id, *lob_params],
            ).fetchall()

            dim_map = self._get_entity_dim_map(cur)
            acct_map = self._get_period_acct_map(cur, year_str, ref_anomes_str)

            total_basis_issued = sum(
                float((r[3] if is_net else r[1]) or 0.0) for r in ent_lob_rows
            )
            ranking_entities: list[dict[str, Any]] = []
            group_buckets: dict[str, dict[str, Any]] = {}

            cum_share = 0.0
            hhi_entities_sum = 0.0
            active_coentis: set[str] = set()

            tot_gross_issued = 0.0
            tot_ceded_prem = 0.0
            tot_retained_issued = 0.0
            tot_gross_earned = 0.0
            tot_net_earned = 0.0
            tot_retained = 0.0
            tot_revenues = 0.0
            tot_gross_claims = 0.0
            tot_net_claims = 0.0
            tot_comm = 0.0
            tot_reins_exp = 0.0
            tot_reins_rev = 0.0
            tot_reins_net = 0.0
            tot_other_exp = 0.0
            tot_cap_other_exp = 0.0
            tot_expenses = 0.0
            tot_uw = 0.0
            assets_vals: list[float] = []
            equity_vals: list[float] = []
            net_inc_vals: list[float] = []
            pla_vals: list[float] = []
            cmr_vals: list[float] = []

            for idx, lr in enumerate(ent_lob_rows, start=1):
                coenti = str(lr[0])
                active_coentis.add(coenti)
                d_info = dim_map.get(coenti)
                if d_info is not None:
                    ent_name = d_info["entity_name"]
                    off_gid = d_info["official_cogrupo"]
                    off_gname = d_info["official_nogrupo"]
                    res_gid = d_info["resolved_group_id"]
                    res_gname = d_info["resolved_group_name"]
                    s_rule = d_info["source_rule"]
                    a_reason = d_info["audit_reason"]
                else:
                    ent_name = f"ENTIDADE {coenti}"
                    off_gid = "99999"
                    off_gname = "NAO INFORMADO"
                    res_gid = f"IND_{coenti}"
                    res_gname = ent_name
                    s_rule = "independent_split"
                    a_reason = ""

                grp_id = res_gid if mode == "curated" else off_gid
                grp_name = res_gname if mode == "curated" else off_gname

                gross_iss_raw = float(lr[1] or 0.0)
                ceded_raw = float(lr[2] or 0.0)
                ret_iss_raw = float(lr[3] or 0.0)
                gross_earned_raw = float(lr[4] or 0.0)
                net_earned_raw = float(lr[5] or 0.0)
                retained_raw = float(lr[6] or 0.0)
                revenues_raw = float(lr[7] or 0.0)
                gross_claims_raw = float(lr[8] or 0.0)
                net_claims_raw = float(lr[9] or 0.0)
                comm_raw = float(lr[10] or 0.0)
                reins_exp_raw = float(lr[11] or 0.0)
                reins_rev_raw = float(lr[12] or 0.0)
                reins_net_raw = float(lr[13] or 0.0)
                other_exp_raw = float(lr[14] or 0.0)
                cap_other_raw = float(lr[15] or 0.0)
                total_exp_raw = float(lr[16] or 0.0)
                uw_raw = float(lr[17] or 0.0)

                basis_iss_raw = ret_iss_raw if is_net else gross_iss_raw

                tot_gross_issued += gross_iss_raw
                tot_ceded_prem += ceded_raw
                tot_retained_issued += ret_iss_raw
                tot_gross_earned += gross_earned_raw
                tot_net_earned += net_earned_raw
                tot_retained += retained_raw
                tot_revenues += revenues_raw
                tot_gross_claims += gross_claims_raw
                tot_net_claims += net_claims_raw
                tot_comm += comm_raw
                tot_reins_exp += reins_exp_raw
                tot_reins_rev += reins_rev_raw
                tot_reins_net += reins_net_raw
                tot_other_exp += other_exp_raw
                tot_cap_other_exp += cap_other_raw
                tot_expenses += total_exp_raw
                tot_uw += uw_raw

                assets, equity, net_inc, pla, cmr = acct_map.get(
                    coenti,
                    (None, None, None, None, None),
                )
                if assets is not None:
                    assets_vals.append(assets)
                if equity is not None:
                    equity_vals.append(equity)
                if net_inc is not None:
                    net_inc_vals.append(net_inc)
                if pla is not None:
                    pla_vals.append(pla)
                if cmr is not None:
                    cmr_vals.append(cmr)

                share_exact = (
                    (basis_iss_raw / total_basis_issued) * 100.0
                    if total_basis_issued > 0
                    else 0.0
                )
                if share_exact > 0:
                    hhi_entities_sum += share_exact * share_exact
                cum_share += share_exact

                prior_ent_issued = prior_entity_issued.get(coenti)
                prior_ent_uw = prior_entity_uw.get(coenti)

                ent_bm = _basis_metrics(
                    basis=basis_mode,
                    gross_issued=gross_iss_raw,
                    ceded_prem=ceded_raw,
                    retained_issued=ret_iss_raw,
                    gross_earned=gross_earned_raw,
                    net_earned=net_earned_raw,
                    gross_claims=gross_claims_raw,
                    net_claims=net_claims_raw,
                    commission=comm_raw,
                    other_expenses=other_exp_raw,
                    cap_other_expenses=cap_other_raw,
                    underwriting_result=uw_raw,
                )

                ranking_entities.append(
                    {
                        "rank": idx,
                        "coenti": coenti,
                        "entity_name": ent_name,
                        "group_id": grp_id,
                        "group_name": grp_name,
                        "source_rule": s_rule,
                        "audit_reason": a_reason,
                        "yoy_growth_pct": _yoy_pct(basis_iss_raw, prior_ent_issued),
                        "underwriting_result_yoy_pct": _signed_yoy_pct(uw_raw, prior_ent_uw),
                        "market_share_pct": _num(share_exact, 2)
                        if total_basis_issued > 0
                        else None,
                        "cumulative_share_pct": _num(min(cum_share, 100.0), 2)
                        if total_basis_issued > 0
                        else None,
                        "retained_premiums": _num(retained_raw) or 0.0,
                        "total_revenues": _num(revenues_raw) or 0.0,
                        "commission_expense": _num(comm_raw) or 0.0,
                        "reinsurance_expense": _num(reins_exp_raw) or 0.0,
                        "reinsurance_revenue": _num(reins_rev_raw) or 0.0,
                        "reinsurance_net_result": _num(reins_net_raw) or 0.0,
                        "other_expenses": _num(other_exp_raw) or 0.0,
                        "total_expenses": _num(total_exp_raw) or 0.0,
                        "underwriting_result": _num(uw_raw) or 0.0,
                        **ent_bm,
                        "total_assets": assets,
                        "equity": equity,
                        "net_income": net_inc,
                        "pla": pla,
                        "cmr": cmr,
                        "solvency_ratio_pct": _pct(pla, cmr),
                    }
                )

                gb = group_buckets.setdefault(
                    grp_id,
                    {
                        "group_id": grp_id,
                        "group_name": grp_name,
                        "entity_count": 0,
                        "rules": set(),
                        "gross_issued": 0.0,
                        "ceded_prem": 0.0,
                        "retained_issued": 0.0,
                        "prior_issued": 0.0,
                        "has_prior": False,
                        "prior_uw": 0.0,
                        "has_prior_uw": False,
                        "gross_earned": 0.0,
                        "net_earned": 0.0,
                        "retained_premiums": 0.0,
                        "total_revenues": 0.0,
                        "gross_claims": 0.0,
                        "net_claims": 0.0,
                        "commission_expense": 0.0,
                        "reinsurance_expense": 0.0,
                        "reinsurance_revenue": 0.0,
                        "reinsurance_net_result": 0.0,
                        "other_expenses": 0.0,
                        "cap_other_expenses": 0.0,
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
                gb["gross_issued"] += gross_iss_raw
                gb["ceded_prem"] += ceded_raw
                gb["retained_issued"] += ret_iss_raw
                if prior_ent_issued is not None:
                    gb["prior_issued"] += prior_ent_issued
                    gb["has_prior"] = True
                if prior_ent_uw is not None:
                    gb["prior_uw"] += prior_ent_uw
                    gb["has_prior_uw"] = True
                gb["gross_earned"] += gross_earned_raw
                gb["net_earned"] += net_earned_raw
                gb["retained_premiums"] += retained_raw
                gb["total_revenues"] += revenues_raw
                gb["gross_claims"] += gross_claims_raw
                gb["net_claims"] += net_claims_raw
                gb["commission_expense"] += comm_raw
                gb["reinsurance_expense"] += reins_exp_raw
                gb["reinsurance_revenue"] += reins_rev_raw
                gb["reinsurance_net_result"] += reins_net_raw
                gb["other_expenses"] += other_exp_raw
                gb["cap_other_expenses"] += cap_other_raw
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

            # Include prior-period entities belonging to an active group even if 0 in current period
            if prior_entity_issued:
                for m_coenti, m_prior_val in prior_entity_issued.items():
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
                                if m_coenti in prior_entity_uw:
                                    group_buckets[m_gid]["prior_uw"] += prior_entity_uw[m_coenti]
                                    group_buckets[m_gid]["has_prior_uw"] = True

            sorted_groups = sorted(
                group_buckets.values(),
                key=lambda b: (
                    b["retained_issued"] if is_net else b["gross_issued"],
                    b["group_name"],
                ),
                reverse=True,
            )

            ranking_groups: list[dict[str, Any]] = []
            cum_grp_share = 0.0
            hhi_groups_sum = 0.0
            for idx, gb in enumerate(sorted_groups, start=1):
                g_basis_iss = gb["retained_issued"] if is_net else gb["gross_issued"]
                g_uw = gb["underwriting_result"]
                g_pla = _num(gb["pla"]) if gb["has_pla"] else None
                g_cmr = _num(gb["cmr"]) if gb["has_cmr"] else None
                g_share = (
                    (g_basis_iss / total_basis_issued) * 100.0 if total_basis_issued > 0 else 0.0
                )
                if g_share > 0:
                    hhi_groups_sum += g_share * g_share
                cum_grp_share += g_share

                rules_sorted = sorted(
                    gb["rules"],
                    key=lambda r_name: (RULE_PRIORITY.get(r_name, 99), r_name),
                )
                primary_rule = rules_sorted[0] if rules_sorted else "susep_official"

                grp_bm = _basis_metrics(
                    basis=basis_mode,
                    gross_issued=gb["gross_issued"],
                    ceded_prem=gb["ceded_prem"],
                    retained_issued=gb["retained_issued"],
                    gross_earned=gb["gross_earned"],
                    net_earned=gb["net_earned"],
                    gross_claims=gb["gross_claims"],
                    net_claims=gb["net_claims"],
                    commission=gb["commission_expense"],
                    other_expenses=gb["other_expenses"],
                    cap_other_expenses=gb["cap_other_expenses"],
                    underwriting_result=g_uw,
                )

                ranking_groups.append(
                    {
                        "rank": idx,
                        "group_id": gb["group_id"],
                        "group_name": gb["group_name"],
                        "entity_count": gb["entity_count"],
                        "member_rules": rules_sorted,
                        "source_rule": primary_rule,
                        "yoy_growth_pct": _yoy_pct(
                            g_basis_iss,
                            gb["prior_issued"] if gb["has_prior"] else None,
                        ),
                        "underwriting_result_yoy_pct": _signed_yoy_pct(
                            g_uw,
                            gb["prior_uw"] if gb["has_prior_uw"] else None,
                        ),
                        "market_share_pct": _num(g_share, 2) if total_basis_issued > 0 else None,
                        "cumulative_share_pct": _num(min(cum_grp_share, 100.0), 2)
                        if total_basis_issued > 0
                        else None,
                        "retained_premiums": _num(gb["retained_premiums"]) or 0.0,
                        "total_revenues": _num(gb["total_revenues"]) or 0.0,
                        "commission_expense": _num(gb["commission_expense"]) or 0.0,
                        "reinsurance_expense": _num(gb["reinsurance_expense"]) or 0.0,
                        "reinsurance_revenue": _num(gb["reinsurance_revenue"]) or 0.0,
                        "reinsurance_net_result": _num(gb["reinsurance_net_result"]) or 0.0,
                        "other_expenses": _num(gb["other_expenses"]) or 0.0,
                        "total_expenses": _num(gb["total_expenses"]) or 0.0,
                        "underwriting_result": _num(g_uw) or 0.0,
                        **grp_bm,
                        "total_assets": _num(gb["total_assets"]) if gb["has_assets"] else None,
                        "equity": _num(gb["equity"]) if gb["has_equity"] else None,
                        "net_income": _num(gb["net_income"]) if gb["has_net_income"] else None,
                        "pla": g_pla,
                        "cmr": g_cmr,
                        "solvency_ratio_pct": _pct(g_pla, g_cmr),
                    }
                )

            tot_assets = _num(sum(assets_vals)) if assets_vals else None
            tot_equity = _num(sum(equity_vals)) if equity_vals else None
            tot_net_income = _num(sum(net_inc_vals)) if net_inc_vals else None
            tot_pla = _num(sum(pla_vals)) if pla_vals else None
            tot_cmr = _num(sum(cmr_vals)) if cmr_vals else None

            top5_ent_issued = sum(
                float((r[3] if is_net else r[1]) or 0.0) for r in ent_lob_rows[:5]
            )
            top5_grp_issued = sum(
                float((g["retained_issued"] if is_net else g["gross_issued"]) or 0.0)
                for g in sorted_groups[:5]
            )

            kpi_bm = _basis_metrics(
                basis=basis_mode,
                gross_issued=tot_gross_issued,
                ceded_prem=tot_ceded_prem,
                retained_issued=tot_retained_issued,
                gross_earned=tot_gross_earned,
                net_earned=tot_net_earned,
                gross_claims=tot_gross_claims,
                net_claims=tot_net_claims,
                commission=tot_comm,
                other_expenses=tot_other_exp,
                cap_other_expenses=tot_cap_other_exp,
                underwriting_result=tot_uw,
            )

            kpis = {
                "period_id": period_id,
                "period_type": period_type,
                "period_label": period_label,
                "ref_anomes": ref_anomes,
                "months_count": months_count,
                "year": p_year,
                "is_ytd": is_ytd,
                "max_anomes": ref_anomes,
                "yoy_comparison_label": yoy_label,
                "entity_count": len(ranking_entities),
                "group_count": len(ranking_groups),
                "yoy_growth_pct": _yoy_pct(total_basis_issued, prior_market_issued),
                "retained_premiums": _num(tot_retained) or 0.0,
                "total_revenues": _num(tot_revenues) or 0.0,
                "commission_expense": _num(tot_comm) or 0.0,
                "reinsurance_expense": _num(tot_reins_exp) or 0.0,
                "reinsurance_revenue": _num(tot_reins_rev) or 0.0,
                "reinsurance_net_result": _num(tot_reins_net) or 0.0,
                "other_expenses": _num(tot_other_exp) or 0.0,
                "total_expenses": _num(tot_expenses) or 0.0,
                "underwriting_result": _num(tot_uw) or 0.0,
                "underwriting_result_yoy_pct": _signed_yoy_pct(tot_uw, prior_market_uw),
                **kpi_bm,
                "hhi_entities": _num(hhi_entities_sum, 2) if total_basis_issued > 0 else None,
                "top5_share_pct": _pct(top5_ent_issued, total_basis_issued),
                "hhi_groups": _num(hhi_groups_sum, 2) if total_basis_issued > 0 else None,
                "top5_groups_share_pct": _pct(top5_grp_issued, total_basis_issued),
                "total_assets": tot_assets,
                "total_equity": tot_equity,
                "net_income": tot_net_income,
                "solvency_pla": tot_pla,
                "solvency_cmr": tot_cmr,
                "solvency_ratio_pct": _pct(tot_pla, tot_cmr),
            }

            return {
                "filters": {
                    "period": period_id,
                    "period_type": period_type,
                    "period_label": period_label,
                    "year": p_year,
                    "group_mode": mode,
                    "basis": basis_mode,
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
    def get_entity(
        self,
        coenti: str = "",
        period: str = "",
        year: int | None = None,
        basis: str = "gross",
    ) -> dict[str, Any] | None:
        coenti_norm = _normalize_coenti(coenti)
        basis_mode = _normalize_basis(basis)
        is_net = basis_mode == "net"
        prem_col = "retained_issued_premium" if is_net else "issued_premium"

        cur = self.cursor()
        try:
            pinfo = self._resolve_period(cur, period=period, year=year)
            period_id: str = pinfo["period_id"]
            period_type: str = pinfo["period_type"]
            period_label: str = pinfo["label"]
            p_year: int = pinfo["year"]
            ref_anomes_str = str(pinfo["ref_anomes"])
            year_str = str(p_year)

            if not coenti_norm:
                top_row = cur.execute(
                    f"""
                    SELECT coenti
                    FROM gold.gold_lob_reference_periods
                    WHERE period_id = ?
                    GROUP BY 1
                    ORDER BY SUM({prem_col}) DESC
                    LIMIT 1
                    """,
                    [period_id],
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
                    COALESCE(
                        g.resolved_group_id,
                        'IND_' || COALESCE(g.coenti, e.coenti)
                    ) AS resolved_group_id,
                    COALESCE(
                        g.resolved_group_name,
                        g.entity_name,
                        e.entity_name
                    ) AS resolved_group_name,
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

            yr_start_month = f"{year_str}01"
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
                [coenti_norm, yr_start_month, ref_anomes_str],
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
                [coenti_norm, yr_start_month, ref_anomes_str],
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
                [coenti_norm, yr_start_month, ref_anomes_str],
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

            lob_rows = cur.execute(
                f"""
                SELECT
                    TRIM(coramo) AS coramo,
                    COALESCE(line_of_business_name, TRIM(coramo) || ' - Ramo') AS ramo_name,
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    issued_premium,
                    ceded_reinsurance_premium,
                    retained_issued_premium,
                    market_share_lob_pct,
                    net_market_share_lob_pct,
                    earned_premiums,
                    net_earned_premium,
                    retained_premiums,
                    total_revenues,
                    incurred_claims,
                    net_incurred_claims,
                    commission_expense,
                    reinsurance_net_result,
                    other_expenses,
                    (incurred_claims_cap - claims_recovery_cap) AS cap_other_expenses,
                    total_expenses,
                    underwriting_result
                FROM gold.gold_lob_reference_periods
                WHERE coenti = ? AND period_id = ?
                ORDER BY {prem_col} DESC, coramo ASC
                """,
                [coenti_norm, period_id],
            ).fetchall()

            ent_tot_gross_iss = sum(float(r[4] or 0.0) for r in lob_rows)
            ent_tot_ceded = sum(float(r[5] or 0.0) for r in lob_rows)
            ent_tot_ret_iss = sum(float(r[6] or 0.0) for r in lob_rows)
            ent_tot_gross_earned = sum(float(r[9] or 0.0) for r in lob_rows)
            ent_tot_net_earned = sum(float(r[10] or 0.0) for r in lob_rows)
            ent_tot_gross_claims = sum(float(r[13] or 0.0) for r in lob_rows)
            ent_tot_net_claims = sum(float(r[14] or 0.0) for r in lob_rows)
            ent_tot_comm = sum(float(r[15] or 0.0) for r in lob_rows)
            ent_tot_other = sum(float(r[17] or 0.0) for r in lob_rows)
            ent_tot_cap_other = sum(float(r[18] or 0.0) for r in lob_rows)
            ent_tot_uw = sum(float(r[20] or 0.0) for r in lob_rows)

            entity_total_basis_issued = ent_tot_ret_iss if is_net else ent_tot_gross_iss
            lob_breakdown: list[dict[str, Any]] = []
            for r in lob_rows:
                g_iss = float(r[4] or 0.0)
                c_prem = float(r[5] or 0.0)
                r_iss = float(r[6] or 0.0)
                b_iss = r_iss if is_net else g_iss
                bm = _basis_metrics(
                    basis=basis_mode,
                    gross_issued=g_iss,
                    ceded_prem=c_prem,
                    retained_issued=r_iss,
                    gross_earned=float(r[9] or 0.0),
                    net_earned=float(r[10] or 0.0),
                    gross_claims=float(r[13] or 0.0),
                    net_claims=float(r[14] or 0.0),
                    commission=float(r[15] or 0.0),
                    other_expenses=float(r[17] or 0.0),
                    cap_other_expenses=float(r[18] or 0.0),
                    underwriting_result=float(r[20] or 0.0),
                )
                lob_breakdown.append(
                    {
                        "coramo": str(r[0]),
                        "ramo_name": str(r[1]),
                        "lob_group_code": str(r[2]),
                        "lob_group_name": str(r[3]),
                        "portfolio_weight_pct": _pct(b_iss, entity_total_basis_issued),
                        "lob_market_share_pct": _num(r[8] if is_net else r[7], 2),
                        "gross_lob_market_share_pct": _num(r[7], 2),
                        "net_lob_market_share_pct": _num(r[8], 2),
                        "retained_premiums": _num(r[11]) or 0.0,
                        "total_revenues": _num(r[12]) or 0.0,
                        "commission_expense": _num(r[15]) or 0.0,
                        "reinsurance_net_result": _num(r[16]) or 0.0,
                        "other_expenses": _num(r[17]) or 0.0,
                        "total_expenses": _num(r[19]) or 0.0,
                        "underwriting_result": _num(r[20]) or 0.0,
                        **bm,
                    }
                )

            summary = {
                "commission_expense": _num(ent_tot_comm) or 0.0,
                "other_expenses": _num(ent_tot_other) or 0.0,
                "underwriting_result": _num(ent_tot_uw) or 0.0,
                **_basis_metrics(
                    basis=basis_mode,
                    gross_issued=ent_tot_gross_iss,
                    ceded_prem=ent_tot_ceded,
                    retained_issued=ent_tot_ret_iss,
                    gross_earned=ent_tot_gross_earned,
                    net_earned=ent_tot_net_earned,
                    gross_claims=ent_tot_gross_claims,
                    net_claims=ent_tot_net_claims,
                    commission=ent_tot_comm,
                    other_expenses=ent_tot_other,
                    cap_other_expenses=ent_tot_cap_other,
                    underwriting_result=ent_tot_uw,
                ),
            }

            hist_rows = cur.execute(
                """
                WITH m_lob AS (
                    SELECT
                        reference_month,
                        SUM(issued_premium) AS gross_issued,
                        SUM(ceded_reinsurance_premium) AS ceded_prem,
                        SUM(retained_issued_premium) AS retained_issued,
                        SUM(earned_premiums) AS gross_earned,
                        SUM(net_earned_premium) AS net_earned,
                        SUM(incurred_claims) AS gross_claims,
                        SUM(net_incurred_claims) AS net_claims,
                        SUM(commission_expense) AS commission_expense,
                        SUM(other_expenses) AS other_expenses,
                        SUM(incurred_claims_cap - claims_recovery_cap) AS cap_other_expenses,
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
                    l.gross_issued,
                    l.ceded_prem,
                    l.retained_issued,
                    l.gross_earned,
                    l.net_earned,
                    l.gross_claims,
                    l.net_claims,
                    l.commission_expense,
                    l.other_expenses,
                    l.cap_other_expenses,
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
                    ref_anomes_str,
                    coenti_norm,
                    ref_anomes_str,
                    coenti_norm,
                    ref_anomes_str,
                ],
            ).fetchall()

            monthly_history: list[dict[str, Any]] = []
            for r in hist_rows:
                has_lob = r[4] is not None
                h_eq = _num(r[12])
                h_pla = _num(r[13])
                h_cmr = _num(r[14])
                if has_lob:
                    h_bm = _basis_metrics(
                        basis=basis_mode,
                        gross_issued=float(r[1] or 0.0),
                        ceded_prem=float(r[2] or 0.0),
                        retained_issued=float(r[3] or 0.0),
                        gross_earned=float(r[4] or 0.0),
                        net_earned=float(r[5] or 0.0),
                        gross_claims=float(r[6] or 0.0),
                        net_claims=float(r[7] or 0.0),
                        commission=float(r[8] or 0.0),
                        other_expenses=float(r[9] or 0.0),
                        cap_other_expenses=float(r[10] or 0.0),
                        underwriting_result=float(r[11] or 0.0),
                    )
                else:
                    h_bm = {
                        "basis": basis_mode,
                        "issued_premium": None,
                        "earned_premium": None,
                        "incurred_claims": None,
                        "gross_issued_premium": None,
                        "retained_issued_premium": None,
                        "ceded_reinsurance_premium": None,
                        "retention_ratio_pct": None,
                        "gross_earned_premium": None,
                        "net_earned_premium": None,
                        "gross_incurred_claims": None,
                        "net_incurred_claims": None,
                        "loss_ratio_pct": None,
                        "gross_loss_ratio_pct": None,
                        "net_loss_ratio_pct": None,
                        "commercial_expense_ratio_pct": None,
                        "expense_ratio_pct": None,
                        "other_expense_ratio_pct": None,
                        "combined_ratio_pct": None,
                        "gross_combined_ratio_pct": None,
                        "net_combined_ratio_pct": None,
                        "technical_margin_pct": None,
                        "net_technical_margin_pct": None,
                    }
                monthly_history.append(
                    {
                        "anomes": int(r[0]),
                        "commission_expense": _num(r[8]),
                        "other_expenses": _num(r[9]),
                        "underwriting_result": _num(r[11]),
                        **h_bm,
                        "equity": h_eq,
                        "pla": h_pla,
                        "cmr": h_cmr,
                        "solvency_ratio_pct": _pct(h_pla, h_cmr),
                    }
                )

            return {
                "period_id": period_id,
                "period_type": period_type,
                "period_label": period_label,
                "year": p_year,
                "basis": basis_mode,
                "profile": profile,
                "summary": summary,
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
                        SUM(
                            CASE WHEN reference_year = '2025' THEN issued_premium ELSE 0.0 END
                        ) AS prem_2025,
                        SUM(
                            CASE WHEN reference_year = '2026' THEN issued_premium ELSE 0.0 END
                        ) AS prem_2026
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

    # ------------------------------------------------------------------
    # 5. GET /api/notes & GET /api/audit_dfs (JSON artifacts from exports/)
    # ------------------------------------------------------------------
    def _read_export_json(
        self,
        filename: str,
        fallback: dict[str, Any],
    ) -> dict[str, Any]:
        target = self.exports_dir / filename
        if not target.is_file():
            return fallback
        raw = target.read_text(encoding="utf-8")
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
        return {"data": parsed}

    def get_notes(self) -> dict[str, Any]:
        return self._read_export_json(
            "notas_explicativas.json",
            {
                "status": "pending",
                "title": "Notas Explicativas Metodologicas",
                "sections": [],
                "notes": [],
                "message": "Arquivo exports/notas_explicativas.json ainda nao foi gerado.",
            },
        )

    def get_audit_dfs(self) -> dict[str, Any]:
        return self._read_export_json(
            "audit_dfs_reconciliation.json",
            {
                "status": "pending",
                "summary": {},
                "entities": [],
                "rows": [],
                "message": "Arquivo exports/audit_dfs_reconciliation.json ainda nao foi gerado.",
            },
        )


class InsuranceAnalyticsHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP server carrying a `ReadOnlyWarehouse` instance."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        db_path: Path = DUCKDB_PATH,
        static_dir: Path = STATIC_DIR,
        exports_dir: Path = EXPORTS_DIR,
    ) -> None:
        self.warehouse = ReadOnlyWarehouse(db_path=db_path, exports_dir=exports_dir)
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

        def _opt_int_param(name: str) -> int | None:
            raw = _param(name, "")
            if not raw:
                return None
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
                period = _param("period", "")
                year = _opt_int_param("year")
                group_mode = _param("group_mode", "curated")
                lob_group = _param("lob_group", "")
                coramo = _param("coramo", "")
                basis = _normalize_basis(_param("basis", "gross"))
                body = self.server.warehouse.cached_json_bytes(
                    ("overview", period, year, group_mode, lob_group, coramo, basis),
                    lambda: self.server.warehouse.get_overview(
                        period=period,
                        year=year,
                        group_mode=group_mode,
                        lob_group=lob_group,
                        coramo=coramo,
                        basis=basis,
                    ),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path == "/api/entity":
                period = _param("period", "")
                year = _opt_int_param("year")
                coenti = _param("coenti", "")
                basis = _normalize_basis(_param("basis", "gross"))
                norm_key = _normalize_coenti(coenti)
                if norm_key:
                    self.server.warehouse._ensure_fresh_caches()
                    cache_key = ("entity", norm_key, period, year, basis)
                    with self.server.warehouse._cache_lock:
                        cached_ent = self.server.warehouse._json_cache.get(cache_key)
                    if cached_ent is not None:
                        self._send_json_bytes(cached_ent, head_only=head_only)
                        return
                    entity_data_check = self.server.warehouse.get_entity(
                        coenti=norm_key,
                        period=period,
                        year=year,
                        basis=basis,
                    )
                    if entity_data_check is None:
                        self._send_json(
                            {"error": f"Entity not found: {coenti!r}"},
                            status=HTTPStatus.NOT_FOUND,
                            head_only=head_only,
                        )
                        return
                    body = self.server.warehouse.cached_json_bytes(
                        cache_key,
                        lambda: entity_data_check,
                    )
                    self._send_json_bytes(body, head_only=head_only)
                    return

                entity_data = self.server.warehouse.get_entity(
                    coenti="",
                    period=period,
                    year=year,
                    basis=basis,
                )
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

            if path == "/api/notes":
                self._send_json(self.server.warehouse.get_notes(), head_only=head_only)
                return

            if path == "/api/audit_dfs":
                self._send_json(self.server.warehouse.get_audit_dfs(), head_only=head_only)
                return

            if path.startswith("/api/"):
                self._send_json(
                    {"error": f"Unknown API endpoint: {path}"},
                    status=HTTPStatus.NOT_FOUND,
                    head_only=head_only,
                )
                return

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
    exports_dir: Path = EXPORTS_DIR,
) -> InsuranceAnalyticsHTTPServer:
    """Instantiate a configured `InsuranceAnalyticsHTTPServer` without blocking."""
    return InsuranceAnalyticsHTTPServer(
        server_address=(host, port),
        db_path=Path(db_path),
        static_dir=Path(static_dir),
        exports_dir=Path(exports_dir),
    )


def run_server(
    host: str = "127.0.0.1",
    port: int = 8795,
    db_path: Path = DUCKDB_PATH,
    static_dir: Path = STATIC_DIR,
    exports_dir: Path = EXPORTS_DIR,
) -> int:
    """Start the analytical HTTP server and block until interrupted."""
    server = create_server(
        host=host,
        port=port,
        db_path=db_path,
        static_dir=static_dir,
        exports_dir=exports_dir,
    )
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
