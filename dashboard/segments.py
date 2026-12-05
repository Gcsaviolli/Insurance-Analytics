"""API of the Previdência and Resseguro segments (Fase 5).

Each function returns one self-contained answer for one reference period, so the public
(static) site can save it as a single file per period and group mode, like /api/overview.

Rules:
- SES flows are monthly. A period sums the months of its window (dashboard/windows.py):
  January to the reference month (YTD, default), the reference month alone, or the last
  12 months. The prior-year figure is the same window one year earlier.
- Stocks (reserves, participants, beneficiaries) are read at the reference month and never
  summed over months.
- Previdência has no income statement here: the DRE of companies that sell insurance and
  pension plans stays whole under Seguros (decision of 05/12/2026).
"""

from __future__ import annotations

import math
from typing import Any

from dashboard.reconciliation import pension_reconciliation, reinsurance_reconciliation
from dashboard.windows import shift_months, window_payload, window_spec

PRODUCTS = ("VGBL", "PGBL", "TRAD")
PRODUCT_LABEL = {"VGBL": "VGBL", "PGBL": "PGBL", "TRAD": "Tradicional"}
TREND_MONTHS = 24


def _f(v: Any) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(x) or math.isinf(x) else x


def _r(v: Any, d: int = 2) -> float | None:
    if v is None:
        return None
    x = _f(v)
    return round(x, d)


def _pct(num: float | None, den: float | None, d: int = 2) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    return round(num / den * 100.0, d)


def _yoy(cur: float | None, prior: float | None) -> float | None:
    if cur is None or prior is None or prior <= 0:
        return None
    return round((cur - prior) / prior * 100.0, 2)


def _signed_yoy(cur: float | None, prior: float | None) -> float | None:
    if cur is None or prior is None or prior == 0:
        return None
    return round((cur - prior) / abs(prior) * 100.0, 2)


def _window(period: dict[str, Any], window: str = "ytd") -> tuple[int, int, int, int, int]:
    """(start, end, prior_start, prior_end, ref) anomes of a period for `window` (ytd, month, 12m)."""
    w = window_spec(period, window)
    return (
        w["start_anomes"],
        w["end_anomes"],
        w["prior_start_anomes"],
        w["prior_end_anomes"],
        w["ref_anomes"],
    )


_shift_months = shift_months


def _group_of(dim: dict[str, dict[str, str]], coenti: str, mode: str) -> tuple[str, str]:
    info = dim.get(coenti) or {}
    if mode == "as_reported":
        gid = info.get("official_cogrupo") or "99999"
        name = info.get("official_nogrupo") or "NAO INFORMADO"
        if gid in ("", "99999", "0") or name.upper() in ("", "NAO INFORMADO", "INDEPENDENTE"):
            return f"IND_{coenti}", info.get("entity_name") or f"ENTIDADE {coenti}"
        return gid, name
    return info.get("resolved_group_id") or f"IND_{coenti}", info.get(
        "resolved_group_name"
    ) or info.get("entity_name") or f"ENTIDADE {coenti}"


def _name_of(dim: dict[str, dict[str, str]], names: dict[str, str], coenti: str) -> str:
    info = dim.get(coenti) or {}
    return info.get("entity_name") or names.get(coenti) or f"ENTIDADE {coenti}"


def _cia_names(cur: Any) -> dict[str, str]:
    try:
        rows = cur.execute(
            "SELECT LPAD(TRIM(CAST(coenti AS VARCHAR)), 5, '0'), MAX(TRIM(noenti)) FROM bronze.ses_cias GROUP BY 1"
        ).fetchall()
    except Exception:  # noqa: BLE001 - optional table
        return {}
    return {str(r[0]): str(r[1]) for r in rows if r[1]}


def _lob_group_names(cur: Any) -> dict[str, str]:
    """Names as the insurance panel shows them (dim_lines_of_business), then SES for 19 to 21."""
    names: dict[str, str] = {}
    for sql in (
        "SELECT lob_group_code, MAX(lob_group_name) FROM gold.dim_lines_of_business GROUP BY 1",
        "SELECT LPAD(TRIM(CAST(gracodigo AS VARCHAR)), 2, '0'), MAX(TRIM(granome)) FROM bronze.ses_gruposramos GROUP BY 1",
    ):
        try:
            for code, name in cur.execute(sql).fetchall():
                if code and name:
                    names.setdefault(str(code), str(name))
        except Exception:  # noqa: BLE001, S112 - optional table
            continue
    return names


def _lob_label(names: dict[str, str], code: str) -> str:
    name = names.get(code)
    if not name:
        return f"{code} - Grupo {code}"
    return name if name[:2].isdigit() else f"{code} - {name}"


def _period_payload(period: dict[str, Any], window: str = "ytd") -> dict[str, Any]:
    return {
        "period": period["period_id"],
        "period_label": period.get("label"),
        "year": int(period["year"]),
        "ref_month": str(period["ref_month"]),
        "prior_period": f"{int(period['year']) - 1}-{str(period['ref_month']).zfill(2)}",
        **window_payload(window_spec(period, window)),
    }


# ---------------------------------------------------------------------------------------
# Previdência
# ---------------------------------------------------------------------------------------
FLOW = ("contributions", "benefits", "surrenders", "portability_d", "portability_r")
STOCK = ("reserves", "reserves_pmbc", "reserves_other", "participants", "beneficiaries")


