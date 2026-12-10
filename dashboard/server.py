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

from dashboard.market import get_market
from dashboard.names import NAME_KEYS, clean_display_name
from dashboard.regions import get_regions
from dashboard.segments import get_pension, get_reinsurance
from dashboard.windows import (
    normalize_window,
    opening_period_id,
    window_payload,
    window_spec,
    ytd_combination,
)
from etl.config import DUCKDB_PATH, EXPORTS_DIR, PROJECT_ROOT
from etl.models import ACCUMULATION_RAMOS, ACCUMULATION_RAMOS_SQL

STATIC_DIR = PROJECT_ROOT / "dashboard" / "static"
SUSEP_PANEL_REF_PATH = PROJECT_ROOT / "config" / "susep_painel_inteligencia.json"
PESSOAS_LOB_GROUPS = ("09", "13", "22")
PESSOAS_LOB_GROUPS_SQL = ", ".join(f"'{c}'" for c in PESSOAS_LOB_GROUPS)


def _lob_segment_group(code: str) -> str:
    return "pessoas" if str(code or "").strip() in PESSOAS_LOB_GROUPS else "danos"


def _lob_segment_label(code: str) -> str:
    return "Pessoas (Life)" if _lob_segment_group(code) == "pessoas" else "Danos (P&C)"


def _matches_lob_group(m_code: str, lob_grp: str) -> bool:
    if not lob_grp:
        return True
    if lob_grp == "PESSOAS":
        return m_code in PESSOAS_LOB_GROUPS
    if lob_grp == "DANOS":
        return m_code not in PESSOAS_LOB_GROUPS
    return m_code == lob_grp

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
        return {
            str(k): clean_display_name(v) if k in NAME_KEYS and isinstance(v, str) else sanitize_for_json(v)
            for k, v in value.items()
        }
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


def _signed_pct(
    numerator: float | None,
    denominator: float | None,
    decimals: int = 2,
) -> float | None:
    """Safe signed percentage `(numerator / denominator) * 100` when denominator > 0."""
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return _num((numerator / denominator) * 100.0, decimals=decimals)


def _yoy_pct(current: float | None, prior: float | None, decimals: int = 2) -> float | None:
    """Safe YoY growth percentage `((current - prior) / prior) * 100` when prior > 0."""
    if current is None or prior is None or prior <= 0:
        return None
    return _num(((current - prior) / prior) * 100.0, decimals=decimals)


def _signed_yoy_pct(current: float | None, prior: float | None, decimals: int = 2) -> float | None:
    """Safe YoY % for signed metrics (Contribution Margin, DRE results) using `abs(prior)`."""
    if current is None or prior is None or prior == 0:
        return None
    return _num(((current - prior) / abs(prior)) * 100.0, decimals=decimals)


def _normalize_basis(raw: str | None) -> str:
    return "net" if (raw or "").strip().lower() == "net" else "gross"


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
    upper = cleaned.upper()
    if upper in ("DANOS", "PESSOAS"):
        return upper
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


def _pure_basis_and_bridge(
    basis: str,
    gross_issued: float,
    ceded_prem: float,
    retained_issued: float,
    gross_earned: float,
    ceded_earned_exp: float,
    net_earned: float,
    gross_claims: float,
    ceded_claims_rec: float,
    net_claims: float,
    commission: float,
    gross_other_cap_net: float,
    gross_cm: float,
    reins_impact: float,
    net_cm: float,
) -> dict[str, Any]:
    """Pure Gross vs Reinsurance Bridge vs Net operational metrics (zero cross-basis mixing).

    Custo de aquisição retido: a comissão de resseguro (Quadro 23, cmpid 11324) é rateada por
    ramo no modelo gold e sai da aquisição para dentro da cessão. Pela própria construção do
    modelo, margem retida = prêmio ganho retido - sinistros retidos - aquisição retida - outras,
    então a aquisição retida sai dessa identidade, sem precisar de mais uma coluna nas consultas.
    """
    retention_ratio = _pct(retained_issued, gross_issued)
    net_commission = net_earned - net_claims - gross_other_cap_net - net_cm
    if abs(net_commission - commission) < 0.01:
        net_commission = commission
    reins_commission = commission - net_commission

    gross_lr = _pct(gross_claims, gross_earned)
    gross_comm = _pct(commission, gross_earned)
    gross_other_pct = _signed_pct(gross_other_cap_net, gross_earned)
    gross_comb = _pct(gross_claims + commission + gross_other_cap_net, gross_earned)
    gross_cm_pct = _signed_pct(gross_cm, gross_earned)

    net_lr = _pct(net_claims, net_earned)
    net_comm = _pct(net_commission, net_earned)
    net_other_pct = _signed_pct(gross_other_cap_net, net_earned)
    net_comb = _pct(net_claims + net_commission + gross_other_cap_net, net_earned)
    net_cm_pct = _signed_pct(net_cm, net_earned)

    bridge = {
        "gross_issued_premium": _num(gross_issued) or 0.0,
        "ceded_reinsurance_premium": _num(ceded_prem) or 0.0,
        "retained_issued_premium": _num(retained_issued) or 0.0,
        "retention_ratio_pct": retention_ratio,
        "gross_earned_premium": _num(gross_earned) or 0.0,
        "ceded_earned_reinsurance_expense": _num(ceded_earned_exp) or 0.0,
        "net_earned_premium": _num(net_earned) or 0.0,
        "gross_incurred_claims": _num(gross_claims) or 0.0,
        "ceded_claims_recovered": _num(ceded_claims_rec) or 0.0,
        "net_incurred_claims": _num(net_claims) or 0.0,
        "gross_commission_expense": _num(commission) or 0.0,
        "reinsurance_commission_recovered": _num(reins_commission) or 0.0,
        "net_commission_expense": _num(net_commission) or 0.0,
        "gross_other_cap_net": _num(gross_other_cap_net) or 0.0,
        "gross_contribution_margin": _num(gross_cm) or 0.0,
        "reinsurance_net_impact": _num(reins_impact) or 0.0,
        "net_contribution_margin": _num(net_cm) or 0.0,
        "gross_loss_ratio_pct": gross_lr,
        "net_loss_ratio_pct": net_lr,
        "gross_commercial_ratio_pct": gross_comm,
        "net_commercial_expense_ratio_pct": net_comm,
        "gross_combined_ratio_pct": gross_comb,
        "net_combined_ratio_pct": net_comb,
        "gross_contribution_margin_pct": gross_cm_pct,
        "net_contribution_margin_pct": net_cm_pct,
    }

    is_net = basis == "net"
    active_cm = _num(net_cm if is_net else gross_cm) or 0.0
    active_cm_pct = net_cm_pct if is_net else gross_cm_pct
    active_comm_pct = net_comm if is_net else gross_comm

    return {
        "basis": basis,
        "issued_premium": _num(retained_issued if is_net else gross_issued) or 0.0,
        "earned_premium": _num(net_earned if is_net else gross_earned) or 0.0,
        "incurred_claims": _num(net_claims if is_net else gross_claims) or 0.0,
        "commission_expense": _num(net_commission if is_net else commission) or 0.0,
        "other_expenses": _num(gross_other_cap_net) or 0.0,
        "contribution_margin": active_cm,
        "underwriting_result": active_cm,
        "loss_ratio_pct": net_lr if is_net else gross_lr,
        "commercial_expense_ratio_pct": active_comm_pct,
        "expense_ratio_pct": active_comm_pct,
        "other_expense_ratio_pct": net_other_pct if is_net else gross_other_pct,
        "combined_ratio_pct": net_comb if is_net else gross_comb,
        "contribution_margin_pct": active_cm_pct,
        "technical_margin_pct": active_cm_pct,
        **bridge,
        "reinsurance_bridge": bridge,
    }