def _pension_rows(cur: Any, start: int, end: int) -> dict[tuple[str, str], dict[str, float]]:
    rows = cur.execute(
        f"""
        SELECT coenti, product,
               {", ".join(f"SUM({c})" for c in FLOW)},
               {", ".join(f"SUM(CASE WHEN anomes = ? THEN {c} ELSE 0 END)" for c in STOCK)}
        FROM gold.gold_pension_monthly
        WHERE anomes BETWEEN ? AND ?
        GROUP BY 1, 2
        """,
        [*([end] * len(STOCK)), start, end],
    ).fetchall()
    out: dict[tuple[str, str], dict[str, float]] = {}
    for r in rows:
        vals = [_f(x) for x in r[2:]]
        out[(str(r[0]), str(r[1]))] = dict(zip(FLOW + STOCK, vals))
    return out


def _pension_metrics(acc: dict[str, float]) -> dict[str, Any]:
    c = acc.get("contributions", 0.0)
    s = acc.get("surrenders", 0.0)
    b = acc.get("benefits", 0.0)
    return {
        "contributions": _r(c),
        "surrenders": _r(s),
        "benefits": _r(b),
        "net_flow": _r(c - s - b),
        "portability_r": _r(acc.get("portability_r", 0.0)),
        "portability_d": _r(acc.get("portability_d", 0.0)),
        # PMBAC (fundos) de VGBL e PGBL. PMBC e outras provisões só existem por produto no
        # VGBL (ses_provramos). O total soma as três.
        "reserves": _r(acc.get("reserves", 0.0)),
        "reserves_pmbc": _r(acc.get("reserves_pmbc", 0.0)),
        "reserves_other": _r(acc.get("reserves_other", 0.0)),
        "reserves_total": _r(
            acc.get("reserves", 0.0) + acc.get("reserves_pmbc", 0.0) + acc.get("reserves_other", 0.0)
        ),
        "portability_net": _r(acc.get("portability_r", 0.0) - acc.get("portability_d", 0.0)),
        "participants": _r(acc.get("participants", 0.0), 0),
        "beneficiaries": _r(acc.get("beneficiaries", 0.0), 0),
        "surrender_rate_pct": _pct(s, c),
    }


def _add(acc: dict[str, float], vals: dict[str, float]) -> None:
    for k, v in vals.items():
        acc[k] = acc.get(k, 0.0) + v


def get_pension(
    wh: Any,
    period: str = "",
    year: int | None = None,
    group_mode: str = "curated",
    window: str = "ytd",
) -> dict[str, Any]:
    mode = "as_reported" if group_mode == "as_reported" else "curated"
    cur = wh.cursor()
    p = wh._resolve_period(cur, period=period, year=year)
    win = window_spec(p, window)["window"]
    start, end, pstart, pend, ref = _window(p, win)
    dim = wh._get_entity_dim_map(cur)
    names = _cia_names(cur)

    now = _pension_rows(cur, start, end)
    prior = _pension_rows(cur, pstart, pend)
    # Saldo do mês anterior ao início da janela (dezembro do ano anterior no acumulado no ano):
    # ponto de partida da variação das provisões
    dec = shift_months(start, 1)
    dec_rows = _pension_rows(cur, dec, dec)

    def by(
        keyfn: Any, data: dict[tuple[str, str], dict[str, float]]
    ) -> dict[Any, dict[str, float]]:
        out: dict[Any, dict[str, float]] = {}
        for (coenti, product), vals in data.items():
            _add(out.setdefault(keyfn(coenti, product), {}), vals)
        return out

    market = by(lambda c, pr: "all", now).get("all", {})
    market_prior = by(lambda c, pr: "all", prior).get("all", {})
    prod_now = by(lambda c, pr: pr, now)
    prod_prior = by(lambda c, pr: pr, prior)
    ent_now = by(lambda c, pr: c, now)
    ent_prior = by(lambda c, pr: c, prior)
    ent_prod = {(c, pr): v for (c, pr), v in now.items()}
    market_dec = by(lambda c, pr: "all", dec_rows).get("all", {})
    prod_dec = by(lambda c, pr: pr, dec_rows)
    ent_dec = by(lambda c, pr: c, dec_rows)

    def bridge(acc: dict[str, float], acc_dec: dict[str, float]) -> dict[str, Any]:
        """Ponte da previdência: fluxos da janela e variação do PMBAC desde o mês anterior a ela."""
        c = acc.get("contributions", 0.0)
        s_ = acc.get("surrenders", 0.0)
        b = acc.get("benefits", 0.0)
        port = acc.get("portability_r", 0.0) - acc.get("portability_d", 0.0)
        res_open = acc_dec.get("reserves", 0.0)
        res_close = acc.get("reserves", 0.0)
        net_port = c - s_ - b + port
        return {
            "contributions": _r(c),
            "surrenders": _r(-s_),
            "benefits": _r(-b),
            "net_flow": _r(c - s_ - b),
            "portability_net": _r(port),
            "net_flow_with_portability": _r(net_port),
            "reserves_open": _r(res_open),
            "reserves_close": _r(res_close),
            "reserves_change": _r(res_close - res_open),
            "reserves_other_change": _r(res_close - res_open - net_port),
            "dec_anomes": dec,
        }

    tot_c = market.get("contributions", 0.0)
    tot_res = market.get("reserves", 0.0)

    kpis = _pension_metrics(market)
    kpis.update(
        {
            "contributions_yoy_pct": _yoy(
                market.get("contributions"), market_prior.get("contributions")
            ),
            "surrenders_yoy_pct": _yoy(market.get("surrenders"), market_prior.get("surrenders")),
            "reserves_yoy_pct": _yoy(market.get("reserves"), market_prior.get("reserves")),
            "net_flow_prior": _r(
                market_prior.get("contributions", 0.0)
                - market_prior.get("surrenders", 0.0)
                - market_prior.get("benefits", 0.0)
            ),
            "portability_volume": _r(
                (market.get("portability_r", 0.0) + market.get("portability_d", 0.0)) / 2.0
            ),
            "companies_count": sum(
                1
                for v in ent_now.values()
                if v.get("contributions", 0.0) > 0.5 or v.get("reserves", 0.0) > 0.5
            ),
        }
    )
    kpis["net_flow_yoy_pct"] = _signed_yoy(kpis["net_flow"], kpis["net_flow_prior"])
    kpis["reserves_total_yoy_pct"] = _yoy(
        market.get("reserves", 0.0) + market.get("reserves_pmbc", 0.0) + market.get("reserves_other", 0.0),
        market_prior.get("reserves", 0.0)
        + market_prior.get("reserves_pmbc", 0.0)
        + market_prior.get("reserves_other", 0.0),
    )
    kpis["benefits_yoy_pct"] = _yoy(market.get("benefits"), market_prior.get("benefits"))
    kpis["bridge"] = bridge(market, market_dec)

    by_product = []
    for pr in PRODUCTS:
        vals = prod_now.get(pr, {})
        row = {"product": pr, "label": PRODUCT_LABEL[pr], **_pension_metrics(vals)}
        row["share_contributions_pct"] = _pct(vals.get("contributions", 0.0), tot_c)
        row["share_reserves_pct"] = _pct(vals.get("reserves", 0.0), tot_res)
        row["contributions_yoy_pct"] = _yoy(
            vals.get("contributions"), prod_prior.get(pr, {}).get("contributions")
        )
        row["reserves_yoy_pct"] = _yoy(vals.get("reserves"), prod_prior.get(pr, {}).get("reserves"))
        row["surrenders_yoy_pct"] = _yoy(
            vals.get("surrenders"), prod_prior.get(pr, {}).get("surrenders")
        )
        row["bridge"] = bridge(vals, prod_dec.get(pr, {}))
        by_product.append(row)

    entities = []
    for coenti, vals in ent_now.items():
        if (
            vals.get("contributions", 0.0) <= 0.5
            and vals.get("reserves", 0.0) <= 0.5
            and vals.get("surrenders", 0.0) <= 0.5
        ):
            continue
        gid, gname = _group_of(dim, coenti, mode)
        row = {
            "coenti": coenti,
            "entity_name": _name_of(dim, names, coenti),
            "group_id": gid,
            "group_name": gname,
        }
        row.update(_pension_metrics(vals))
        row["share_contributions_pct"] = _pct(vals.get("contributions", 0.0), tot_c)
        row["share_reserves_pct"] = _pct(vals.get("reserves", 0.0), tot_res)
        row["contributions_yoy_pct"] = _yoy(
            vals.get("contributions"), ent_prior.get(coenti, {}).get("contributions")
        )
        row["reserves_yoy_pct"] = _yoy(
            vals.get("reserves"), ent_prior.get(coenti, {}).get("reserves")
        )
        row["bridge"] = bridge(vals, ent_dec.get(coenti, {}))
        row["products"] = {
            pr: _pension_metrics(ent_prod.get((coenti, pr), {}))
            for pr in PRODUCTS
            if (coenti, pr) in ent_prod
        }
        entities.append(row)
    entities.sort(key=lambda r: -(r["contributions"] or 0.0))

    groups: dict[str, dict[str, Any]] = {}
    for e in entities:
        g = groups.setdefault(
            e["group_id"],
            {
                "group_id": e["group_id"],
                "group_name": e["group_name"],
                "members": 0,
                "_acc": {},
                "_prior": {},
            },
        )
        g["members"] += 1
        _add(g["_acc"], ent_now.get(e["coenti"], {}))
        _add(g["_prior"], ent_prior.get(e["coenti"], {}))
    ranking_groups = []
    for g in groups.values():
        row = {
            "group_id": g["group_id"],
            "group_name": g["group_name"],
            "members": g["members"],
            **_pension_metrics(g["_acc"]),
        }
        row["share_contributions_pct"] = _pct(g["_acc"].get("contributions", 0.0), tot_c)
        row["share_reserves_pct"] = _pct(g["_acc"].get("reserves", 0.0), tot_res)
        row["contributions_yoy_pct"] = _yoy(
            g["_acc"].get("contributions"), g["_prior"].get("contributions")
        )
        ranking_groups.append(row)
    ranking_groups.sort(key=lambda r: -(r["contributions"] or 0.0))

    # Monthly trend: last 24 months up to the reference month
    tstart = _shift_months(ref, TREND_MONTHS - 1)
    trend_rows = cur.execute(
        """
        SELECT anomes, product, SUM(contributions), SUM(surrenders), SUM(benefits), SUM(reserves)
        FROM gold.gold_pension_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 1
        """,
        [tstart, ref],
    ).fetchall()
    trend: dict[int, dict[str, Any]] = {}
    for anomes, pr, c, s, b, res in trend_rows:
        t = trend.setdefault(
            int(anomes),
            {
                "anomes": int(anomes),
                "contributions": 0.0,
                "surrenders": 0.0,
                "benefits": 0.0,
                "reserves": 0.0,
            },
        )
        t[f"contributions_{pr}"] = _r(c)
        t["contributions"] += _f(c)
        t["surrenders"] += _f(s)
        t["benefits"] += _f(b)
        t["reserves"] += _f(res)
    monthly_trend = []
    for t in sorted(trend.values(), key=lambda x: x["anomes"]):
        t["net_flow"] = t["contributions"] - t["surrenders"] - t["benefits"]
        monthly_trend.append({k: (_r(v) if isinstance(v, float) else v) for k, v in t.items()})

    # Per company series (Entity tab)
    ent_series_rows = cur.execute(
        """
        SELECT coenti, anomes, SUM(contributions), SUM(surrenders), SUM(benefits), SUM(reserves)
        FROM gold.gold_pension_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 2
        """,
        [tstart, ref],
    ).fetchall()
    keep = {e["coenti"] for e in entities}
    entity_monthly: dict[str, list[list[float]]] = {}
    for coenti, anomes, c, s, b, res in ent_series_rows:
        if str(coenti) in keep:
            entity_monthly.setdefault(str(coenti), []).append(
                [int(anomes), _r(c), _r(s), _r(b), _r(res)]
            )

    uf_rows = cur.execute(
        """
        SELECT uf, product, SUM(contributions) FROM gold.gold_pension_uf_monthly
        WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2
        """,
        [start, end],
    ).fetchall()
    uf_acc: dict[str, dict[str, float]] = {}
    for uf, pr, c in uf_rows:
        d = uf_acc.setdefault(str(uf), {"PGBL": 0.0, "TRAD": 0.0})
        d[str(pr)] = d.get(str(pr), 0.0) + _f(c)
    uf_total = sum(v["PGBL"] + v["TRAD"] for v in uf_acc.values())
    by_uf = sorted(
        (
            {
                "uf": uf,
                "contributions": _r(v["PGBL"] + v["TRAD"]),
                "pgbl": _r(v["PGBL"]),
                "trad": _r(v["TRAD"]),
                "share_pct": _pct(v["PGBL"] + v["TRAD"], uf_total),
            }
            for uf, v in uf_acc.items()
        ),
        key=lambda r: -(r["contributions"] or 0.0),
    )

    return {
        "segment": "pension",
        "filters": {"period": p["period_id"], "group_mode": mode, "window": win},
        **_period_payload(p, win),
        "kpis": kpis,
        # Conferência contra a SUSEP: sempre no acumulado no ano
        "susep_reconciliation": pension_reconciliation(cur, p["period_id"]),
        "by_product": by_product,
        "ranking_entities": entities,
        "ranking_groups": ranking_groups,
        "monthly_trend": monthly_trend,
        "entity_monthly_columns": ["anomes", "contributions", "surrenders", "benefits", "reserves"],
        "entity_monthly": entity_monthly,
        "by_uf": by_uf,
    }