def _build_dre_and_roi_fields(
    dre_rec: dict[str, Any] | None,
    prior_dre_rec: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build Individual DRE Ladder + Annualized ROI dictionary for an entity."""
    if not dre_rec:
        empty_ladder = {
            "dre_technical_result": None,
            "dre_technical_result_yoy_pct": None,
            "dre_other_operational_do": None,
            "dre_admin_expenses_da": None,
            "dre_tax_expenses": None,
            "dre_technical_post_da_do_trib": None,
            "dre_financial_result": None,
            "dre_equity_result": None,
            "dre_financial_and_equity_result": None,
            "dre_operating_result": None,
            "dre_lair": None,
            "dre_income_taxes_and_part": None,
            "dre_net_income": None,
            "dre_net_income_yoy_pct": None,
        }
        return {
            **empty_ladder,
            "net_income": None,
            "annualization_factor": None,
            "opening_equity": None,
            "closing_equity": None,
            "equity": None,
            "avg_equity": None,
            "total_assets": None,
            "pla": None,
            "cmr": None,
            "solvency_ratio_pct": None,
            "roi_annualized_pct": None,
            "roa_annualized_pct": None,
            "technical_roi_before_tax_pct": None,
            "financial_roi_before_tax_pct": None,
            "dre_ladder": empty_ladder,
        }

    tech = dre_rec["dre_technical_result"]
    do_val = dre_rec["dre_other_operational_do"]
    da_val = dre_rec["dre_admin_expenses_da"]
    tax_val = dre_rec["dre_tax_expenses"]
    tech_post = dre_rec["dre_technical_post_da_do_trib"]
    fin_val = dre_rec["dre_financial_result"]
    eq_val = dre_rec["dre_equity_result"]
    fin_eq = (
        _num((fin_val or 0.0) + (eq_val or 0.0))
        if (fin_val is not None or eq_val is not None)
        else None
    )
    oper_val = dre_rec["dre_operating_result"]
    lair_val = dre_rec["dre_lair"]
    ir_part = dre_rec["dre_income_taxes_and_part"]
    net_inc = dre_rec["dre_net_income"]

    p_tech = prior_dre_rec["dre_technical_result"] if prior_dre_rec else None
    p_net = prior_dre_rec["dre_net_income"] if prior_dre_rec else None
    tech_yoy = _signed_yoy_pct(tech, p_tech)
    net_yoy = _signed_yoy_pct(net_inc, p_net)

    ladder = {
        "dre_technical_result": tech,
        "dre_technical_result_yoy_pct": tech_yoy,
        "dre_other_operational_do": do_val,
        "dre_admin_expenses_da": da_val,
        "dre_tax_expenses": tax_val,
        "dre_technical_post_da_do_trib": tech_post,
        "dre_financial_result": fin_val,
        "dre_equity_result": eq_val,
        "dre_financial_and_equity_result": fin_eq,
        "dre_operating_result": oper_val,
        "dre_lair": lair_val,
        "dre_income_taxes_and_part": ir_part,
        "dre_net_income": net_inc,
        "dre_net_income_yoy_pct": net_yoy,
    }

    pla = dre_rec["pla"]
    cmr = dre_rec["cmr"]
    return {
        **ladder,
        "net_income": net_inc,
        "annualization_factor": dre_rec["annualization_factor"],
        "opening_equity": dre_rec["opening_equity"],
        "closing_equity": dre_rec["closing_equity"],
        "equity": dre_rec["closing_equity"],
        "avg_equity": dre_rec["avg_equity"],
        "total_assets": dre_rec["total_assets"],
        "pla": pla,
        "cmr": cmr,
        "solvency_ratio_pct": _pct(pla, cmr),
        "roi_annualized_pct": dre_rec["roi_annualized_pct"],
        "roa_annualized_pct": dre_rec["roa_annualized_pct"],
        "technical_roi_before_tax_pct": dre_rec["technical_roi_before_tax_pct"],
        "financial_roi_before_tax_pct": dre_rec["financial_roi_before_tax_pct"],
        "dre_ladder": ladder,
    }


# Flow columns of gold_lob_reference_periods that a window sums from gold_lob_monthly.
_LOB_FLOW_COLUMNS: tuple[str, ...] = (
    "issued_premium",
    "gross_issued_premium",
    "ceded_reinsurance_premium",
    "retained_issued_premium",
    "retained_premiums",
    "gross_earned_premium",
    "ceded_earned_reinsurance_expense",
    "net_earned_premium",
    "gross_incurred_claims",
    "ceded_claims_recovered",
    "net_incurred_claims",
    "gross_commission_expense",
    "gross_other_cap_net",
    "gross_contribution_margin",
    "reinsurance_net_impact",
    "net_contribution_margin",
    "total_revenues",
    "total_expenses",
)

# DRE / Quadro 23 lines (YTD in the source). Everything else in a DRE record is a stock.
_DRE_FLOW_FIELDS: tuple[str, ...] = (
    "dre_technical_result",
    "dre_other_operational_do",
    "dre_admin_expenses_da",
    "dre_tax_expenses",
    "dre_technical_post_da_do_trib",
    "dre_financial_result",
    "dre_equity_result",
    "dre_operating_result",
    "dre_lair",
    "dre_income_taxes_and_part",
    "dre_net_income",
    "q23_seg_issued_premium",
    "q23_seg_earned_premium",
    "q23_seg_claims",
    "q23_seg_acquisition",
    "q23_seg_reinsurance_net",
    "q23_seg_ceded_gross",
    "q23_seg_reins_commission",
)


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
        self._dre_period_cache: dict[str, dict[str, dict[str, Any]]] = {}
        self._fallback_acct_cache: dict[tuple[str, str], dict[str, tuple[float | None, ...]]] = {}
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
                self._dre_period_cache.clear()
                self._fallback_acct_cache.clear()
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
        """Load all 181 reference periods (`DEC_12M`, `JUN_6M`, `YTD_MM`) sorted newest first."""
        self._ensure_fresh_caches()
        with self._cache_lock:
            if self._ref_periods_cache is not None:
                return self._ref_periods_cache

        rows = cur.execute(
            """
            SELECT
                period_id,
                period_type,
                BOOL_OR(is_df_audit_base) AS is_df_audit_base,
                CAST(year AS INTEGER) AS yr,
                ref_month,
                CAST(ref_anomes AS INTEGER) AS ref_anomes,
                MAX(months_included) AS months_included
            FROM gold.gold_lob_reference_periods
            GROUP BY 1, 2, 4, 5, 6
            ORDER BY ref_anomes DESC, period_id DESC
            """
        ).fetchall()

        periods: list[dict[str, Any]] = []
        for r in rows:
            pid = str(r[0])
            ptype = str(r[1])
            is_df_base = bool(r[2])
            yr = int(r[3])
            rmon = str(r[4]).zfill(2)
            ranomes = int(r[5])
            mcnt = int(r[6])
            periods.append(
                {
                    "period_id": pid,
                    "label": _format_period_label(ptype, yr, rmon),
                    "period_type": ptype,
                    "is_df_audit_base": is_df_base,
                    "year": yr,
                    "ref_month": rmon,
                    "ref_anomes": ranomes,
                    "months_included": mcnt,
                    "months_count": mcnt,
                    "is_ytd": ptype != "DEC_12M",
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

    def _get_dre_period_map(
        self,
        cur: duckdb.DuckDBPyConnection,
        period_id: str,
        window: str = "ytd",
    ) -> dict[str, dict[str, Any]]:
        """Load `gold.gold_dre_entity_periods` rows for `period_id` keyed by `coenti`.

        `window` other than ytd turns the YTD figures of Quadro 23 into the month or the
        last 12 months (see dashboard/windows.py). Stocks stay at the reference month.
        """
        win = normalize_window(window)
        if win != "ytd" and len(period_id) == 7 and period_id[4] == "-":
            year, month = int(period_id[:4]), int(period_id[5:])
            combo = ytd_combination(year, month, win)
            if len(combo) > 1:
                return self._get_dre_window_map(cur, year, month, win, combo)
        self._ensure_fresh_caches()
        with self._cache_lock:
            cached = self._dre_period_cache.get(period_id)
            if cached is not None:
                return cached

        rows = cur.execute(
            """
            SELECT
                coenti,
                entity_reporting_type,
                month_num,
                annualization_factor,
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
                avg_equity,
                pla,
                cmr,
                roi_annualized_pct,
                roa_annualized_pct,
                technical_roi_before_tax_pct,
                financial_roi_before_tax_pct
            FROM gold.gold_dre_entity_periods
            WHERE period_id = ?
            """,
            [period_id],
        ).fetchall()

        result: dict[str, dict[str, Any]] = {}
        for r in rows:
            result[str(r[0])] = {
                "coenti": str(r[0]),
                "entity_reporting_type": str(r[1] or ""),
                "month_num": int(r[2]) if r[2] is not None else 12,
                "annualization_factor": _num(r[3], 6),
                "dre_technical_result": _num(r[4]),
                "dre_other_operational_do": _num(r[5]),
                "dre_admin_expenses_da": _num(r[6]),
                "dre_tax_expenses": _num(r[7]),
                "dre_technical_post_da_do_trib": _num(r[8]),
                "dre_financial_result": _num(r[9]),
                "dre_equity_result": _num(r[10]),
                "dre_operating_result": _num(r[11]),
                "dre_lair": _num(r[12]),
                "dre_income_taxes_and_part": _num(r[13]),
                "dre_net_income": _num(r[14]),
                "q23_seg_issued_premium": _num(r[15]),
                "q23_seg_earned_premium": _num(r[16]),
                "q23_seg_claims": _num(r[17]),
                "q23_seg_acquisition": _num(r[18]),
                "q23_seg_reinsurance_net": _num(r[19]),
                "q23_seg_ceded_gross": _num(r[20]),
                "q23_seg_reins_commission": _num(r[21]),
                "total_assets": _num(r[22]),
                "opening_equity": _num(r[23]),
                "closing_equity": _num(r[24]),
                "avg_equity": _num(r[25]),
                "pla": _num(r[26]),
                "cmr": _num(r[27]),
                "roi_annualized_pct": _num(r[28], 2),
                "roa_annualized_pct": _num(r[29], 2),
                "technical_roi_before_tax_pct": _num(r[30], 2),
                "financial_roi_before_tax_pct": _num(r[31], 2),
            }

        with self._cache_lock:
            if len(self._dre_period_cache) >= 48:
                self._dre_period_cache.clear()
            self._dre_period_cache[period_id] = result
        return result

    def _get_dre_window_map(
        self,
        cur: duckdb.DuckDBPyConnection,
        year: int,
        month: int,
        window: str,
        combo: list[tuple[str, float]],
    ) -> dict[str, dict[str, Any]]:
        """DRE of the month or last 12 months, built from YTD rows (flows) and the reference month (stocks)."""
        key = f"{year:04d}-{month:02d}@{window}"
        self._ensure_fresh_caches()
        with self._cache_lock:
            cached = self._dre_period_cache.get(key)
            if cached is not None:
                return cached

        parts = [(self._get_dre_period_map(cur, pid), sign) for pid, sign in combo]
        base = parts[0][0]
        opening = self._get_dre_period_map(cur, opening_period_id(year, month, window))
        ann = 12.0 if window == "month" else 1.0
        months = 1 if window == "month" else 12

        def _signed(num: float | None, den: float | None) -> float | None:
            if num is None or den is None or den <= 0:
                return None
            return _num(num / den * 100.0, 2)

        result: dict[str, dict[str, Any]] = {}
        for coenti, rec in base.items():
            out = dict(rec)
            for f in _DRE_FLOW_FIELDS:
                if rec.get(f) is None:
                    continue
                total = 0.0
                for mp, sign in parts:
                    other = mp.get(coenti)
                    if other is not None and other.get(f) is not None:
                        total += sign * float(other[f])
                out[f] = _num(total)
            open_rec = opening.get(coenti)
            open_eq = open_rec.get("closing_equity") if open_rec else None
            close_eq = rec.get("closing_equity")
            out["opening_equity"] = open_eq
            if open_eq is not None and close_eq is not None:
                out["avg_equity"] = _num((open_eq + close_eq) / 2.0)
            else:
                out["avg_equity"] = close_eq
            out["month_num"] = months
            out["annualization_factor"] = _num(ann, 6)
            net = out.get("dre_net_income")
            tech_post = out.get("dre_technical_post_da_do_trib")
            fin_eq = None
            if out.get("dre_financial_result") is not None or out.get("dre_equity_result") is not None:
                fin_eq = float(out.get("dre_financial_result") or 0.0) + float(out.get("dre_equity_result") or 0.0)
            avg_eq = out["avg_equity"]
            out["roi_annualized_pct"] = _signed(None if net is None else net * ann, avg_eq)
            out["roa_annualized_pct"] = _signed(None if net is None else net * ann, out.get("total_assets"))
            out["technical_roi_before_tax_pct"] = _signed(
                None if tech_post is None else tech_post * ann, avg_eq
            )
            out["financial_roi_before_tax_pct"] = _signed(None if fin_eq is None else fin_eq * ann, avg_eq)
            result[coenti] = out

        with self._cache_lock:
            if len(self._dre_period_cache) >= 48:
                self._dre_period_cache.clear()
            self._dre_period_cache[key] = result
        return result

    def _lob_source(self, spec: dict[str, Any], prior: bool = False) -> str:
        """FROM target holding one row per company and line for the window of `spec`.

        YTD (and 12 months ending in December) reads the precomputed gold table. The month
        and the last 12 months sum `gold.gold_lob_monthly` over the window. Both answer
        `WHERE period_id = ?` with the reference period id.
        """
        if spec["same_as_ytd"]:
            return "gold.gold_lob_reference_periods"
        start = int(spec["prior_start_anomes" if prior else "start_anomes"])
        end = int(spec["prior_end_anomes" if prior else "end_anomes"])
        pid = spec["prior_period_id" if prior else "period_id"]
        sums = ",\n                ".join(f"SUM({c}) AS {c}" for c in _LOB_FLOW_COLUMNS)
        return f"""(
            SELECT
                '{pid}' AS period_id,
                coenti,
                coramo,
                line_of_business_name,
                lob_group_code,
                lob_group_name,
                {sums},
                CASE
                    WHEN SUM(SUM(gross_issued_premium)) OVER (PARTITION BY coramo) > 0
                    THEN SUM(gross_issued_premium) / SUM(SUM(gross_issued_premium)) OVER (PARTITION BY coramo) * 100.0
                END AS market_share_lob_pct,
                CASE
                    WHEN SUM(SUM(retained_issued_premium)) OVER (PARTITION BY coramo) > 0
                    THEN SUM(retained_issued_premium) / SUM(SUM(retained_issued_premium)) OVER (PARTITION BY coramo) * 100.0
                END AS net_market_share_lob_pct
            FROM gold.gold_lob_monthly
            WHERE reference_month BETWEEN '{start:06d}' AND '{end:06d}'
            GROUP BY coenti, coramo, line_of_business_name, lob_group_code, lob_group_name
        )"""

    def _get_fallback_bs_solv_map(
        self,
        cur: duckdb.DuckDBPyConnection,
        year_str: str,
        end_anomes_str: str,
    ) -> dict[str, tuple[float | None, float | None, float | None, float | None]]:
        """Fallback BS/Solvency map when an entity did not file in exact `period_id`."""
        self._ensure_fresh_caches()
        key = (year_str, end_anomes_str)
        with self._cache_lock:
            hit = self._fallback_acct_cache.get(key)
            if hit is not None:
                return hit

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
        solv_map = {str(r[0]): (_num(r[1]), _num(r[2])) for r in solv_rows}
        combined = {
            c: (*bs_map.get(c, (None, None)), *solv_map.get(c, (None, None)))
            for c in (set(bs_map) | set(solv_map))
        }
        with self._cache_lock:
            if len(self._fallback_acct_cache) >= 32:
                self._fallback_acct_cache.clear()
            self._fallback_acct_cache[key] = combined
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
                        SUM(gross_issued_premium) AS prem
                    FROM gold.gold_lob_reference_periods
                    WHERE period_id = ?
                      AND lob_group_code IS NOT NULL
                    GROUP BY 1
                ),
                -- Macro-ramos sem prêmio emitido nos últimos 3 anos ficam fora do filtro: os zerados em
                -- todas as data-bases (ex.: Saúde) e os de run-off só com resíduos antigos (04 Cascos e
                -- 08 Crédito, zerados desde 2022). Decisão do Saviolli em 05/12/2026.
                prem_any AS (
                    -- Só prêmio positivo conta: estorno de run-off (08 Crédito, -R$ 118 mil em 2025) não mantém o macro-ramo.
                    SELECT code, MAX(prem) AS max_abs_prem
                    FROM (
                        SELECT period_id, lob_group_code AS code, SUM(gross_issued_premium) AS prem
                        FROM gold.gold_lob_reference_periods
                        WHERE lob_group_code IS NOT NULL
                          AND CAST(LEFT(period_id, 4) AS INTEGER) >= (
                              SELECT MAX(CAST(LEFT(period_id, 4) AS INTEGER)) - 3
                              FROM gold.gold_lob_reference_periods
                          )
                        GROUP BY 1, 2
                    )
                    GROUP BY 1
                )
                SELECT c.code, c.name
                FROM catalog_macros c
                LEFT JOIN prem_ref p ON c.code = p.code
                JOIN prem_any a ON c.code = a.code
                WHERE a.max_abs_prem >= 0.5
                ORDER BY COALESCE(p.prem, -1e18) DESC, c.code ASC
                """,
                [default_period],
            ).fetchall()
            macro_lobs = [
                {
                    "code": str(r[0]),
                    "name": str(r[1]),
                    "segment_group": _lob_segment_group(str(r[0])),
                    "segment_group_label": _lob_segment_label(str(r[0])),
                }
                for r in macro_rows
            ]

            active_macro_codes = {m["code"] for m in macro_lobs}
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
            # Ramos com prêmio emitido zero em todas as data-bases também saem do filtro. Isso tira
            # os ramos de acumulação (VGBL e afins), cujo prêmio não entra no mercado de seguros.
            ramo_prem_rows = cur.execute(
                """
                SELECT coramo, MAX(ABS(prem)) AS max_abs_prem
                FROM (
                    SELECT period_id, coramo, SUM(gross_issued_premium) AS prem
                    FROM gold.gold_lob_reference_periods
                    WHERE coramo IS NOT NULL
                    GROUP BY 1, 2
                )
                GROUP BY 1
                """
            ).fetchall()
            # Ramos de acumulação (VGBL e afins) nunca aparecem no filtro: não fazem parte do
            # mercado de seguros, mesmo com resíduos de premio_emitido2 depois de 2013.
            active_ramo_codes = {
                str(r[0])
                for r in ramo_prem_rows
                if float(r[1] or 0.0) >= 0.5 and str(r[0]) not in ACCUMULATION_RAMOS
            }
            ramo_rows = [
                r
                for r in ramo_rows
                if str(r[2] or "") in active_macro_codes and str(r[0]) in active_ramo_codes
            ]
            ramos = [
                {
                    "coramo": str(r[0]),
                    "name": str(r[1]),
                    "lob_group_code": str(r[2] or "00"),
                    "lob_group_name": str(r[3] or "00 - Outros"),
                }
                for r in ramo_rows
            ]

            ent_list_rows = cur.execute(
                f"""
                WITH p25 AS (
                    SELECT coenti, SUM(gross_issued_premium) AS prem
                    FROM gold.gold_lob_reference_periods
                    WHERE period_id = ?
                    GROUP BY 1
                ),
                -- Escopo: mercado de seguros de danos e pessoas (o mesmo do Painel de Inteligência da
                -- SUSEP). Só entram companhias com prêmio no SES em alguma data-base. EAPCs,
                -- capitalização e resseguradores sem operação de seguros ficam fora.
                -- Prêmio de seguros exclui VGBL e afins, então uma companhia só de acumulação fica fora.
                ses_any AS (
                    SELECT coenti
                    FROM (
                        SELECT period_id, coenti, SUM(gross_issued_premium) AS prem
                        FROM gold.gold_lob_reference_periods
                        WHERE COALESCE(coramo, '') NOT IN ({ACCUMULATION_RAMOS_SQL})
                        GROUP BY 1, 2
                    )
                    GROUP BY 1
                    HAVING MAX(ABS(prem)) >= 0.5
                )
                SELECT
                    g.coenti,
                    g.entity_name,
                    g.resolved_group_name,
                    COALESCE(p.prem, 0.0) AS prem
                FROM main.dim_economic_groups g
                JOIN ses_any s ON g.coenti = s.coenti
                LEFT JOIN p25 p ON g.coenti = p.coenti
                ORDER BY COALESCE(p.prem, 0.0) DESC, g.entity_name ASC
                """,
                [default_period],
            ).fetchall()
            entities = [
                {
                    "coenti": str(r[0]),
                    "entity_name": str(r[1]),
                    "group_name": str(r[2] or r[1]),
                    "issued_premium_ref": _num(r[3]) or 0.0,
                }
                for r in ent_list_rows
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
                "entities": entities,
                "warehouse_stats": {
                    "total_bronze_tables": total_bronze_tables,
                    "latest_balance_anomes": latest_balance_anomes,
                    "accounting_balanced_pct": accounting_balanced_pct,
                    "total_balance_checks": total_balance_checks,
                    "entities_mapped": entities_mapped,
                    "reference_periods_count": len(reference_periods),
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
        window: str = "ytd",
    ) -> dict[str, Any]:
        mode = "as_reported" if group_mode == "as_reported" else "curated"
        win = normalize_window(window)
        basis_mode = _normalize_basis(basis)
        is_net = basis_mode == "net"
        lob_grp = _normalize_lob_group(lob_group)
        coramo_norm = coramo.strip()
        dre_scope_applicable = not lob_grp and not coramo_norm

        cur = self.cursor()
        try:
            pinfo = self._resolve_period(cur, period=period, year=year)
            period_id: str = pinfo["period_id"]
            period_type: str = pinfo["period_type"]
            period_label: str = pinfo["label"]
            is_df_audit_base: bool = bool(pinfo["is_df_audit_base"])
            p_year: int = pinfo["year"]
            ref_month: str = pinfo["ref_month"]
            ref_anomes: int = pinfo["ref_anomes"]
            ref_anomes_str = str(ref_anomes)
            year_str = str(p_year)
            prior_year_str = str(p_year - 1)
            is_ytd: bool = bool(pinfo["is_ytd"])
            spec = window_spec(pinfo, win)
            months_count: int = (
                int(pinfo["months_included"]) if win == "ytd" else int(spec["months"])
            )
            ann_factor = float(spec["annualization_factor"])
            lob_src = self._lob_source(spec)

            trend_min_month = f"{p_year - 3:04d}{ref_month}"

            lob_clauses: list[str] = []
            lob_params: list[Any] = []
            if lob_grp == "PESSOAS":
                lob_clauses.append(f"COALESCE(lob_group_code, '00') IN ({PESSOAS_LOB_GROUPS_SQL})")
            elif lob_grp == "DANOS":
                lob_clauses.append(
                    f"COALESCE(lob_group_code, '00') NOT IN ({PESSOAS_LOB_GROUPS_SQL})"
                )
            elif lob_grp:
                lob_clauses.append("COALESCE(lob_group_code, '00') = ?")
                lob_params.append(lob_grp)
            if coramo_norm:
                lob_clauses.append("TRIM(coramo) = ?")
                lob_params.append(coramo_norm)
            lob_where_sql = (" AND " + " AND ".join(lob_clauses)) if lob_clauses else ""

            prem_col = "retained_issued_premium" if is_net else "gross_issued_premium"
            cm_col = "net_contribution_margin" if is_net else "gross_contribution_margin"

            # Apples-to-apples prior period comparison (pure Gross vs Gross, or pure Net vs Net)
            prior_period_id = f"{prior_year_str}-{ref_month}"
            all_period_ids = {p["period_id"] for p in self._get_reference_periods(cur)}
            if spec["same_as_ytd"] and prior_period_id in all_period_ids:
                prior_rows = cur.execute(
                    f"""
                    SELECT
                        coenti,
                        COALESCE(lob_group_code, '00') AS lob_group_code,
                        TRIM(coramo) AS coramo,
                        {prem_col} AS basis_premium,
                        {cm_col} AS basis_cm
                    FROM gold.gold_lob_reference_periods
                    WHERE period_id = ?
                    """,
                    [prior_period_id],
                ).fetchall()
                yoy_label = f"{period_id} vs {prior_period_id}"
            else:
                prior_start_anomes = f"{int(spec['prior_start_anomes']):06d}"
                prior_end_anomes = f"{int(spec['prior_end_anomes']):06d}"
                prior_rows = cur.execute(
                    f"""
                    SELECT
                        coenti,
                        COALESCE(lob_group_code, '00') AS lob_group_code,
                        TRIM(coramo) AS coramo,
                        SUM({prem_col}) AS basis_premium,
                        SUM({cm_col}) AS basis_cm
                    FROM gold.gold_lob_monthly
                    WHERE reference_month >= ? AND reference_month <= ?
                    GROUP BY 1, 2, 3
                    """,
                    [prior_start_anomes, prior_end_anomes],
                ).fetchall()
                if spec["same_as_ytd"]:
                    yoy_label = (
                        f"{year_str}01-{ref_anomes_str} vs {prior_year_str}01-{prior_end_anomes}"
                    )
                else:
                    yoy_label = f"{spec['label']} vs {spec['prior_label']}"

            prior_macro_issued: dict[str, float] = {}
            prior_macro_cm: dict[str, float] = {}
            prior_seg_issued: dict[str, float] = {"danos": 0.0, "pessoas": 0.0}
            prior_seg_cm: dict[str, float] = {"danos": 0.0, "pessoas": 0.0}
            has_prior_rows = bool(prior_rows)
            prior_ramo_issued: dict[str, float] = {}
            prior_ramo_cm: dict[str, float] = {}
            prior_entity_issued: dict[str, float] = {}
            prior_entity_cm: dict[str, float] = {}
            for pr in prior_rows:
                p_coenti = str(pr[0])
                p_mcode = str(pr[1])
                p_coramo = str(pr[2])
                p_iss = float(pr[3] or 0.0)
                p_cm = float(pr[4] or 0.0)
                p_seg = _lob_segment_group(p_mcode)
                prior_seg_issued[p_seg] += p_iss
                prior_seg_cm[p_seg] += p_cm
                prior_macro_issued[p_mcode] = prior_macro_issued.get(p_mcode, 0.0) + p_iss
                prior_macro_cm[p_mcode] = prior_macro_cm.get(p_mcode, 0.0) + p_cm
                prior_ramo_issued[p_coramo] = prior_ramo_issued.get(p_coramo, 0.0) + p_iss
                prior_ramo_cm[p_coramo] = prior_ramo_cm.get(p_coramo, 0.0) + p_cm
                if _matches_lob_group(p_mcode, lob_grp) and (
                    not coramo_norm or p_coramo == coramo_norm
                ):
                    prior_entity_issued[p_coenti] = prior_entity_issued.get(p_coenti, 0.0) + p_iss
                    prior_entity_cm[p_coenti] = prior_entity_cm.get(p_coenti, 0.0) + p_cm

            prior_market_issued = sum(prior_entity_issued.values()) if prior_entity_issued else None
            prior_market_cm = sum(prior_entity_cm.values()) if prior_entity_cm else None

            # Monthly trend: last 36 months ending <= ref_anomes_str
            trend_rows = cur.execute(
                f"""
                WITH recent AS (
                    SELECT
                        CAST(reference_month AS INTEGER) AS anomes,
                        SUM(gross_issued_premium) AS gross_issued,
                        SUM(ceded_reinsurance_premium) AS ceded_prem,
                        SUM(retained_issued_premium) AS retained_issued,
                        SUM(gross_earned_premium) AS gross_earned,
                        SUM(ceded_earned_reinsurance_expense) AS ceded_earned_exp,
                        SUM(net_earned_premium) AS net_earned,
                        SUM(gross_incurred_claims) AS gross_claims,
                        SUM(ceded_claims_recovered) AS ceded_claims_rec,
                        SUM(net_incurred_claims) AS net_claims,
                        SUM(gross_commission_expense) AS commission,
                        SUM(gross_other_cap_net) AS gross_other_cap_net,
                        SUM(gross_contribution_margin) AS gross_cm,
                        SUM(reinsurance_net_impact) AS reins_impact,
                        SUM(net_contribution_margin) AS net_cm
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
                bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=float(r[1] or 0.0),
                    ceded_prem=float(r[2] or 0.0),
                    retained_issued=float(r[3] or 0.0),
                    gross_earned=float(r[4] or 0.0),
                    ceded_earned_exp=float(r[5] or 0.0),
                    net_earned=float(r[6] or 0.0),
                    gross_claims=float(r[7] or 0.0),
                    ceded_claims_rec=float(r[8] or 0.0),
                    net_claims=float(r[9] or 0.0),
                    commission=float(r[10] or 0.0),
                    gross_other_cap_net=float(r[11] or 0.0),
                    gross_cm=float(r[12] or 0.0),
                    reins_impact=float(r[13] or 0.0),
                    net_cm=float(r[14] or 0.0),
                )
                monthly_trend.append({"anomes": int(r[0]), **bm})

            # Macro-LoB breakdown across all Macro-LoBs for `period_id`
            macro_rows = cur.execute(
                f"""
                SELECT
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    COUNT(DISTINCT coenti) AS entity_count,
                    SUM(gross_issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(gross_earned_premium) AS gross_earned,
                    SUM(ceded_earned_reinsurance_expense) AS ceded_earned_exp,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(gross_incurred_claims) AS gross_claims,
                    SUM(ceded_claims_recovered) AS ceded_claims_rec,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(gross_commission_expense) AS commission,
                    SUM(gross_other_cap_net) AS gross_other_cap_net,
                    SUM(gross_contribution_margin) AS gross_cm,
                    SUM(reinsurance_net_impact) AS reins_impact,
                    SUM(net_contribution_margin) AS net_cm,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(total_expenses) AS total_expenses
                FROM {lob_src}
                WHERE period_id = ?
                GROUP BY 1, 2
                ORDER BY SUM({prem_col}) DESC
                """,
                [period_id],
            ).fetchall()

            unfiltered_period_issued = sum(
                float((r[5] if is_net else r[3]) or 0.0) for r in macro_rows
            )

            seg_ent_rows = cur.execute(
                f"""
                SELECT
                    CASE
                        WHEN COALESCE(lob_group_code, '00') IN ({PESSOAS_LOB_GROUPS_SQL})
                        THEN 'pessoas'
                        ELSE 'danos'
                    END AS seg,
                    COUNT(DISTINCT coenti) AS entity_count
                FROM {lob_src}
                WHERE period_id = ?
                GROUP BY 1
                """,
                [period_id],
            ).fetchall()
            seg_ent_counts: dict[str, int] = {"danos": 0, "pessoas": 0}
            for sr in seg_ent_rows:
                seg_ent_counts[str(sr[0])] = int(sr[1] or 0)

            seg_raw_sums: dict[str, list[float]] = {
                "danos": [0.0] * 17,
                "pessoas": [0.0] * 17,
            }
            for r in macro_rows:
                s_key = _lob_segment_group(str(r[0]))
                acc_list = seg_raw_sums[s_key]
                for idx_c in range(17):
                    acc_list[idx_c] += float(r[idx_c + 3] or 0.0)

            segment_subtotals: dict[str, dict[str, Any]] = {}
            for s_key, s_code, s_label, s_sub_label in (
                ("danos", "DANOS", "Danos (P&C)", "Subtotal Danos (P&C)"),
                ("pessoas", "PESSOAS", "Pessoas (Life)", "Subtotal Pessoas (Life)"),
            ):
                vals = seg_raw_sums[s_key]
                s_gross_iss = vals[0]
                s_ret_iss = vals[2]
                s_basis_iss = s_ret_iss if is_net else s_gross_iss
                s_gross_cm = vals[11]
                s_net_cm = vals[13]
                s_basis_cm = s_net_cm if is_net else s_gross_cm
                s_prior_iss = prior_seg_issued[s_key] if has_prior_rows else None
                s_prior_cm = prior_seg_cm[s_key] if has_prior_rows else None
                s_cm_yoy = _signed_yoy_pct(s_basis_cm, s_prior_cm)
                s_bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=s_gross_iss,
                    ceded_prem=vals[1],
                    retained_issued=s_ret_iss,
                    gross_earned=vals[3],
                    ceded_earned_exp=vals[4],
                    net_earned=vals[5],
                    gross_claims=vals[6],
                    ceded_claims_rec=vals[7],
                    net_claims=vals[8],
                    commission=vals[9],
                    gross_other_cap_net=vals[10],
                    gross_cm=s_gross_cm,
                    reins_impact=vals[12],
                    net_cm=s_net_cm,
                )
                segment_subtotals[s_key] = {
                    "segment_group": s_key,
                    "segment_group_label": s_label,
                    "lob_group_code": s_code,
                    "lob_group_name": s_sub_label,
                    "entity_count": seg_ent_counts[s_key],
                    "yoy_growth_pct": _yoy_pct(s_basis_iss, s_prior_iss),
                    "contribution_margin_yoy_pct": s_cm_yoy,
                    "underwriting_result_yoy_pct": s_cm_yoy,
                    "market_share_pct": _pct(s_basis_iss, unfiltered_period_issued, decimals=2),
                    "retained_premiums": _num(vals[14]) or 0.0,
                    "total_revenues": _num(vals[15]) or 0.0,
                    "total_expenses": _num(vals[16]) or 0.0,
                    **s_bm,
                }

            is_segment_cut = lob_grp in ("DANOS", "PESSOAS")
            visible_macro_rows = (
                [r for r in macro_rows if _matches_lob_group(str(r[0]), lob_grp)]
                if is_segment_cut
                else macro_rows
            )
            macro_share_denom = (
                sum(float((r[5] if is_net else r[3]) or 0.0) for r in visible_macro_rows)
                if is_segment_cut
                else unfiltered_period_issued
            )

            by_macro_lob: list[dict[str, Any]] = []
            for r in visible_macro_rows:
                m_code = str(r[0])
                m_seg = _lob_segment_group(m_code)
                gross_iss = float(r[3] or 0.0)
                ret_iss = float(r[5] or 0.0)
                basis_iss = ret_iss if is_net else gross_iss
                gross_cm = float(r[14] or 0.0)
                net_cm = float(r[16] or 0.0)
                basis_cm = net_cm if is_net else gross_cm
                cm_yoy = _signed_yoy_pct(basis_cm, prior_macro_cm.get(m_code))
                bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=gross_iss,
                    ceded_prem=float(r[4] or 0.0),
                    retained_issued=ret_iss,
                    gross_earned=float(r[6] or 0.0),
                    ceded_earned_exp=float(r[7] or 0.0),
                    net_earned=float(r[8] or 0.0),
                    gross_claims=float(r[9] or 0.0),
                    ceded_claims_rec=float(r[10] or 0.0),
                    net_claims=float(r[11] or 0.0),
                    commission=float(r[12] or 0.0),
                    gross_other_cap_net=float(r[13] or 0.0),
                    gross_cm=gross_cm,
                    reins_impact=float(r[15] or 0.0),
                    net_cm=net_cm,
                )
                by_macro_lob.append(
                    {
                        "lob_group_code": m_code,
                        "lob_group_name": str(r[1]),
                        "segment_group": m_seg,
                        "segment_group_label": _lob_segment_label(m_code),
                        "entity_count": int(r[2]),
                        "yoy_growth_pct": _yoy_pct(basis_iss, prior_macro_issued.get(m_code)),
                        "contribution_margin_yoy_pct": cm_yoy,
                        "underwriting_result_yoy_pct": cm_yoy,
                        "market_share_pct": _pct(basis_iss, macro_share_denom, decimals=2),
                        "full_market_share_pct": _pct(
                            basis_iss, unfiltered_period_issued, decimals=2
                        ),
                        "retained_premiums": _num(r[17]) or 0.0,
                        "total_revenues": _num(r[18]) or 0.0,
                        "total_expenses": _num(r[19]) or 0.0,
                        **bm,
                    }
                )

            # Granular Ramo breakdown
            ramo_rows = cur.execute(
                f"""
                SELECT
                    TRIM(coramo) AS coramo,
                    COALESCE(line_of_business_name, TRIM(coramo) || ' - Ramo') AS ramo_name,
                    COALESCE(lob_group_code, '00') AS lob_group_code,
                    COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                    COUNT(DISTINCT coenti) AS entity_count,
                    SUM(gross_issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(gross_earned_premium) AS gross_earned,
                    SUM(ceded_earned_reinsurance_expense) AS ceded_earned_exp,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(gross_incurred_claims) AS gross_claims,
                    SUM(ceded_claims_recovered) AS ceded_claims_rec,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(gross_commission_expense) AS commission,
                    SUM(gross_other_cap_net) AS gross_other_cap_net,
                    SUM(gross_contribution_margin) AS gross_cm,
                    SUM(reinsurance_net_impact) AS reins_impact,
                    SUM(net_contribution_margin) AS net_cm,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(total_expenses) AS total_expenses
                FROM {lob_src}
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
                ret_iss = float(r[7] or 0.0)
                basis_iss = ret_iss if is_net else gross_iss
                gross_cm = float(r[16] or 0.0)
                net_cm = float(r[18] or 0.0)
                basis_cm = net_cm if is_net else gross_cm
                cm_yoy = _signed_yoy_pct(basis_cm, prior_ramo_cm.get(c_code))
                bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=gross_iss,
                    ceded_prem=float(r[6] or 0.0),
                    retained_issued=ret_iss,
                    gross_earned=float(r[8] or 0.0),
                    ceded_earned_exp=float(r[9] or 0.0),
                    net_earned=float(r[10] or 0.0),
                    gross_claims=float(r[11] or 0.0),
                    ceded_claims_rec=float(r[12] or 0.0),
                    net_claims=float(r[13] or 0.0),
                    commission=float(r[14] or 0.0),
                    gross_other_cap_net=float(r[15] or 0.0),
                    gross_cm=gross_cm,
                    reins_impact=float(r[17] or 0.0),
                    net_cm=net_cm,
                )
                by_ramo.append(
                    {
                        "coramo": c_code,
                        "ramo_name": str(r[1]),
                        "lob_group_code": str(r[2]),
                        "lob_group_name": str(r[3]),
                        "entity_count": int(r[4]),
                        "yoy_growth_pct": _yoy_pct(basis_iss, prior_ramo_issued.get(c_code)),
                        "contribution_margin_yoy_pct": cm_yoy,
                        "underwriting_result_yoy_pct": cm_yoy,
                        "market_share_pct": _pct(basis_iss, filtered_ramo_total_issued, decimals=2),
                        "retained_premiums": _num(r[19]) or 0.0,
                        "total_revenues": _num(r[20]) or 0.0,
                        "total_expenses": _num(r[21]) or 0.0,
                        **bm,
                    }
                )

            # Entity-level LoB operational totals joined with Individual DRE & ROI
            ent_lob_rows = cur.execute(
                f"""
                SELECT
                    coenti,
                    SUM(gross_issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(gross_earned_premium) AS gross_earned,
                    SUM(ceded_earned_reinsurance_expense) AS ceded_earned_exp,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(gross_incurred_claims) AS gross_claims,
                    SUM(ceded_claims_recovered) AS ceded_claims_rec,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(gross_commission_expense) AS commission,
                    SUM(gross_other_cap_net) AS gross_other_cap_net,
                    SUM(gross_contribution_margin) AS gross_cm,
                    SUM(reinsurance_net_impact) AS reins_impact,
                    SUM(net_contribution_margin) AS net_cm,
                    SUM(retained_premiums) AS retained_premiums,
                    SUM(total_revenues) AS total_revenues,
                    SUM(total_expenses) AS total_expenses
                FROM {lob_src}
                WHERE period_id = ? {lob_where_sql}
                GROUP BY 1
                ORDER BY SUM({prem_col}) DESC, coenti ASC
                """,
                [period_id, *lob_params],
            ).fetchall()

            dim_map = self._get_entity_dim_map(cur)
            dre_map = self._get_dre_period_map(cur, period_id, win)
            prior_dre_map = self._get_dre_period_map(cur, prior_period_id, win)
            fallback_acct_map = self._get_fallback_bs_solv_map(cur, year_str, ref_anomes_str)

            total_basis_issued = sum(float((r[3] if is_net else r[1]) or 0.0) for r in ent_lob_rows)
            ranking_entities: list[dict[str, Any]] = []
            group_buckets: dict[str, dict[str, Any]] = {}

            cum_share = 0.0
            hhi_entities_sum = 0.0
            active_coentis: set[str] = set()

            tot_gross_issued = 0.0
            tot_ceded_prem = 0.0
            tot_retained_issued = 0.0
            tot_gross_earned = 0.0
            tot_ceded_earned_exp = 0.0
            tot_net_earned = 0.0
            tot_gross_claims = 0.0
            tot_ceded_claims_rec = 0.0
            tot_net_claims = 0.0
            tot_comm = 0.0
            tot_gross_other_cap = 0.0
            tot_gross_cm = 0.0
            tot_reins_impact = 0.0
            tot_net_cm = 0.0
            tot_retained_legacy = 0.0
            tot_revenues = 0.0
            tot_expenses = 0.0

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
                ceded_earned_raw = float(lr[5] or 0.0)
                net_earned_raw = float(lr[6] or 0.0)
                gross_claims_raw = float(lr[7] or 0.0)
                ceded_claims_raw = float(lr[8] or 0.0)
                net_claims_raw = float(lr[9] or 0.0)
                comm_raw = float(lr[10] or 0.0)
                other_cap_raw = float(lr[11] or 0.0)
                gross_cm_raw = float(lr[12] or 0.0)
                reins_imp_raw = float(lr[13] or 0.0)
                net_cm_raw = float(lr[14] or 0.0)
                ret_legacy_raw = float(lr[15] or 0.0)
                rev_raw = float(lr[16] or 0.0)
                exp_raw = float(lr[17] or 0.0)

                basis_iss_raw = ret_iss_raw if is_net else gross_iss_raw
                basis_cm_raw = net_cm_raw if is_net else gross_cm_raw

                tot_gross_issued += gross_iss_raw
                tot_ceded_prem += ceded_raw
                tot_retained_issued += ret_iss_raw
                tot_gross_earned += gross_earned_raw
                tot_ceded_earned_exp += ceded_earned_raw
                tot_net_earned += net_earned_raw
                tot_gross_claims += gross_claims_raw
                tot_ceded_claims_rec += ceded_claims_raw
                tot_net_claims += net_claims_raw
                tot_comm += comm_raw
                tot_gross_other_cap += other_cap_raw
                tot_gross_cm += gross_cm_raw
                tot_reins_impact += reins_imp_raw
                tot_net_cm += net_cm_raw
                tot_retained_legacy += ret_legacy_raw
                tot_revenues += rev_raw
                tot_expenses += exp_raw

                dre_rec = dre_map.get(coenti)
                prior_dre_rec = prior_dre_map.get(coenti)
                dre_fields = _build_dre_and_roi_fields(dre_rec, prior_dre_rec)

                if dre_rec is None and coenti in fallback_acct_map:
                    fb_assets, fb_eq, fb_pla, fb_cmr = fallback_acct_map[coenti]
                    dre_fields["total_assets"] = fb_assets
                    dre_fields["closing_equity"] = fb_eq
                    dre_fields["equity"] = fb_eq
                    dre_fields["avg_equity"] = fb_eq
                    dre_fields["pla"] = fb_pla
                    dre_fields["cmr"] = fb_cmr
                    dre_fields["solvency_ratio_pct"] = _pct(fb_pla, fb_cmr)

                share_exact = (
                    (basis_iss_raw / total_basis_issued) * 100.0 if total_basis_issued > 0 else 0.0
                )
                if share_exact > 0:
                    hhi_entities_sum += share_exact * share_exact
                cum_share += share_exact

                prior_ent_issued = prior_entity_issued.get(coenti)
                prior_ent_cm = prior_entity_cm.get(coenti)
                ent_cm_yoy = _signed_yoy_pct(basis_cm_raw, prior_ent_cm)

                ent_bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=gross_iss_raw,
                    ceded_prem=ceded_raw,
                    retained_issued=ret_iss_raw,
                    gross_earned=gross_earned_raw,
                    ceded_earned_exp=ceded_earned_raw,
                    net_earned=net_earned_raw,
                    gross_claims=gross_claims_raw,
                    ceded_claims_rec=ceded_claims_raw,
                    net_claims=net_claims_raw,
                    commission=comm_raw,
                    gross_other_cap_net=other_cap_raw,
                    gross_cm=gross_cm_raw,
                    reins_impact=reins_imp_raw,
                    net_cm=net_cm_raw,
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
                        "contribution_margin_yoy_pct": ent_cm_yoy,
                        "underwriting_result_yoy_pct": ent_cm_yoy,
                        "market_share_pct": _num(share_exact, 2)
                        if total_basis_issued > 0
                        else None,
                        "cumulative_share_pct": _num(min(cum_share, 100.0), 2)
                        if total_basis_issued > 0
                        else None,
                        "retained_premiums": _num(ret_legacy_raw) or 0.0,
                        "total_revenues": _num(rev_raw) or 0.0,
                        "total_expenses": _num(exp_raw) or 0.0,
                        "dre_scope_applicable": dre_scope_applicable,
                        **ent_bm,
                        **dre_fields,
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
                        "prior_cm": 0.0,
                        "has_prior_cm": False,
                        "gross_earned": 0.0,
                        "ceded_earned_exp": 0.0,
                        "net_earned": 0.0,
                        "gross_claims": 0.0,
                        "ceded_claims_rec": 0.0,
                        "net_claims": 0.0,
                        "commission_expense": 0.0,
                        "gross_other_cap_net": 0.0,
                        "gross_cm": 0.0,
                        "reins_impact": 0.0,
                        "net_cm": 0.0,
                        "retained_premiums": 0.0,
                        "total_revenues": 0.0,
                        "total_expenses": 0.0,
                        "dre_technical_result": 0.0,
                        "prior_dre_tech": 0.0,
                        "has_prior_dre_tech": False,
                        "dre_other_operational_do": 0.0,
                        "dre_admin_expenses_da": 0.0,
                        "dre_tax_expenses": 0.0,
                        "dre_technical_post_da_do_trib": 0.0,
                        "dre_financial_result": 0.0,
                        "dre_equity_result": 0.0,
                        "dre_operating_result": 0.0,
                        "dre_lair": 0.0,
                        "dre_income_taxes_and_part": 0.0,
                        "dre_net_income": 0.0,
                        "prior_dre_net": 0.0,
                        "has_prior_dre_net": False,
                        "has_dre": False,
                        "total_assets": 0.0,
                        "has_assets": False,
                        "opening_equity": 0.0,
                        "closing_equity": 0.0,
                        "avg_equity": 0.0,
                        "has_equity": False,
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
                if prior_ent_cm is not None:
                    gb["prior_cm"] += prior_ent_cm
                    gb["has_prior_cm"] = True
                gb["gross_earned"] += gross_earned_raw
                gb["ceded_earned_exp"] += ceded_earned_raw
                gb["net_earned"] += net_earned_raw
                gb["gross_claims"] += gross_claims_raw
                gb["ceded_claims_rec"] += ceded_claims_raw
                gb["net_claims"] += net_claims_raw
                gb["commission_expense"] += comm_raw
                gb["gross_other_cap_net"] += other_cap_raw
                gb["gross_cm"] += gross_cm_raw
                gb["reins_impact"] += reins_imp_raw
                gb["net_cm"] += net_cm_raw
                gb["retained_premiums"] += ret_legacy_raw
                gb["total_revenues"] += rev_raw
                gb["total_expenses"] += exp_raw

                if dre_rec is not None:
                    gb["has_dre"] = True
                    gb["dre_technical_result"] += float(dre_rec["dre_technical_result"] or 0.0)
                    gb["dre_other_operational_do"] += float(
                        dre_rec["dre_other_operational_do"] or 0.0
                    )
                    gb["dre_admin_expenses_da"] += float(dre_rec["dre_admin_expenses_da"] or 0.0)
                    gb["dre_tax_expenses"] += float(dre_rec["dre_tax_expenses"] or 0.0)
                    gb["dre_technical_post_da_do_trib"] += float(
                        dre_rec["dre_technical_post_da_do_trib"] or 0.0
                    )
                    gb["dre_financial_result"] += float(dre_rec["dre_financial_result"] or 0.0)
                    gb["dre_equity_result"] += float(dre_rec["dre_equity_result"] or 0.0)
                    gb["dre_operating_result"] += float(dre_rec["dre_operating_result"] or 0.0)
                    gb["dre_lair"] += float(dre_rec["dre_lair"] or 0.0)
                    gb["dre_income_taxes_and_part"] += float(
                        dre_rec["dre_income_taxes_and_part"] or 0.0
                    )
                    gb["dre_net_income"] += float(dre_rec["dre_net_income"] or 0.0)
                if prior_dre_rec is not None:
                    if prior_dre_rec["dre_technical_result"] is not None:
                        gb["prior_dre_tech"] += float(prior_dre_rec["dre_technical_result"])
                        gb["has_prior_dre_tech"] = True
                    if prior_dre_rec["dre_net_income"] is not None:
                        gb["prior_dre_net"] += float(prior_dre_rec["dre_net_income"])
                        gb["has_prior_dre_net"] = True

                if dre_fields["total_assets"] is not None:
                    gb["total_assets"] += float(dre_fields["total_assets"])
                    gb["has_assets"] = True
                if dre_fields["closing_equity"] is not None:
                    gb["closing_equity"] += float(dre_fields["closing_equity"])
                    gb["opening_equity"] += float(
                        dre_fields["opening_equity"]
                        if dre_fields["opening_equity"] is not None
                        else dre_fields["closing_equity"]
                    )
                    gb["avg_equity"] += float(
                        dre_fields["avg_equity"]
                        if dre_fields["avg_equity"] is not None
                        else dre_fields["closing_equity"]
                    )
                    gb["has_equity"] = True
                if dre_fields["pla"] is not None:
                    gb["pla"] += float(dre_fields["pla"])
                    gb["has_pla"] = True
                if dre_fields["cmr"] is not None:
                    gb["cmr"] += float(dre_fields["cmr"])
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
                                if m_coenti in prior_entity_cm:
                                    group_buckets[m_gid]["prior_cm"] += prior_entity_cm[m_coenti]
                                    group_buckets[m_gid]["has_prior_cm"] = True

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
                g_basis_cm = gb["net_cm"] if is_net else gb["gross_cm"]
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

                grp_bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=gb["gross_issued"],
                    ceded_prem=gb["ceded_prem"],
                    retained_issued=gb["retained_issued"],
                    gross_earned=gb["gross_earned"],
                    ceded_earned_exp=gb["ceded_earned_exp"],
                    net_earned=gb["net_earned"],
                    gross_claims=gb["gross_claims"],
                    ceded_claims_rec=gb["ceded_claims_rec"],
                    net_claims=gb["net_claims"],
                    commission=gb["commission_expense"],
                    gross_other_cap_net=gb["gross_other_cap_net"],
                    gross_cm=gb["gross_cm"],
                    reins_impact=gb["reins_impact"],
                    net_cm=gb["net_cm"],
                )

                g_assets = _num(gb["total_assets"]) if gb["has_assets"] else None
                g_open_eq = _num(gb["opening_equity"]) if gb["has_equity"] else None
                g_close_eq = _num(gb["closing_equity"]) if gb["has_equity"] else None
                g_avg_eq = _num(gb["avg_equity"]) if gb["has_equity"] else None

                if gb["has_dre"]:
                    g_tech = _num(gb["dre_technical_result"])
                    g_do = _num(gb["dre_other_operational_do"])
                    g_da = _num(gb["dre_admin_expenses_da"])
                    g_tax = _num(gb["dre_tax_expenses"])
                    g_tech_post = _num(gb["dre_technical_post_da_do_trib"])
                    g_fin = _num(gb["dre_financial_result"])
                    g_eq_res = _num(gb["dre_equity_result"])
                    g_fin_eq = _num(gb["dre_financial_result"] + gb["dre_equity_result"])
                    g_oper = _num(gb["dre_operating_result"])
                    g_lair = _num(gb["dre_lair"])
                    g_ir = _num(gb["dre_income_taxes_and_part"])
                    g_net_inc = _num(gb["dre_net_income"])
                    g_tech_yoy = _signed_yoy_pct(
                        gb["dre_technical_result"],
                        gb["prior_dre_tech"] if gb["has_prior_dre_tech"] else None,
                    )
                    g_net_yoy = _signed_yoy_pct(
                        gb["dre_net_income"],
                        gb["prior_dre_net"] if gb["has_prior_dre_net"] else None,
                    )
                    g_roi = _signed_pct(
                        gb["dre_net_income"] * ann_factor,
                        gb["avg_equity"] if gb["has_equity"] else None,
                    )
                    g_roa = _signed_pct(
                        gb["dre_net_income"] * ann_factor,
                        gb["total_assets"] if gb["has_assets"] else None,
                    )
                    g_tech_roi = _signed_pct(
                        gb["dre_technical_post_da_do_trib"] * ann_factor,
                        gb["avg_equity"] if gb["has_equity"] else None,
                    )
                    g_fin_roi = _signed_pct(
                        (gb["dre_financial_result"] + gb["dre_equity_result"]) * ann_factor,
                        gb["avg_equity"] if gb["has_equity"] else None,
                    )
                else:
                    g_tech = g_do = g_da = g_tax = g_tech_post = None
                    g_fin = g_eq_res = g_fin_eq = g_oper = g_lair = g_ir = g_net_inc = None
                    g_tech_yoy = g_net_yoy = g_roi = g_roa = g_tech_roi = g_fin_roi = None

                grp_ladder = {
                    "dre_technical_result": g_tech,
                    "dre_technical_result_yoy_pct": g_tech_yoy,
                    "dre_other_operational_do": g_do,
                    "dre_admin_expenses_da": g_da,
                    "dre_tax_expenses": g_tax,
                    "dre_technical_post_da_do_trib": g_tech_post,
                    "dre_financial_result": g_fin,
                    "dre_equity_result": g_eq_res,
                    "dre_financial_and_equity_result": g_fin_eq,
                    "dre_operating_result": g_oper,
                    "dre_lair": g_lair,
                    "dre_income_taxes_and_part": g_ir,
                    "dre_net_income": g_net_inc,
                    "dre_net_income_yoy_pct": g_net_yoy,
                }

                grp_cm_yoy = _signed_yoy_pct(
                    g_basis_cm,
                    gb["prior_cm"] if gb["has_prior_cm"] else None,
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
                        "contribution_margin_yoy_pct": grp_cm_yoy,
                        "underwriting_result_yoy_pct": grp_cm_yoy,
                        "market_share_pct": _num(g_share, 2) if total_basis_issued > 0 else None,
                        "cumulative_share_pct": _num(min(cum_grp_share, 100.0), 2)
                        if total_basis_issued > 0
                        else None,
                        "retained_premiums": _num(gb["retained_premiums"]) or 0.0,
                        "total_revenues": _num(gb["total_revenues"]) or 0.0,
                        "total_expenses": _num(gb["total_expenses"]) or 0.0,
                        "dre_scope_applicable": dre_scope_applicable,
                        **grp_bm,
                        **grp_ladder,
                        "dre_ladder": grp_ladder,
                        "net_income": g_net_inc,
                        "annualization_factor": _num(ann_factor, 6),
                        "opening_equity": g_open_eq,
                        "closing_equity": g_close_eq,
                        "equity": g_close_eq,
                        "avg_equity": g_avg_eq,
                        "total_assets": g_assets,
                        "pla": g_pla,
                        "cmr": g_cmr,
                        "solvency_ratio_pct": _pct(g_pla, g_cmr),
                        "roi_annualized_pct": g_roi,
                        "roa_annualized_pct": g_roa,
                        "technical_roi_before_tax_pct": g_tech_roi,
                        "financial_roi_before_tax_pct": g_fin_roi,
                    }
                )

            # Market-level Individual DRE + Annualized ROI in `kpis`.
            # Escopo: mercado de seguros de danos e pessoas, como no Painel de Inteligência da SUSEP.
            # Só somam as companhias com prêmio no SES na competência (e, no ano anterior, as que
            # tinham prêmio no ano anterior). EAPCs, capitalização e resseguradores ficam fora.
            # Companhias só com ramos de acumulação (VGBL e afins) têm prêmio de seguros zero e ficam fora.
            prem_coentis = {str(lr[0]) for lr in ent_lob_rows if abs(float(lr[1] or 0.0)) >= 0.5}
            prior_prem_coentis = {c for c, v in prior_entity_issued.items() if abs(v) >= 0.5}
            prior_scope = prior_prem_coentis if (dre_scope_applicable and prior_prem_coentis) else prem_coentis
            dre_target_records = [dre_map[c] for c in sorted(prem_coentis) if c in dre_map]
            prior_dre_target_records = [prior_dre_map[c] for c in sorted(prior_scope) if c in prior_dre_map]

            if dre_target_records:
                m_tech = sum(float(d["dre_technical_result"] or 0.0) for d in dre_target_records)
                m_do = sum(float(d["dre_other_operational_do"] or 0.0) for d in dre_target_records)
                m_da = sum(float(d["dre_admin_expenses_da"] or 0.0) for d in dre_target_records)
                m_tax = sum(float(d["dre_tax_expenses"] or 0.0) for d in dre_target_records)
                m_tech_post = sum(
                    float(d["dre_technical_post_da_do_trib"] or 0.0) for d in dre_target_records
                )
                m_fin = sum(float(d["dre_financial_result"] or 0.0) for d in dre_target_records)
                m_eq_res = sum(float(d["dre_equity_result"] or 0.0) for d in dre_target_records)
                m_oper = sum(float(d["dre_operating_result"] or 0.0) for d in dre_target_records)
                m_lair = sum(float(d["dre_lair"] or 0.0) for d in dre_target_records)
                m_ir = sum(float(d["dre_income_taxes_and_part"] or 0.0) for d in dre_target_records)
                m_net_inc = sum(float(d["dre_net_income"] or 0.0) for d in dre_target_records)

                # Abertura do resultado técnico pelo bloco de seguros do Quadro 23. O que sobra
                # (previdência, capitalização, resseguradores e demais) fica em "outros técnicos".
                def _q23_sum(key: str) -> float:
                    return sum(float(d.get(key) or 0.0) for d in dre_target_records)

                m_q23_earned = _q23_sum("q23_seg_earned_premium")
                m_q23_claims = _q23_sum("q23_seg_claims")
                m_q23_acq = _q23_sum("q23_seg_acquisition")
                m_q23_reins = _q23_sum("q23_seg_reinsurance_net")
                m_q23_ceded = _q23_sum("q23_seg_ceded_gross")
                m_q23_comm = _q23_sum("q23_seg_reins_commission")
                m_q23_other_tech = m_tech - (m_q23_earned + m_q23_claims + m_q23_acq + m_q23_reins)

                m_assets_list = [
                    float(d["total_assets"])
                    for d in dre_target_records
                    if d["total_assets"] is not None
                ]
                m_open_eq_list = [
                    float(d["opening_equity"])
                    for d in dre_target_records
                    if d["opening_equity"] is not None
                ]
                m_close_eq_list = [
                    float(d["closing_equity"])
                    for d in dre_target_records
                    if d["closing_equity"] is not None
                ]
                m_avg_eq_list = [
                    float(d["avg_equity"])
                    for d in dre_target_records
                    if d["avg_equity"] is not None
                ]
                m_pla_list = [float(d["pla"]) for d in dre_target_records if d["pla"] is not None]
                m_cmr_list = [float(d["cmr"]) for d in dre_target_records if d["cmr"] is not None]

                m_assets = _num(sum(m_assets_list)) if m_assets_list else None
                m_open_eq = _num(sum(m_open_eq_list)) if m_open_eq_list else None
                m_close_eq = _num(sum(m_close_eq_list)) if m_close_eq_list else None
                m_avg_eq_raw = sum(m_avg_eq_list) if m_avg_eq_list else None
                m_avg_eq = _num(m_avg_eq_raw) if m_avg_eq_raw is not None else None
                m_pla = _num(sum(m_pla_list)) if m_pla_list else None
                m_cmr = _num(sum(m_cmr_list)) if m_cmr_list else None

                p_m_tech = (
                    sum(float(d["dre_technical_result"] or 0.0) for d in prior_dre_target_records)
                    if prior_dre_target_records
                    else None
                )
                p_m_net = (
                    sum(float(d["dre_net_income"] or 0.0) for d in prior_dre_target_records)
                    if prior_dre_target_records
                    else None
                )

                m_tech_yoy = _signed_yoy_pct(m_tech, p_m_tech)
                m_net_yoy = _signed_yoy_pct(m_net_inc, p_m_net)
                m_roi = _signed_pct(m_net_inc * ann_factor, m_avg_eq_raw)
                m_roa = _signed_pct(
                    m_net_inc * ann_factor,
                    sum(m_assets_list) if m_assets_list else None,
                )
                m_tech_roi = _signed_pct(m_tech_post * ann_factor, m_avg_eq_raw)
                m_fin_roi = _signed_pct((m_fin + m_eq_res) * ann_factor, m_avg_eq_raw)

                market_dre_ladder = {
                    "cias_count": len(dre_target_records),
                    "dre_technical_result": _num(m_tech),
                    "dre_technical_result_yoy_pct": m_tech_yoy,
                    "dre_other_operational_do": _num(m_do),
                    "dre_admin_expenses_da": _num(m_da),
                    "dre_tax_expenses": _num(m_tax),
                    "dre_technical_post_da_do_trib": _num(m_tech_post),
                    "dre_financial_result": _num(m_fin),
                    "dre_equity_result": _num(m_eq_res),
                    "dre_financial_and_equity_result": _num(m_fin + m_eq_res),
                    "dre_operating_result": _num(m_oper),
                    "dre_lair": _num(m_lair),
                    "dre_income_taxes_and_part": _num(m_ir),
                    "dre_net_income": _num(m_net_inc),
                    "dre_net_income_yoy_pct": m_net_yoy,
                    "q23_seg_earned_premium": _num(m_q23_earned),
                    "q23_seg_claims": _num(m_q23_claims),
                    "q23_seg_acquisition": _num(m_q23_acq),
                    "q23_seg_reinsurance_net": _num(m_q23_reins),
                    "q23_seg_ceded_gross": _num(m_q23_ceded),
                    "q23_seg_reins_commission": _num(m_q23_comm),
                    "dre_technical_other": _num(m_q23_other_tech),
                }
            else:
                m_assets = m_open_eq = m_close_eq = m_avg_eq = m_pla = m_cmr = None
                m_roi = m_roa = m_tech_roi = m_fin_roi = None
                market_dre_ladder = {
                    "cias_count": 0,
                    "dre_technical_result": None,
                    "dre_technical_result_yoy_pct": None,
                    "dre_other_operational_do": None,
                    "dre_admin_expenses_da": None,
                    "dre_tax_expenses": None,
                    "dre_technical_post_da_do_trib": None,
                    "dre_financial_result": None,
                    "dre_equity_result": None,
                    "dre_financial_and_equity_result": None,
                    "dre_operating_result": None,
                    "dre_lair": None,
                    "dre_income_taxes_and_part": None,
                    "dre_net_income": None,
                    "dre_net_income_yoy_pct": None,
                    "q23_seg_earned_premium": None,
                    "q23_seg_claims": None,
                    "q23_seg_acquisition": None,
                    "q23_seg_reinsurance_net": None,
                    "q23_seg_ceded_gross": None,
                    "q23_seg_reins_commission": None,
                    "dre_technical_other": None,
                }

            top5_ent_issued = sum(
                float((r[3] if is_net else r[1]) or 0.0) for r in ent_lob_rows[:5]
            )
            top5_grp_issued = sum(
                float((g["retained_issued"] if is_net else g["gross_issued"]) or 0.0)
                for g in sorted_groups[:5]
            )

            kpi_bm = _pure_basis_and_bridge(
                basis=basis_mode,
                gross_issued=tot_gross_issued,
                ceded_prem=tot_ceded_prem,
                retained_issued=tot_retained_issued,
                gross_earned=tot_gross_earned,
                ceded_earned_exp=tot_ceded_earned_exp,
                net_earned=tot_net_earned,
                gross_claims=tot_gross_claims,
                ceded_claims_rec=tot_ceded_claims_rec,
                net_claims=tot_net_claims,
                commission=tot_comm,
                gross_other_cap_net=tot_gross_other_cap,
                gross_cm=tot_gross_cm,
                reins_impact=tot_reins_impact,
                net_cm=tot_net_cm,
            )

            tot_basis_cm = tot_net_cm if is_net else tot_gross_cm
            kpi_cm_yoy = _signed_yoy_pct(tot_basis_cm, prior_market_cm)

            kpis = {
                "period_id": period_id,
                "period_type": period_type,
                "period_label": period_label,
                "is_df_audit_base": is_df_audit_base,
                "dre_scope_applicable": dre_scope_applicable,
                "ref_anomes": ref_anomes,
                "months_included": months_count,
                "months_count": months_count,
                "year": p_year,
                "is_ytd": is_ytd,
                "max_anomes": ref_anomes,
                "yoy_comparison_label": yoy_label,
                **window_payload(spec),
                "entity_count": len(ranking_entities),
                "group_count": len(ranking_groups),
                "dre_cias_count": market_dre_ladder["cias_count"],
                "yoy_growth_pct": _yoy_pct(total_basis_issued, prior_market_issued),
                "contribution_margin_yoy_pct": kpi_cm_yoy,
                "underwriting_result_yoy_pct": kpi_cm_yoy,
                "retained_premiums": _num(tot_retained_legacy) or 0.0,
                "total_revenues": _num(tot_revenues) or 0.0,
                "reinsurance_expense": _num(tot_ceded_earned_exp) or 0.0,
                "reinsurance_revenue": _num(tot_ceded_claims_rec) or 0.0,
                "reinsurance_net_result": _num(tot_reins_impact) or 0.0,
                "total_expenses": _num(tot_expenses) or 0.0,
                **kpi_bm,
                **market_dre_ladder,
                "dre_ladder": market_dre_ladder,
                "net_income": market_dre_ladder["dre_net_income"],
                "annualization_factor": _num(ann_factor, 6),
                "opening_equity": m_open_eq,
                "closing_equity": m_close_eq,
                "avg_equity": m_avg_eq,
                "total_assets": m_assets,
                "total_equity": m_close_eq,
                "solvency_pla": m_pla,
                "solvency_cmr": m_cmr,
                "solvency_ratio_pct": _pct(m_pla, m_cmr),
                "roi_annualized_pct": m_roi,
                "roa_annualized_pct": m_roa,
                "technical_roi_before_tax_pct": m_tech_roi,
                "financial_roi_before_tax_pct": m_fin_roi,
                "hhi_entities": _num(hhi_entities_sum, 2) if total_basis_issued > 0 else None,
                "top5_share_pct": _pct(top5_ent_issued, total_basis_issued),
                "hhi_groups": _num(hhi_groups_sum, 2) if total_basis_issued > 0 else None,
                "top5_groups_share_pct": _pct(top5_grp_issued, total_basis_issued),
            }

            return {
                "filters": {
                    "period": period_id,
                    "period_type": period_type,
                    "period_label": period_label,
                    "is_df_audit_base": is_df_audit_base,
                    "year": p_year,
                    "group_mode": mode,
                    "basis": basis_mode,
                    "lob_group": lob_grp or None,
                    "coramo": coramo_norm or None,
                    "window": win,
                },
                **window_payload(spec),
                "kpis": kpis,
                "monthly_trend": monthly_trend,
                "segment_subtotals": segment_subtotals,
                "by_macro_lob": by_macro_lob,
                "by_ramo": by_ramo,
                "ranking_entities": ranking_entities,
                "ranking_groups": ranking_groups,
            }
        finally:
            cur.close()

    # ------------------------------------------------------------------
    # 3. GET /api/entity (1 or 2 entities head-to-head + DRE ladder + ROI card)
    # ------------------------------------------------------------------
    def _build_single_entity_card(
        self,
        cur: duckdb.DuckDBPyConnection,
        coenti_norm: str,
        pinfo: dict[str, Any],
        basis_mode: str,
        window: str = "ytd",
    ) -> dict[str, Any] | None:
        is_net = basis_mode == "net"
        win = normalize_window(window)
        spec = window_spec(pinfo, win)
        prem_col = "retained_issued_premium" if is_net else "gross_issued_premium"
        period_id: str = pinfo["period_id"]
        period_type: str = pinfo["period_type"]
        period_label: str = pinfo["label"]
        is_df_audit_base: bool = bool(pinfo["is_df_audit_base"])
        p_year: int = pinfo["year"]
        ref_month: str = pinfo["ref_month"]
        ref_anomes_str = str(pinfo["ref_anomes"])
        year_str = str(p_year)
        prior_period_id = f"{p_year - 1}-{ref_month}"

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

        dre_map = self._get_dre_period_map(cur, period_id, win)
        prior_dre_map = self._get_dre_period_map(cur, prior_period_id, win)
        dre_rec = dre_map.get(coenti_norm)
        prior_dre_rec = prior_dre_map.get(coenti_norm)
        dre_bundle = _build_dre_and_roi_fields(dre_rec, prior_dre_rec)

        profile = {
            "coenti": str(prof_row[0]),
            "entity_name": str(prof_row[1] or f"ENTIDADE {coenti_norm}"),
            "cnpj": str(prof_row[2] or ""),
            "entity_reporting_type": dre_rec["entity_reporting_type"]
            if dre_rec
            else "INSURER_EAPC_CAP",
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

        dre_legacy_row = cur.execute(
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
        if win != "ytd":
            # Legacy income statement is YTD only. A window reads the DRE built above.
            dre_legacy_row = None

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
            for r in (bs_row, dre_legacy_row, solv_row)
            if r is not None and r[0] is not None and str(r[0]).isdigit()
        ]
        acct_anomes = (
            max(acct_months)
            if acct_months
            else (int(ref_anomes_str) if dre_rec is not None else None)
        )
        pla_val = (
            _num(solv_row[1]) if solv_row else (dre_rec["pla"] if dre_rec is not None else None)
        )
        cmr_val = (
            _num(solv_row[2]) if solv_row else (dre_rec["cmr"] if dre_rec is not None else None)
        )
        tot_assets_val = (
            _num(bs_row[1])
            if bs_row
            else (dre_rec["total_assets"] if dre_rec is not None else None)
        )
        close_eq_val = (
            _num(bs_row[4])
            if bs_row
            else (dre_rec["closing_equity"] if dre_rec is not None else None)
        )
        open_eq_val = dre_rec["opening_equity"] if dre_rec is not None else close_eq_val
        avg_eq_val = dre_rec["avg_equity"] if dre_rec is not None else close_eq_val

        accounting = {
            "anomes": acct_anomes,
            "total_assets": tot_assets_val,
            "total_liabilities": _num(bs_row[2]) if bs_row else None,
            "total_liabilities_and_equity": _num(bs_row[3]) if bs_row else None,
            "opening_equity": open_eq_val,
            "closing_equity": close_eq_val,
            "avg_equity": avg_eq_val,
            "equity": close_eq_val,
            "technical_provisions": _num(bs_row[5]) if bs_row else None,
            "is_balanced": bool(bs_row[6]) if (bs_row and bs_row[6] is not None) else None,
            "balance_diff": _num(bs_row[7]) if bs_row else None,
            "ytd_net_income": dre_bundle["dre_net_income"]
            if dre_rec is not None
            else (_num(dre_legacy_row[1]) if dre_legacy_row else None),
            "ytd_earned_premiums": _num(dre_legacy_row[2]) if dre_legacy_row else None,
            "ytd_operating_result": dre_bundle["dre_operating_result"]
            if dre_rec is not None
            else (_num(dre_legacy_row[3]) if dre_legacy_row else None),
            "ytd_financial_result": dre_bundle["dre_financial_result"]
            if dre_rec is not None
            else (_num(dre_legacy_row[4]) if dre_legacy_row else None),
            "pla": pla_val,
            "cmr": cmr_val,
            "solvency_surplus": _num(solv_row[3]) if solv_row else None,
            "is_compliant": bool(solv_row[4]) if (solv_row and solv_row[4] is not None) else None,
            "solvency_ratio_pct": _pct(pla_val, cmr_val),
            "roi_annualized_pct": dre_bundle["roi_annualized_pct"],
            "roa_annualized_pct": dre_bundle["roa_annualized_pct"],
        }

        dre_ladder = {
            **dre_bundle["dre_ladder"],
            "q23_seg_issued_premium": dre_rec["q23_seg_issued_premium"] if dre_rec else None,
            "q23_seg_earned_premium": dre_rec["q23_seg_earned_premium"] if dre_rec else None,
            "q23_seg_claims": dre_rec["q23_seg_claims"] if dre_rec else None,
            "q23_seg_acquisition": dre_rec["q23_seg_acquisition"] if dre_rec else None,
            "q23_seg_reinsurance_net": dre_rec["q23_seg_reinsurance_net"] if dre_rec else None,
            "q23_seg_ceded_gross": dre_rec["q23_seg_ceded_gross"] if dre_rec else None,
            "q23_seg_reins_commission": dre_rec["q23_seg_reins_commission"] if dre_rec else None,
        }

        roi_card = {
            "roi_annualized_pct": dre_bundle["roi_annualized_pct"],
            "roa_annualized_pct": dre_bundle["roa_annualized_pct"],
            "technical_roi_before_tax_pct": dre_bundle["technical_roi_before_tax_pct"],
            "financial_roi_before_tax_pct": dre_bundle["financial_roi_before_tax_pct"],
            "annualization_factor": dre_bundle["annualization_factor"]
            if dre_bundle["annualization_factor"] is not None
            else _num(float(spec["annualization_factor"]), 6),
            "month_num": dre_rec["month_num"] if dre_rec else int(spec["months"]),
            "opening_equity": open_eq_val,
            "closing_equity": close_eq_val,
            "avg_equity": avg_eq_val,
            "total_assets": tot_assets_val,
            "dre_net_income": dre_bundle["dre_net_income"],
            "dre_technical_post_da_do_trib": dre_bundle["dre_technical_post_da_do_trib"],
            "dre_financial_and_equity_result": dre_bundle["dre_financial_and_equity_result"],
        }

        lob_rows = cur.execute(
            f"""
            SELECT
                TRIM(coramo) AS coramo,
                COALESCE(line_of_business_name, TRIM(coramo) || ' - Ramo') AS ramo_name,
                COALESCE(lob_group_code, '00') AS lob_group_code,
                COALESCE(lob_group_name, '00 - Outros / Legado') AS lob_group_name,
                gross_issued_premium,
                ceded_reinsurance_premium,
                retained_issued_premium,
                market_share_lob_pct,
                net_market_share_lob_pct,
                gross_earned_premium,
                ceded_earned_reinsurance_expense,
                net_earned_premium,
                gross_incurred_claims,
                ceded_claims_recovered,
                net_incurred_claims,
                gross_commission_expense,
                gross_other_cap_net,
                gross_contribution_margin,
                reinsurance_net_impact,
                net_contribution_margin,
                retained_premiums,
                total_revenues,
                total_expenses
            FROM {self._lob_source(spec)}
            WHERE coenti = ? AND period_id = ?
            ORDER BY {prem_col} DESC, coramo ASC
            """,
            [coenti_norm, period_id],
        ).fetchall()

        ent_tot_gross_iss = sum(float(r[4] or 0.0) for r in lob_rows)
        ent_tot_ceded = sum(float(r[5] or 0.0) for r in lob_rows)
        ent_tot_ret_iss = sum(float(r[6] or 0.0) for r in lob_rows)
        ent_tot_gross_earned = sum(float(r[9] or 0.0) for r in lob_rows)
        ent_tot_ceded_earned = sum(float(r[10] or 0.0) for r in lob_rows)
        ent_tot_net_earned = sum(float(r[11] or 0.0) for r in lob_rows)
        ent_tot_gross_claims = sum(float(r[12] or 0.0) for r in lob_rows)
        ent_tot_ceded_claims = sum(float(r[13] or 0.0) for r in lob_rows)
        ent_tot_net_claims = sum(float(r[14] or 0.0) for r in lob_rows)
        ent_tot_comm = sum(float(r[15] or 0.0) for r in lob_rows)
        ent_tot_other_cap = sum(float(r[16] or 0.0) for r in lob_rows)
        ent_tot_gross_cm = sum(float(r[17] or 0.0) for r in lob_rows)
        ent_tot_reins_imp = sum(float(r[18] or 0.0) for r in lob_rows)
        ent_tot_net_cm = sum(float(r[19] or 0.0) for r in lob_rows)

        entity_total_basis_issued = ent_tot_ret_iss if is_net else ent_tot_gross_iss
        lob_breakdown: list[dict[str, Any]] = []
        for r in lob_rows:
            g_iss = float(r[4] or 0.0)
            r_iss = float(r[6] or 0.0)
            b_iss = r_iss if is_net else g_iss
            bm = _pure_basis_and_bridge(
                basis=basis_mode,
                gross_issued=g_iss,
                ceded_prem=float(r[5] or 0.0),
                retained_issued=r_iss,
                gross_earned=float(r[9] or 0.0),
                ceded_earned_exp=float(r[10] or 0.0),
                net_earned=float(r[11] or 0.0),
                gross_claims=float(r[12] or 0.0),
                ceded_claims_rec=float(r[13] or 0.0),
                net_claims=float(r[14] or 0.0),
                commission=float(r[15] or 0.0),
                gross_other_cap_net=float(r[16] or 0.0),
                gross_cm=float(r[17] or 0.0),
                reins_impact=float(r[18] or 0.0),
                net_cm=float(r[19] or 0.0),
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
                    "retained_premiums": _num(r[20]) or 0.0,
                    "total_revenues": _num(r[21]) or 0.0,
                    "total_expenses": _num(r[22]) or 0.0,
                    **bm,
                }
            )

        summary_bm = _pure_basis_and_bridge(
            basis=basis_mode,
            gross_issued=ent_tot_gross_iss,
            ceded_prem=ent_tot_ceded,
            retained_issued=ent_tot_ret_iss,
            gross_earned=ent_tot_gross_earned,
            ceded_earned_exp=ent_tot_ceded_earned,
            net_earned=ent_tot_net_earned,
            gross_claims=ent_tot_gross_claims,
            ceded_claims_rec=ent_tot_ceded_claims,
            net_claims=ent_tot_net_claims,
            commission=ent_tot_comm,
            gross_other_cap_net=ent_tot_other_cap,
            gross_cm=ent_tot_gross_cm,
            reins_impact=ent_tot_reins_imp,
            net_cm=ent_tot_net_cm,
        )

        hist_rows = cur.execute(
            """
            WITH m_lob AS (
                SELECT
                    reference_month,
                    SUM(gross_issued_premium) AS gross_issued,
                    SUM(ceded_reinsurance_premium) AS ceded_prem,
                    SUM(retained_issued_premium) AS retained_issued,
                    SUM(gross_earned_premium) AS gross_earned,
                    SUM(ceded_earned_reinsurance_expense) AS ceded_earned_exp,
                    SUM(net_earned_premium) AS net_earned,
                    SUM(gross_incurred_claims) AS gross_claims,
                    SUM(ceded_claims_recovered) AS ceded_claims_rec,
                    SUM(net_incurred_claims) AS net_claims,
                    SUM(gross_commission_expense) AS commission,
                    SUM(gross_other_cap_net) AS gross_other_cap_net,
                    SUM(gross_contribution_margin) AS gross_cm,
                    SUM(reinsurance_net_impact) AS reins_impact,
                    SUM(net_contribution_margin) AS net_cm
                FROM gold.gold_lob_monthly
                WHERE coenti = ? AND reference_month <= ?
                GROUP BY 1
            ),
            m_dre AS (
                SELECT
                    ref_anomes AS reference_month,
                    dre_technical_result,
                    dre_net_income,
                    closing_equity,
                    roi_annualized_pct,
                    pla,
                    cmr
                FROM gold.gold_dre_entity_periods
                WHERE coenti = ? AND ref_anomes <= ?
            ),
            m_bs AS (
                SELECT reference_month, total_equity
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
                SELECT reference_month FROM m_dre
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
                l.ceded_earned_exp,
                l.net_earned,
                l.gross_claims,
                l.ceded_claims_rec,
                l.net_claims,
                l.commission,
                l.gross_other_cap_net,
                l.gross_cm,
                l.reins_impact,
                l.net_cm,
                COALESCE(d.closing_equity, b.total_equity) AS equity,
                COALESCE(s.pla, d.pla) AS pla,
                COALESCE(s.cmr, d.cmr) AS cmr,
                d.dre_technical_result,
                d.dre_net_income,
                d.roi_annualized_pct
            FROM recent_24 r
            LEFT JOIN m_lob l ON r.reference_month = l.reference_month
            LEFT JOIN m_dre d ON r.reference_month = d.reference_month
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
                coenti_norm,
                ref_anomes_str,
            ],
        ).fetchall()

        monthly_history: list[dict[str, Any]] = []
        for r in hist_rows:
            has_lob = r[4] is not None
            h_eq = _num(r[15])
            h_pla = _num(r[16])
            h_cmr = _num(r[17])
            if has_lob:
                h_bm = _pure_basis_and_bridge(
                    basis=basis_mode,
                    gross_issued=float(r[1] or 0.0),
                    ceded_prem=float(r[2] or 0.0),
                    retained_issued=float(r[3] or 0.0),
                    gross_earned=float(r[4] or 0.0),
                    ceded_earned_exp=float(r[5] or 0.0),
                    net_earned=float(r[6] or 0.0),
                    gross_claims=float(r[7] or 0.0),
                    ceded_claims_rec=float(r[8] or 0.0),
                    net_claims=float(r[9] or 0.0),
                    commission=float(r[10] or 0.0),
                    gross_other_cap_net=float(r[11] or 0.0),
                    gross_cm=float(r[12] or 0.0),
                    reins_impact=float(r[13] or 0.0),
                    net_cm=float(r[14] or 0.0),
                )
            else:
                h_bm = {
                    "basis": basis_mode,
                    "issued_premium": None,
                    "earned_premium": None,
                    "incurred_claims": None,
                    "commission_expense": None,
                    "other_expenses": None,
                    "contribution_margin": None,
                    "underwriting_result": None,
                    "loss_ratio_pct": None,
                    "commercial_expense_ratio_pct": None,
                    "expense_ratio_pct": None,
                    "other_expense_ratio_pct": None,
                    "combined_ratio_pct": None,
                    "contribution_margin_pct": None,
                    "technical_margin_pct": None,
                }
            monthly_history.append(
                {
                    "anomes": int(r[0]),
                    **h_bm,
                    "dre_technical_result": _num(r[18]),
                    "dre_net_income": _num(r[19]),
                    "roi_annualized_pct": _num(r[20], 2),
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
            "is_df_audit_base": is_df_audit_base,
            "year": p_year,
            "basis": basis_mode,
            **window_payload(spec),
            "profile": profile,
            "summary": summary_bm,
            "reinsurance_bridge": summary_bm["reinsurance_bridge"],
            "dre_ladder": dre_ladder,
            "roi_card": roi_card,
            "accounting": accounting,
            "lob_breakdown": lob_breakdown,
            "monthly_history": monthly_history,
        }

    def get_entity(
        self,
        coenti: str = "",
        compare_coenti: str = "",
        period: str = "",
        year: int | None = None,
        basis: str = "gross",
        window: str = "ytd",
    ) -> dict[str, Any] | None:
        coenti_norm = _normalize_coenti(coenti)
        win = normalize_window(window)
        compare_norm = _normalize_coenti(compare_coenti)
        basis_mode = _normalize_basis(basis)
        is_net = basis_mode == "net"
        prem_col = "retained_issued_premium" if is_net else "gross_issued_premium"

        cur = self.cursor()
        try:
            pinfo = self._resolve_period(cur, period=period, year=year)
            period_id: str = pinfo["period_id"]

            if not coenti_norm:
                top_row = cur.execute(
                    f"""
                    SELECT coenti
                    FROM {self._lob_source(window_spec(pinfo, win))}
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

            primary_card = self._build_single_entity_card(
                cur=cur,
                coenti_norm=coenti_norm,
                pinfo=pinfo,
                basis_mode=basis_mode,
                window=win,
            )
            if primary_card is None:
                return None

            compare_card: dict[str, Any] | None = None
            if compare_norm and compare_norm != coenti_norm:
                compare_card = self._build_single_entity_card(
                    cur=cur,
                    coenti_norm=compare_norm,
                    pinfo=pinfo,
                    basis_mode=basis_mode,
                    window=win,
                )

            primary_card["compare_entity"] = compare_card
            return primary_card
        finally:
            cur.close()

    # ------------------------------------------------------------------
    # 4. GET /api/validations (Unified Tab 04 Validation Payload)
    # ------------------------------------------------------------------
    def get_validations(
        self, period: str = "", year: int | None = None, window: str = "ytd"
    ) -> dict[str, Any]:
        win = normalize_window(window)
        cur = self.cursor()
        try:
            pinfo = self._resolve_period(cur, period=period, year=year)
            period_id: str = pinfo["period_id"]
            period_label: str = pinfo["label"]
            period_type: str = pinfo["period_type"]
            is_df_audit_base: bool = bool(pinfo["is_df_audit_base"])
            p_year: int = pinfo["year"]
            ref_month: str = pinfo["ref_month"]
            ref_anomes: int = pinfo["ref_anomes"]
            ref_anomes_str = str(ref_anomes)

            cross_rows = cur.execute(
                """
                SELECT
                    period_id,
                    period_type,
                    is_df_audit_base,
                    CAST(ref_anomes AS INTEGER) AS ref_anomes,
                    seg_issued_premium,
                    vmr_12009_issued_premium,
                    diff_seg_vs_vmr_12009,
                    vmr_12032_ceded_premium,
                    vmr_12045_retained_premium,
                    diff_vmr_retention_identity,
                    diff_seg_vs_vmr_retained,
                    seg_net_incurred_claims,
                    vmr_12231_net_claims,
                    diff_seg_vs_vmr_12231,
                    seg_earned_premium,
                    q23_4027_earned_premium,
                    q23_prev_risk_scope_bridge_earned,
                    seg_incurred_claims,
                    q23_11232_claims_abs,
                    seg_commission_expense,
                    q23_11237_acquisition_abs,
                    seg_gross_contribution_margin,
                    seg_net_contribution_margin,
                    dre_cias_count,
                    dre_technical_result_total,
                    dre_operating_result_total,
                    dre_net_income_total,
                    max_dre_operating_ladder_residual,
                    is_reconciled,
                    seg_issued_premium_cap_included
                FROM gold.audit_gross_reinsurance_totals
                ORDER BY ref_anomes DESC, period_id DESC
                """
            ).fetchall()

            cross_periods: list[dict[str, Any]] = []
            current_cross: dict[str, Any] | None = None
            max_ladder_res = 0.0
            for r in cross_rows:
                res_val = abs(float(r[27] or 0.0))
                max_ladder_res = max(max_ladder_res, res_val)
                rec = {
                    "period_id": str(r[0]),
                    "period_type": str(r[1]),
                    "is_df_audit_base": bool(r[2]),
                    "ref_anomes": int(r[3]),
                    "seg_issued_premium": _num(r[4]),
                    "vmr_12009_issued_premium": _num(r[5]),
                    "diff_seg_vs_vmr_12009": _num(r[6], 4),
                    "vmr_12032_ceded_premium": _num(r[7]),
                    "vmr_12045_retained_premium": _num(r[8]),
                    "diff_vmr_retention_identity": _num(r[9], 4),
                    "diff_seg_vs_vmr_retained": _num(r[10], 4),
                    "seg_net_incurred_claims": _num(r[11]),
                    "vmr_12231_net_claims": _num(r[12]),
                    "diff_seg_vs_vmr_12231": _num(r[13], 4),
                    "seg_earned_premium": _num(r[14]),
                    "q23_4027_earned_premium": _num(r[15]),
                    "q23_prev_risk_scope_bridge_earned": _num(r[16]),
                    "seg_incurred_claims": _num(r[17]),
                    "q23_11232_claims_abs": _num(r[18]),
                    "seg_commission_expense": _num(r[19]),
                    "q23_11237_acquisition_abs": _num(r[20]),
                    "seg_gross_contribution_margin": _num(r[21]),
                    "seg_net_contribution_margin": _num(r[22]),
                    "dre_cias_count": int(r[23] or 0),
                    "dre_technical_result_total": _num(r[24]),
                    "dre_operating_result_total": _num(r[25]),
                    "dre_net_income_total": _num(r[26]),
                    "max_dre_operating_ladder_residual": _num(r[27], 8),
                    "is_reconciled": bool(r[28]),
                    "seg_issued_premium_cap_included": _num(r[29]),
                }
                cross_periods.append(rec)
                if rec["period_id"] == period_id:
                    current_cross = rec

            reconciled_cnt = sum(1 for p in cross_periods if p["is_reconciled"])
            df_base_cnt = sum(1 for p in cross_periods if p["is_df_audit_base"])

            cross_table_reconciliation = {
                "current_period": current_cross,
                "summary_all_periods": {
                    "total_periods": len(cross_periods),
                    "reconciled_periods": reconciled_cnt,
                    "unreconciled_periods": len(cross_periods) - reconciled_cnt,
                    "df_audit_base_periods": df_base_cnt,
                    "intermediate_ytd_periods": len(cross_periods) - df_base_cnt,
                    "max_abs_dre_ladder_residual": _num(max_ladder_res, 8),
                    "zero_false_differences": reconciled_cnt == len(cross_periods),
                },
                "periods": cross_periods,
            }

            bs_overall_row = cur.execute(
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

            bs_period_row = cur.execute(
                """
                SELECT
                    COUNT(*) AS checked_entities,
                    SUM(CASE WHEN is_balanced THEN 1 ELSE 0 END) AS balanced_entities,
                    SUM(CASE WHEN NOT is_balanced THEN 1 ELSE 0 END) AS unbalanced_entities,
                    ROUND(
                        100.0 * SUM(CASE WHEN is_balanced THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
                        4
                    ) AS balanced_pct,
                    MAX(abs_diff) AS max_abs_diff
                FROM gold.audit_accounting_balance
                WHERE reference_month = ?
                """,
                [ref_anomes_str],
            ).fetchone()

            unbalanced_rows = cur.execute(
                """
                SELECT a.coenti, COALESCE(MAX(d.entity_name), a.coenti) AS name, MAX(a.balance_diff) AS diff
                FROM gold.audit_accounting_balance a
                LEFT JOIN gold.dim_entities d ON d.coenti = a.coenti
                WHERE a.reference_month = ? AND NOT a.is_balanced
                GROUP BY a.coenti
                ORDER BY ABS(MAX(a.balance_diff)) DESC
                """,
                [ref_anomes_str],
            ).fetchall()

            balance_sheet_audit = {
                "overall": {
                    "total_checks": int(bs_overall_row[0] or 0) if bs_overall_row else 0,
                    "balanced_count": int(bs_overall_row[1] or 0) if bs_overall_row else 0,
                    "unbalanced_count": int(bs_overall_row[2] or 0) if bs_overall_row else 0,
                    "balanced_pct": _num(bs_overall_row[3], 4) if bs_overall_row else None,
                    "min_anomes": int(bs_overall_row[4])
                    if bs_overall_row and bs_overall_row[4]
                    else None,
                    "max_anomes": int(bs_overall_row[5])
                    if bs_overall_row and bs_overall_row[5]
                    else None,
                    "tolerance_brl": 1.0,
                },
                "current_period": {
                    "ref_anomes": ref_anomes,
                    "checked_entities": int(bs_period_row[0] or 0) if bs_period_row else 0,
                    "balanced_entities": int(bs_period_row[1] or 0) if bs_period_row else 0,
                    "unbalanced_entities": int(bs_period_row[2] or 0) if bs_period_row else 0,
                    "balanced_pct": _num(bs_period_row[3], 4) if bs_period_row else None,
                    "max_abs_diff": _num(bs_period_row[4], 4) if bs_period_row else None,
                    "unbalanced_list": [
                        {"coenti": r[0], "name": r[1], "diff_brl": _num(r[2], 2)}
                        for r in unbalanced_rows
                    ],
                },
            }

            dre_audit_row = cur.execute(
                """
                SELECT
                    COUNT(*) AS cias_count,
                    SUM(CASE WHEN entity_reporting_type = 'INSURER_EAPC_CAP' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN entity_reporting_type = 'REINSURER' THEN 1 ELSE 0 END),
                    SUM(dre_technical_result),
                    SUM(dre_operating_result),
                    SUM(dre_net_income),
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
                    ) AS max_oper_res
                FROM gold.gold_dre_entity_periods
                WHERE period_id = ?
                """,
                [period_id],
            ).fetchone()

            max_oper_res = float(dre_audit_row[6] or 0.0) if dre_audit_row else 0.0
            dre_ladder_audit = {
                "period_id": period_id,
                "cias_count": int(dre_audit_row[0] or 0) if dre_audit_row else 0,
                "insurers_count": int(dre_audit_row[1] or 0) if dre_audit_row else 0,
                "reinsurers_count": int(dre_audit_row[2] or 0) if dre_audit_row else 0,
                "dre_technical_result_total": _num(dre_audit_row[3]) if dre_audit_row else None,
                "dre_operating_result_total": _num(dre_audit_row[4]) if dre_audit_row else None,
                "dre_net_income_total": _num(dre_audit_row[5]) if dre_audit_row else None,
                "max_operating_ladder_residual": _num(max_oper_res, 8),
                "is_exact": max_oper_res <= 0.01,
            }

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

            groups_audit_summary = {
                "total_entities": sum(summary_by_rule.values()),
                "summary_by_rule": summary_by_rule,
            }

            df_reconciliation = self.get_audit_dfs()
            notes_payload = self.get_notes()

            if is_df_audit_base:
                df_status_msg = (
                    f"A competência {period_label} é uma data-base em que as "
                    "companhias publicam demonstrações financeiras (junho para o semestre e dezembro para o ano). "
                    "Os números do painel foram conferidos com as demonstrações publicadas de uma amostra "
                    "de companhias, sem divergência sem explicação."
                )
            else:
                df_status_msg = (
                    f"A competência {period_label} é um fechamento mensal. "
                    "As conferências internas entre balanço, DRE e bases por ramo da SUSEP estão "
                    "todas batidas neste mês. A conferência com demonstrações publicadas só vale "
                    "para junho e dezembro, quando as companhias publicam."
                )

            df_audit_status = {
                "is_df_audit_base": is_df_audit_base,
                "applicable_months": [6, 12],
                "banner_type": (
                    "applicable" if is_df_audit_base else "informational_intermediate_month"
                ),
                "message": df_status_msg,
                "reconciliation": df_reconciliation,
            }

            susep_panel_check = self._susep_panel_check(cur, period_id)

            return {
                "period_id": period_id,
                "period_label": period_label,
                "period_type": period_type,
                "year": p_year,
                "ref_month": ref_month,
                "ref_anomes": ref_anomes,
                "is_df_audit_base": is_df_audit_base,
                "susep_panel_check": susep_panel_check,
                "cross_table_reconciliation": cross_table_reconciliation,
                "balance_sheet_audit": balance_sheet_audit,
                "dre_ladder_audit": dre_ladder_audit,
                "groups_audit_summary": groups_audit_summary,
                "df_audit_status": df_audit_status,
                "notes": notes_payload,
                # Conferências contra a SUSEP e as DFs usam sempre o acumulado no ano.
                **window_payload(window_spec(pinfo, win)),
                "validation_window": "ytd",
                "validation_window_label": window_spec(pinfo, "ytd")["label"],
                "validation_window_label_en": window_spec(pinfo, "ytd")["label_en"],
            }
        finally:
            cur.close()

    def _susep_panel_check(
        self, cur: Any, period_id: str, all_months: bool = False
    ) -> dict[str, Any] | None:
        """Prêmio emitido bruto e sinistros ocorridos brutos contra o Painel de Inteligência da SUSEP.

        Os valores de referência ficam em config/susep_painel_inteligencia.json (lidos à mão no
        painel da SUSEP). Pessoas = macro-ramos 09, 13 e 22. Danos = o restante.
        """
        try:
            ref = json.loads(SUSEP_PANEL_REF_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        comps: dict[str, dict[str, float]] = ref.get("competencias") or {}
        if not all_months:
            # A aba Validations mostra as leituras da aba Danos e Pessoas (prêmio e sinistro,
            # mesma definição do painel do Insurance Analytics). Os demais meses, lidos na
            # página Síntese, ficam no placar final (dashboard/susep_gate.py).
            comps = {p: c for p, c in comps.items() if "sinistro_total" in c}
        if not comps:
            return None
        tol = ref.get("tolerancia_pct") or {}
        tol_prem = float(tol.get("premio", 0.5))
        tol_claims = float(tol.get("sinistro", 0.1))
        pessoas = ", ".join(f"'{c}'" for c in PESSOAS_LOB_GROUPS)
        ids = ", ".join("'" + str(p).replace("'", "''") + "'" for p in comps)
        rows = cur.execute(
            f"""
            SELECT
                period_id,
                CASE WHEN lob_group_code IN ({pessoas}) THEN 'pessoas' ELSE 'danos' END AS seg,
                SUM(gross_issued_premium),
                SUM(gross_incurred_claims)
            FROM gold.gold_lob_reference_periods
            WHERE period_id IN ({ids})
            GROUP BY 1, 2
            """
        ).fetchall()
        ours: dict[tuple[str, str], tuple[float, float]] = {
            (str(r[0]), str(r[1])): (float(r[2] or 0.0), float(r[3] or 0.0)) for r in rows
        }

        def line(
            pid: str, measure: str, segment: str, susep: float, ia_val: float, tol_pct: float
        ) -> dict[str, Any]:
            diff_pct = (ia_val / susep - 1.0) * 100.0 if susep else None
            return {
                "period_id": pid,
                "measure": measure,
                "segment": segment,
                "susep": round(susep, 2),
                "insurance_analytics": round(ia_val, 2),
                "diff_pct": None if diff_pct is None else round(diff_pct, 3) + 0.0,
                "tolerance_pct": tol_pct,
                "ok": diff_pct is not None and abs(diff_pct) <= tol_pct,
            }

        out: list[dict[str, Any]] = []
        for pid in sorted(comps, reverse=True):
            c = comps[pid]
            if (pid, "danos") not in ours and (pid, "pessoas") not in ours:
                continue
            d_prem, d_claims = ours.get((pid, "danos"), (0.0, 0.0))
            p_prem, p_claims = ours.get((pid, "pessoas"), (0.0, 0.0))
            prem_total, prem_danos = float(c["premio_total"]), float(c["premio_danos"])
            out += [
                line(pid, "premio", "total", prem_total, d_prem + p_prem, tol_prem),
                line(pid, "premio", "danos", prem_danos, d_prem, tol_prem),
                line(pid, "premio", "pessoas", prem_total - prem_danos, p_prem, tol_prem),
            ]
            # Sinistros só onde foram lidos no painel (a página Síntese traz apenas receitas)
            if "sinistro_total" in c and "sinistro_danos" in c:
                clm_total, clm_danos = float(c["sinistro_total"]), float(c["sinistro_danos"])
                out += [
                    line(pid, "sinistro", "total", clm_total, d_claims + p_claims, tol_claims),
                    line(pid, "sinistro", "danos", clm_danos, d_claims, tol_claims),
                    line(pid, "sinistro", "pessoas", clm_total - clm_danos, p_claims, tol_claims),
                ]
        return {
            "source": ref.get("fonte"),
            "url": ref.get("url"),
            "susep_updated_at": ref.get("atualizado_pela_susep_em"),
            "consulted_at": ref.get("consultado_em"),
            "scope": ref.get("escopo"),
            "has_current_period": period_id in comps,
            "all_ok": bool(out) and all(r["ok"] for r in out),
            "rows": out,
        }

    # ------------------------------------------------------------------
    # 5. GET /api/groups_audit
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
    # 6. GET /api/notes & GET /api/audit_dfs (JSON artifacts from exports/)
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
        payload = self._read_export_json(
            "audit_dfs_reconciliation.json",
            {
                "status": "pending",
                "summary": {},
                "entities": [],
                "rows": [],
                "message": "Arquivo exports/audit_dfs_reconciliation.json ainda nao foi gerado.",
            },
        )
        # Conferência das maiores seguradoras do ranking com as DFs do repositório da SUSEP
        # (gerada por audit/conciliar_dfs_susep.py).
        ranking = self._read_export_json("audit_dfs_ranking.json", {})
        if ranking:
            payload = {**payload, "ranking_check": ranking}
        # Mesma conferência para previdência e resseguradores locais (--segmento)
        for key, name in (("pension_check", "audit_dfs_previdencia.json"), ("reinsurance_check", "audit_dfs_resseguro.json")):
            extra = self._read_export_json(name, {})
            if extra:
                payload = {**payload, key: extra}
        return payload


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
                lob_group = _normalize_lob_group(_param("lob_group", ""))
                coramo = _param("coramo", "")
                basis = _normalize_basis(_param("basis", "gross"))
                window = normalize_window(_param("window", "ytd"))
                body = self.server.warehouse.cached_json_bytes(
                    ("overview", period, year, group_mode, lob_group, coramo, basis, window),
                    lambda: self.server.warehouse.get_overview(
                        period=period,
                        year=year,
                        group_mode=group_mode,
                        lob_group=lob_group,
                        coramo=coramo,
                        basis=basis,
                        window=window,
                    ),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path in ("/api/pension", "/api/reinsurance"):
                period = _param("period", "")
                year = _opt_int_param("year")
                group_mode = "as_reported" if _param("group_mode", "curated") == "as_reported" else "curated"
                window = normalize_window(_param("window", "ytd"))
                fn = get_pension if path == "/api/pension" else get_reinsurance
                wh = self.server.warehouse
                body = wh.cached_json_bytes(
                    (path, period, year, group_mode, window),
                    lambda: fn(wh, period=period, year=year, group_mode=group_mode, window=window),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path == "/api/market":
                period = _param("period", "")
                year = _opt_int_param("year")
                group_mode = "as_reported" if _param("group_mode", "curated") == "as_reported" else "curated"
                window = normalize_window(_param("window", "ytd"))
                wh = self.server.warehouse
                body = wh.cached_json_bytes(
                    (path, period, year, group_mode, window),
                    lambda: get_market(wh, period=period, year=year, group_mode=group_mode, window=window),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path == "/api/regions":
                period = _param("period", "")
                segment = _param("segment", "mercado") or "mercado"
                window = normalize_window(_param("window", "ytd"))
                wh = self.server.warehouse
                body = wh.cached_json_bytes(
                    (path, period, segment, window),
                    lambda: get_regions(wh, period=period, segment=segment, window=window),
                )
                self._send_json_bytes(body, head_only=head_only)
                return

            if path == "/api/entity":
                period = _param("period", "")
                year = _opt_int_param("year")
                coenti = _param("coenti", "")
                compare_coenti = _param("compare_coenti", "")
                basis = _normalize_basis(_param("basis", "gross"))
                window = normalize_window(_param("window", "ytd"))
                norm_key = _normalize_coenti(coenti)
                norm_cmp = _normalize_coenti(compare_coenti)
                if norm_key:
                    self.server.warehouse._ensure_fresh_caches()
                    cache_key = ("entity", norm_key, norm_cmp, period, year, basis, window)
                    with self.server.warehouse._cache_lock:
                        cached_ent = self.server.warehouse._json_cache.get(cache_key)
                    if cached_ent is not None:
                        self._send_json_bytes(cached_ent, head_only=head_only)
                        return
                    entity_data_check = self.server.warehouse.get_entity(
                        coenti=norm_key,
                        compare_coenti=norm_cmp,
                        period=period,
                        year=year,
                        basis=basis,
                        window=window,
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
                    compare_coenti=norm_cmp,
                    period=period,
                    year=year,
                    basis=basis,
                    window=window,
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

            if path == "/api/validations":
                period = _param("period", "")
                year = _opt_int_param("year")
                window = normalize_window(_param("window", "ytd"))
                self._send_json(
                    self.server.warehouse.get_validations(period=period, year=year, window=window),
                    head_only=head_only,
                )
                return

            if path == "/api/susep_gate":
                from dashboard.susep_gate import run_susep_gate

                wh = self.server.warehouse
                body = wh.cached_json_bytes(("susep_gate",), lambda: run_susep_gate(wh))
                self._send_json_bytes(body, head_only=head_only)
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