# ---------------------------------------------------------------------------------------
# Resseguro
# ---------------------------------------------------------------------------------------
OPS = (
    "issued_premium",
    "earned_premium",
    "retro_premium",
    "retro_expense",
    "retained_premium",
    "incurred_claims",
    "retro_revenue",
    "retained_claims",
    "acquisition_costs",
)
CESS = ("ceded", "recovered", "commission", "brokerage")


def _reinsurer_ops(cur: Any, start: int, end: int) -> dict[tuple[str, str], dict[str, float]]:
    rows = cur.execute(
        f"""
        SELECT coenti, lob_group_code, {", ".join(f"SUM({c})" for c in OPS)}
        FROM gold.gold_reinsurer_operations_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2
        """,
        [start, end],
    ).fetchall()
    return {(str(r[0]), str(r[1])): dict(zip(OPS, (_f(x) for x in r[2:]))) for r in rows}


def _cessions(cur: Any, start: int, end: int) -> dict[tuple[str, str, str], dict[str, float]]:
    rows = cur.execute(
        f"""
        SELECT coenti, cession_type, lob_group_code, {", ".join(f"SUM({c})" for c in CESS)}
        FROM gold.gold_reinsurance_cessions_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2, 3
        """,
        [start, end],
    ).fetchall()
    return {
        (str(r[0]), str(r[1]), str(r[2])): dict(zip(CESS, (_f(x) for x in r[3:]))) for r in rows
    }


def _dre_reinsurers(
    cur: Any, period_id: str, wh: Any = None, window: str = "ytd"
) -> dict[str, dict[str, float | None]]:
    rows = cur.execute(
        """
        SELECT coenti, dre_technical_result, dre_technical_post_da_do_trib, dre_admin_expenses_da,
               dre_tax_expenses, dre_other_operational_do, dre_financial_result, dre_net_income,
               equity, avg_equity, pla, cmr, solvency_ratio, roi_annualized_pct, annualization_factor
        FROM gold.gold_dre_entity_periods
        WHERE entity_reporting_type = 'REINSURER' AND period_id = ?
        """,
        [period_id],
    ).fetchall()
    cols = (
        "technical_result",
        "technical_after_expenses",
        "admin_expenses",
        "tax_expenses",
        "other_operating",
        "financial_result",
        "net_income",
        "equity",
        "avg_equity",
        "pla",
        "cmr",
        "solvency_ratio",
        "roe_pct",
        "annualization_factor",
    )
    out = {
        str(r[0]): {c: (None if v is None else _f(v)) for c, v in zip(cols, r[1:])} for r in rows
    }
    if window != "ytd" and wh is not None:
        # Fluxos da janela a partir do YTD do Quadro 23. Saldos ficam no mês de referência.
        win_map = wh._get_dre_period_map(cur, period_id, window)
        flow = {
            "technical_result": "dre_technical_result",
            "technical_after_expenses": "dre_technical_post_da_do_trib",
            "admin_expenses": "dre_admin_expenses_da",
            "tax_expenses": "dre_tax_expenses",
            "other_operating": "dre_other_operational_do",
            "financial_result": "dre_financial_result",
            "net_income": "dre_net_income",
            "avg_equity": "avg_equity",
            "roe_pct": "roi_annualized_pct",
            "annualization_factor": "annualization_factor",
        }
        for coenti, d in out.items():
            rec = win_map.get(coenti)
            if rec is None:
                continue
            for k, src in flow.items():
                v = rec.get(src)
                d[k] = None if v is None else _f(v)
    return out


def _ops_metrics(o: dict[str, float], dre: dict[str, float | None] | None = None) -> dict[str, Any]:
    earned = o.get("earned_premium", 0.0)
    ret_earned = earned - o.get("retro_expense", 0.0)
    out = {
        "issued_premium": _r(o.get("issued_premium", 0.0)),
        "earned_premium": _r(earned),
        "retro_premium": _r(o.get("retro_premium", 0.0)),
        "retained_premium": _r(o.get("retained_premium", 0.0)),
        "retained_earned_premium": _r(ret_earned),
        "incurred_claims": _r(o.get("incurred_claims", 0.0)),
        "retained_claims": _r(o.get("retained_claims", 0.0)),
        "acquisition_costs": _r(o.get("acquisition_costs", 0.0)),
        "retention_pct": _pct(o.get("retained_premium", 0.0), o.get("issued_premium", 0.0)),
        "loss_ratio_pct": _pct(o.get("incurred_claims", 0.0), earned),
        "retained_loss_ratio_pct": _pct(o.get("retained_claims", 0.0), ret_earned),
    }
    if dre is not None:
        tech_after = dre.get("technical_after_expenses")
        out.update(
            {
                "technical_result": _r(dre.get("technical_result")),
                "admin_expenses": _r(dre.get("admin_expenses")),
                "financial_result": _r(dre.get("financial_result")),
                "net_income": _r(dre.get("net_income")),
                "equity": _r(dre.get("equity")),
                "roe_pct": _r(dre.get("roe_pct")),
                "solvency_ratio": _r(dre.get("solvency_ratio"), 4),
                "pla": _r(dre.get("pla")),
                "cmr": _r(dre.get("cmr")),
                # Combined ratio: everything that is not premium, before financial result,
                # over retained earned premium (100% minus the technical margin after expenses).
                "combined_ratio_pct": (
                    round((ret_earned - tech_after) / ret_earned * 100.0, 2)
                    if tech_after is not None and ret_earned > 0
                    else None
                ),
            }
        )
    return out


def _cess_metrics(c: dict[str, float]) -> dict[str, Any]:
    ceded = c.get("ceded", 0.0)
    return {
        "ceded": _r(ceded),
        "recovered": _r(c.get("recovered", 0.0)),
        "commission": _r(c.get("commission", 0.0)),
        "brokerage": _r(c.get("brokerage", 0.0)),
        "recovery_rate_pct": _pct(c.get("recovered", 0.0), ceded),
        "commission_rate_pct": _pct(c.get("commission", 0.0), ceded),
        "brokerage_rate_pct": _pct(c.get("brokerage", 0.0), ceded),
    }


def _dre_ladders(
    wh: Any, cur: Any, period_id: str, prior_id: str, coentis: set[str], window: str = "ytd"
) -> dict[str, dict[str, Any]]:
    """DRE do Quadro 23 por companhia, com as mesmas chaves da DRE da aba Entity de Seguros."""
    from dashboard.server import _build_dre_and_roi_fields  # noqa: PLC0415 - evita import circular

    try:
        now = wh._get_dre_period_map(cur, period_id, window)
        prior = wh._get_dre_period_map(cur, prior_id, window)
    except Exception:  # noqa: BLE001 - tabela opcional em bases antigas
        return {}
    out: dict[str, dict[str, Any]] = {}
    for c in coentis:
        rec = now.get(c)
        if rec is None:
            continue
        b = _build_dre_and_roi_fields(rec, prior.get(c))
        out[c] = {
            **b["dre_ladder"],
            "roi_annualized_pct": b["roi_annualized_pct"],
            "avg_equity": b["avg_equity"],
            "_prior": prior.get(c),
        }
    return out


DRE_SUM_KEYS = (
    "dre_technical_result",
    "dre_other_operational_do",
    "dre_admin_expenses_da",
    "dre_tax_expenses",
    "dre_technical_post_da_do_trib",
    "dre_financial_result",
    "dre_equity_result",
    "dre_financial_and_equity_result",
    "dre_operating_result",
    "dre_lair",
    "dre_income_taxes_and_part",
    "dre_net_income",
)


def _sum_ladders(ladders: list[dict[str, Any]], ann: float) -> dict[str, Any]:
    out: dict[str, Any] = {k: 0.0 for k in DRE_SUM_KEYS}
    p_tech = 0.0
    p_net = 0.0
    eq = 0.0
    for lad in ladders:
        for k in DRE_SUM_KEYS:
            out[k] += _f(lad.get(k))
        pr = lad.get("_prior") or {}
        p_tech += _f(pr.get("dre_technical_result"))
        p_net += _f(pr.get("dre_net_income"))
        eq += _f(lad.get("avg_equity"))
    out = {k: _r(v) for k, v in out.items()}
    out["dre_technical_result_yoy_pct"] = _signed_yoy(out["dre_technical_result"], p_tech)
    out["dre_net_income_yoy_pct"] = _signed_yoy(out["dre_net_income"], p_net)
    out["roi_annualized_pct"] = _pct(_f(out["dre_net_income"]) * ann, eq) if eq > 0 else None
    return out


def _reinsurer_opening(o: dict[str, float]) -> dict[str, Any]:
    """Abertura do resultado técnico de um ressegurador local, nas chaves da DRE de Seguros.

    Para o ressegurador, o resseguro cedido é a retrocessão: despesa com retrocessão menos
    sinistros recuperados da retrocessão.
    """
    earned = o.get("earned_premium", 0.0)
    incurred = o.get("incurred_claims", 0.0)
    retro_exp = o.get("retro_expense", 0.0)
    retro_rec = incurred - o.get("retained_claims", 0.0)
    return {
        "q23_seg_issued_premium": _r(o.get("issued_premium", 0.0)),
        "q23_seg_earned_premium": _r(earned),
        "q23_seg_claims": _r(-incurred),
        "q23_seg_acquisition": _r(-o.get("acquisition_costs", 0.0)),
        "q23_seg_reinsurance_net": _r(retro_rec - retro_exp),
        "q23_seg_ceded_gross": _r(-retro_exp),
        "q23_seg_reins_commission": 0.0,
    }


def get_reinsurance(
    wh: Any,
    period: str = "",
    year: int | None = None,
    group_mode: str = "curated",
    window: str = "ytd",
) -> dict[str, Any]:
    mode = "as_reported" if group_mode == "as_reported" else "curated"
    cur = wh.cursor()
    p = wh._resolve_period(cur, period=period, year=year)
    wspec = window_spec(p, window)
    win = wspec["window"]
    start, end, pstart, pend, ref = _window(p, win)
    dim = wh._get_entity_dim_map(cur)
    names = _cia_names(cur)
    lob_names = _lob_group_names(cur)

    ops = _reinsurer_ops(cur, start, end)
    ops_prior = _reinsurer_ops(cur, pstart, pend)
    cess = _cessions(cur, start, end)
    cess_prior = _cessions(cur, pstart, pend)
    dre = _dre_reinsurers(cur, p["period_id"], wh, win)
    locals_ = set(dre) | {c for c, _ in ops}

    def sum_by(data: dict[Any, dict[str, float]], keyfn: Any) -> dict[Any, dict[str, float]]:
        out: dict[Any, dict[str, float]] = {}
        for k, v in data.items():
            kk = keyfn(k)
            if kk is None:
                continue
            _add(out.setdefault(kk, {}), v)
        return out

    # Market cessions (quadro 51 = resseguro, 51R = retrocessão)
    cess_type = sum_by(cess, lambda k: k[1])
    cess_type_prior = sum_by(cess_prior, lambda k: k[1])
    reins = cess_type.get("RESSEGURO", {})
    retro = cess_type.get("RETROCESSAO", {})
    reins_local = sum_by(
        cess, lambda k: "x" if k[1] == "RESSEGURO" and k[0] in locals_ else None
    ).get("x", {})

    # Local reinsurers: operations and DRE
    ops_ent = sum_by(ops, lambda k: k[0])
    ops_ent_prior = sum_by(ops_prior, lambda k: k[0])
    ops_all = sum_by(ops, lambda k: "x").get("x", {})
    ops_all_prior = sum_by(ops_prior, lambda k: "x").get("x", {})
    dre_all: dict[str, float] = {}
    eq_sum = 0.0
    pla_sum = 0.0
    cmr_sum = 0.0
    for d in dre.values():
        for k in (
            "technical_result",
            "technical_after_expenses",
            "admin_expenses",
            "financial_result",
            "net_income",
        ):
            dre_all[k] = dre_all.get(k, 0.0) + _f(d.get(k))
        eq_sum += _f(d.get("avg_equity"))
        pla_sum += _f(d.get("pla"))
        cmr_sum += _f(d.get("cmr"))
    ann = float(wspec["annualization_factor"])
    local_kpis = _ops_metrics(
        ops_all,
        {
            **dre_all,
            "equity": None,
            "roe_pct": None,
            "solvency_ratio": None,
            "pla": pla_sum,
            "cmr": cmr_sum,
        },
    )
    local_kpis["roe_pct"] = (
        _pct(dre_all.get("net_income", 0.0) * ann, eq_sum) if eq_sum > 0 else None
    )
    local_kpis["solvency_ratio"] = round(pla_sum / cmr_sum, 4) if cmr_sum > 0 else None
    local_kpis["reinsurers_count"] = len(
        [c for c in locals_ if ops_ent.get(c, {}).get("issued_premium", 0.0) != 0 or c in dre]
    )
    local_kpis["issued_premium_yoy_pct"] = _yoy(
        ops_all.get("issued_premium"), ops_all_prior.get("issued_premium")
    )

    kpis = {
        "ceded": _r(reins.get("ceded", 0.0)),
        "ceded_yoy_pct": _yoy(
            reins.get("ceded"), cess_type_prior.get("RESSEGURO", {}).get("ceded")
        ),
        "recovered": _r(reins.get("recovered", 0.0)),
        "recovery_rate_pct": _pct(reins.get("recovered", 0.0), reins.get("ceded", 0.0)),
        "commission_rate_pct": _pct(reins.get("commission", 0.0), reins.get("ceded", 0.0)),
        "brokerage_rate_pct": _pct(reins.get("brokerage", 0.0), reins.get("ceded", 0.0)),
        "local_share_pct": _pct(reins_local.get("ceded", 0.0), reins.get("ceded", 0.0)),
        "retro_ceded": _r(retro.get("ceded", 0.0)),
        "retro_recovered": _r(retro.get("recovered", 0.0)),
        "retro_recovery_rate_pct": _pct(retro.get("recovered", 0.0), retro.get("ceded", 0.0)),
        "cessionaires_count": len(
            {
                k[0]
                for k, v in cess.items()
                if k[1] == "RESSEGURO" and abs(v.get("ceded", 0.0)) > 0.5
            }
        ),
        "local": local_kpis,
        "commission": _r(reins.get("commission", 0.0)),
        # Ponte das cessões: o que sobra para os resseguradores depois de recuperações e comissões
        "cession_result": _r(
            reins.get("ceded", 0.0) - reins.get("recovered", 0.0) - reins.get("commission", 0.0)
        ),
        "retro_commission": _r(retro.get("commission", 0.0)),
    }
    prior_id = f"{int(p['year']) - 1}-{str(p['ref_month']).zfill(2)}"
    ladders = _dre_ladders(wh, cur, p["period_id"], prior_id, set(locals_), win)
    local_ladder = _sum_ladders(list(ladders.values()), ann)
    local_ladder.update(_reinsurer_opening(ops_all))
    local_kpis["dre_ladder"] = local_ladder

    # By group of lines
    g_cess = sum_by(cess, lambda k: (k[1], k[2]))
    g_cess_prior = sum_by(cess_prior, lambda k: (k[1], k[2]))
    g_ops = sum_by(ops, lambda k: k[1])
    codes = sorted({k[2] for k in cess} | {k[1] for k in ops})
    by_lob_group = []
    for code in codes:
        r = g_cess.get(("RESSEGURO", code), {})
        rt = g_cess.get(("RETROCESSAO", code), {})
        o = g_ops.get(code, {})
        if (
            abs(r.get("ceded", 0.0)) < 0.5
            and abs(rt.get("ceded", 0.0)) < 0.5
            and abs(o.get("issued_premium", 0.0)) < 0.5
        ):
            continue
        row = {"code": code, "name": _lob_label(lob_names, code), **_cess_metrics(r)}
        row["share_pct"] = _pct(r.get("ceded", 0.0), reins.get("ceded", 0.0))
        row["ceded_yoy_pct"] = _yoy(
            r.get("ceded"), g_cess_prior.get(("RESSEGURO", code), {}).get("ceded")
        )
        row["retro_ceded"] = _r(rt.get("ceded", 0.0))
        row["retro_recovered"] = _r(rt.get("recovered", 0.0))
        lo = _ops_metrics(o)
        row["local_issued_premium"] = lo["issued_premium"]
        row["local_loss_ratio_pct"] = lo["loss_ratio_pct"]
        row["local_retained_loss_ratio_pct"] = lo["retained_loss_ratio_pct"]
        by_lob_group.append(row)
    by_lob_group.sort(key=lambda r: -(r["ceded"] or 0.0))

    # Cessionárias (receiving reinsurers): local and foreign
    c_ent = sum_by(cess, lambda k: (k[0], k[1]))
    c_ent_prior = sum_by(cess_prior, lambda k: (k[0], k[1]))
    tot_ceded = reins.get("ceded", 0.0)
    cessionaires = []
    for coenti in sorted({k[0] for k in cess}):
        r = c_ent.get((coenti, "RESSEGURO"), {})
        rt = c_ent.get((coenti, "RETROCESSAO"), {})
        if (
            abs(r.get("ceded", 0.0)) < 0.5
            and abs(rt.get("ceded", 0.0)) < 0.5
            and abs(r.get("recovered", 0.0)) < 0.5
        ):
            continue
        gid, gname = _group_of(dim, coenti, mode)
        row = {
            "coenti": coenti,
            "entity_name": _name_of(dim, names, coenti),
            "group_id": gid,
            "group_name": gname,
            "is_local": coenti in locals_,
            **_cess_metrics(r),
            "retro_ceded": _r(rt.get("ceded", 0.0)),
            "retro_recovered": _r(rt.get("recovered", 0.0)),
        }
        row["share_pct"] = _pct(r.get("ceded", 0.0), tot_ceded)
        row["ceded_yoy_pct"] = _yoy(
            r.get("ceded"), c_ent_prior.get((coenti, "RESSEGURO"), {}).get("ceded")
        )
        row["cession_result"] = _r(
            r.get("ceded", 0.0) - r.get("recovered", 0.0) - r.get("commission", 0.0)
        )
        row["by_lob_group"] = sorted(
            (
                {"code": k[2], "name": _lob_label(lob_names, k[2]), **_cess_metrics(v)}
                for k, v in cess.items()
                if k[0] == coenti and k[1] == "RESSEGURO" and abs(v.get("ceded", 0.0)) > 0.5
            ),
            key=lambda x: -(x["ceded"] or 0.0),
        )
        cessionaires.append(row)
    cessionaires.sort(key=lambda r: -(r["ceded"] or 0.0))

    # Local reinsurers ranking (with DRE)
    tot_issued = ops_all.get("issued_premium", 0.0)
    reinsurers = []
    for coenti in sorted(locals_):
        o = ops_ent.get(coenti, {})
        d = dre.get(coenti)
        if not o and d is None:
            continue
        gid, gname = _group_of(dim, coenti, mode)
        row = {
            "coenti": coenti,
            "entity_name": _name_of(dim, names, coenti),
            "group_id": gid,
            "group_name": gname,
        }
        row.update(_ops_metrics(o, d or {}))
        row["share_pct"] = _pct(o.get("issued_premium", 0.0), tot_issued)
        row["issued_premium_yoy_pct"] = _yoy(
            o.get("issued_premium"), ops_ent_prior.get(coenti, {}).get("issued_premium")
        )
        rc = c_ent.get((coenti, "RESSEGURO"), {})
        row["ceded_received"] = _r(rc.get("ceded", 0.0))
        lad = dict(ladders.get(coenti) or {})
        lad.pop("_prior", None)
        lad.pop("avg_equity", None)
        lad.update(_reinsurer_opening(o))
        row["dre_ladder"] = lad if coenti in ladders else None
        row["by_lob_group"] = [
            {"code": code, "name": _lob_label(lob_names, code), **_ops_metrics(v)}
            for (c, code), v in sorted(
                ops.items(), key=lambda kv: -kv[1].get("issued_premium", 0.0)
            )
            if c == coenti and abs(v.get("issued_premium", 0.0)) > 0.5
        ]
        reinsurers.append(row)
    reinsurers.sort(key=lambda r: -(r["issued_premium"] or 0.0))

    # Groups of cessionárias (by ceded received)
    groups: dict[str, dict[str, Any]] = {}
    for row in cessionaires:
        g = groups.setdefault(
            row["group_id"],
            {
                "group_id": row["group_id"],
                "group_name": row["group_name"],
                "members": 0,
                "_c": {},
                "_p": {},
                "local": False,
            },
        )
        g["members"] += 1
        g["local"] = g["local"] or row["is_local"]
        _add(g["_c"], c_ent.get((row["coenti"], "RESSEGURO"), {}))
        _add(g["_p"], c_ent_prior.get((row["coenti"], "RESSEGURO"), {}))
    ranking_groups = []
    for g in groups.values():
        r = {
            "group_id": g["group_id"],
            "group_name": g["group_name"],
            "members": g["members"],
            "is_local": g["local"],
            **_cess_metrics(g["_c"]),
        }
        r["share_pct"] = _pct(g["_c"].get("ceded", 0.0), tot_ceded)
        r["ceded_yoy_pct"] = _yoy(g["_c"].get("ceded"), g["_p"].get("ceded"))
        ranking_groups.append(r)
    ranking_groups.sort(key=lambda r: -(r["ceded"] or 0.0))

    # Monthly trend
    tstart = _shift_months(ref, TREND_MONTHS - 1)
    trend: dict[int, dict[str, Any]] = {}
    for anomes, ctype, ceded, rec in cur.execute(
        """
        SELECT anomes, cession_type, SUM(ceded), SUM(recovered) FROM gold.gold_reinsurance_cessions_monthly
        WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2
        """,
        [tstart, ref],
    ).fetchall():
        t = trend.setdefault(int(anomes), {"anomes": int(anomes)})
        pre = "" if ctype == "RESSEGURO" else "retro_"
        t[f"{pre}ceded"] = _r(ceded)
        t[f"{pre}recovered"] = _r(rec)
    for anomes, ip, ep, ic in cur.execute(
        """
        SELECT anomes, SUM(issued_premium), SUM(earned_premium), SUM(incurred_claims)
        FROM gold.gold_reinsurer_operations_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1
        """,
        [tstart, ref],
    ).fetchall():
        t = trend.setdefault(int(anomes), {"anomes": int(anomes)})
        t["local_issued_premium"] = _r(ip)
        t["local_loss_ratio_pct"] = _pct(_f(ic), _f(ep))
    monthly_trend = [trend[k] for k in sorted(trend)]

    ent_series: dict[str, list[list[Any]]] = {}
    for coenti, anomes, ip, ep, ic in cur.execute(
        """
        SELECT coenti, anomes, SUM(issued_premium), SUM(earned_premium), SUM(incurred_claims)
        FROM gold.gold_reinsurer_operations_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 2
        """,
        [tstart, ref],
    ).fetchall():
        ent_series.setdefault(str(coenti), []).append([int(anomes), _r(ip), _pct(_f(ic), _f(ep))])

    cess_series: dict[str, list[list[Any]]] = {}
    for coenti, anomes, ceded, rec in cur.execute(
        """
        SELECT coenti, anomes, SUM(ceded), SUM(recovered) FROM gold.gold_reinsurance_cessions_monthly
        WHERE cession_type = 'RESSEGURO' AND anomes BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 2
        """,
        [tstart, ref],
    ).fetchall():
        cess_series.setdefault(str(coenti), []).append([int(anomes), _r(ceded), _r(rec)])

    return {
        "segment": "reinsurance",
        "filters": {"period": p["period_id"], "group_mode": mode, "window": win},
        **_period_payload(p, win),
        "kpis": kpis,
        # A referência da SUSEP é do acumulado no ano. Nas outras janelas não há conferência.
        "susep_reconciliation": (
            reinsurance_reconciliation(kpis, p["period_id"], cessionaires=cessionaires)
            if win == "ytd"
            else None
        ),
        "by_lob_group": by_lob_group,
        "reinsurers": reinsurers,
        "cessionaires": cessionaires,
        "ranking_groups": ranking_groups,
        "monthly_trend": monthly_trend,
        "entity_monthly_columns": ["anomes", "issued_premium", "loss_ratio_pct"],
        "entity_monthly": ent_series,
        "cessionaire_monthly_columns": ["anomes", "ceded", "recovered"],
        "cessionaire_monthly": cess_series,
    }
