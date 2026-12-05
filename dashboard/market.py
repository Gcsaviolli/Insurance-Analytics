"""Mercado Geral: receitas por segmento, como a página Síntese do Painel de Inteligência da SUSEP.

Definições (conferidas ao centavo contra o Painel em 2025-12 e 2026-09):
- Danos: Ses_seguros, premio_direto + premio_emitido_cap dos ramos fora dos grupos 09, 13 e 22.
  (premio_emitido_cap é zero nesses ramos, então Danos é o próprio prêmio direto.)
- Pessoas: Ses_seguros, premio_direto + premio_emitido_cap dos grupos 09 (Pessoas Coletivo),
  13 (Pessoas Individual) e 22 (Pessoas EFPC), sem os ramos de acumulação 0992, 0994 e 1392.
- VGBL: contribuições do VGBL (gold.gold_pension_monthly, produto VGBL).
- Previdência: contribuições do PGBL e da previdência tradicional (produtos PGBL e TRAD).
- Capitalização: Ses_dados_cap, coluna receitascap (receitas com títulos de capitalização).

Atenção: o Painel usa o prêmio direto (premio_direto), não o prêmio emitido bruto
(premio_emitido2). A diferença entre os dois é a parcela de cosseguro e ajustes, pequena no
total mas que muda a divisão entre Danos e Pessoas.

Fluxos SES são mensais. Acumulado no ano soma janeiro ao mês de referência. Doze meses somam
os 12 meses que terminam no mês de referência.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from dashboard.windows import window_label

REF_PATH = Path(__file__).resolve().parents[1] / "config" / "susep_sintese.json"

SEGMENTS = ("danos", "pessoas", "vgbl", "previdencia", "capitalizacao")
SEGMENT_LABEL = {
    "danos": ("Danos", "Property and casualty"),
    "pessoas": ("Pessoas", "Life and personal"),
    "vgbl": ("VGBL", "VGBL"),
    "previdencia": ("Previdência", "Pension (PGBL and traditional)"),
    "capitalizacao": ("Capitalização", "Capitalization bonds"),
}
PESSOAS_GROUPS = ("09", "13", "22")
ACCUMULATION_RAMOS = ("0992", "0994", "1392")
SERIES_FROM_YEAR = 2020
EVOLUTION_YEARS = 5
MONTHS_PT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _num(col: str) -> str:
    """Número de coluna SES que pode vir como texto com vírgula decimal."""
    return f"COALESCE(TRY_CAST(REPLACE(TRIM(CAST({col} AS VARCHAR)), ',', '.') AS DOUBLE), 0.0)"


def _f(v: Any) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(x) or math.isinf(x) else x


def _r(v: Any, d: int = 2) -> float | None:
    if v is None:
        return None
    return round(_f(v), d)


def _pct(num: float | None, den: float | None, d: int = 2) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    return round(num / den * 100.0, d)


def _growth(cur: float | None, prior: float | None) -> float | None:
    if cur is None or prior is None or prior <= 0:
        return None
    return round((cur - prior) / prior * 100.0, 2)


def _shift(anomes: int, n: int) -> int:
    """anomes deslocado n meses para trás."""
    y, m = divmod(anomes, 100)
    total = y * 12 + (m - 1) - n
    return (total // 12) * 100 + (total % 12) + 1


def _months(a: int, b: int) -> list[int]:
    out = []
    x = a
    while x <= b:
        out.append(x)
        x = _shift(x, -1)
    return out


def _load_ref() -> dict[str, Any]:
    try:
        return json.loads(REF_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------------------------------
def _has_table(cur: Any, schema: str, table: str) -> bool:
    try:
        return (
            cur.execute(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
                [schema, table],
            ).fetchone()[0]
            > 0
        )
    except Exception:  # noqa: BLE001
        return False


def _seguros_sql() -> str:
    pessoas = ", ".join(f"'{g}'" for g in PESSOAS_GROUPS)
    accum = ", ".join(f"'{c}'" for c in ACCUMULATION_RAMOS)
    return f"""
        SELECT TRY_CAST(TRIM(CAST(s.damesano AS VARCHAR)) AS INTEGER) AS anomes,
               LPAD(TRIM(CAST(s.coenti AS VARCHAR)), 5, '0') AS coenti,
               CASE WHEN COALESCE(lob.lob_group_code, LEFT(TRIM(s.coramo), 2)) IN ({pessoas})
                    THEN 'pessoas' ELSE 'danos' END AS seg,
               SUM({_num("s.premio_direto")} + {_num("s.premio_emitido_cap")}) AS v
        FROM bronze.ses_seguros s
        LEFT JOIN gold.dim_lines_of_business lob ON TRIM(s.coramo) = lob.coramo
        WHERE TRIM(s.coramo) NOT IN ({accum})
          AND TRY_CAST(TRIM(CAST(s.damesano AS VARCHAR)) AS INTEGER) BETWEEN ? AND ?
        GROUP BY 1, 2, 3
    """


_PENSION_SQL = """
    SELECT anomes, LPAD(TRIM(CAST(coenti AS VARCHAR)), 5, '0') AS coenti,
           CASE WHEN product = 'VGBL' THEN 'vgbl' ELSE 'previdencia' END AS seg,
           SUM(COALESCE(contributions, 0.0)) AS v
    FROM gold.gold_pension_monthly
    WHERE product IN ('VGBL', 'PGBL', 'TRAD') AND anomes BETWEEN ? AND ?
    GROUP BY 1, 2, 3
"""

_CAP_SQL = f"""
    SELECT TRY_CAST(TRIM(CAST(damesano AS VARCHAR)) AS INTEGER) AS anomes,
           LPAD(TRIM(CAST(coenti AS VARCHAR)), 5, '0') AS coenti,
           'capitalizacao' AS seg,
           SUM({_num("receitascap")}) AS v
    FROM bronze.ses_dados_cap
    WHERE TRY_CAST(TRIM(CAST(damesano AS VARCHAR)) AS INTEGER) BETWEEN ? AND ?
    GROUP BY 1, 2, 3
"""


def _load(cur: Any, start: int, end: int) -> dict[tuple[int, str, str], float]:
    """Receita por (anomes, coenti, segmento) entre start e end."""
    out: dict[tuple[int, str, str], float] = {}
    sources = (
        ("bronze", "ses_seguros", _seguros_sql()),
        ("gold", "gold_pension_monthly", _PENSION_SQL),
        ("bronze", "ses_dados_cap", _CAP_SQL),
    )
    for schema, table, sql in sources:
        if not _has_table(cur, schema, table):
            continue
        for anomes, coenti, seg, v in cur.execute(sql, [start, end]).fetchall():
            if anomes is None:
                continue
            key = (int(anomes), str(coenti), str(seg))
            out[key] = out.get(key, 0.0) + _f(v)
    return out


def _last_month(cur: Any) -> int | None:
    best = None
    for schema, table, sql in (
        ("bronze", "ses_seguros", "SELECT MAX(TRY_CAST(TRIM(CAST(damesano AS VARCHAR)) AS INTEGER)) FROM bronze.ses_seguros"),
        ("gold", "gold_pension_monthly", "SELECT MAX(anomes) FROM gold.gold_pension_monthly"),
        ("bronze", "ses_dados_cap", "SELECT MAX(TRY_CAST(TRIM(CAST(damesano AS VARCHAR)) AS INTEGER)) FROM bronze.ses_dados_cap"),
    ):
        if not _has_table(cur, schema, table):
            continue
        v = cur.execute(sql).fetchone()[0]
        if v is not None:
            best = int(v) if best is None else min(best, int(v))
    return best


_DIM_SQL = """
    SELECT COALESCE(g.coenti, e.coenti),
           COALESCE(g.entity_name, e.entity_name, 'ENTIDADE ' || COALESCE(g.coenti, e.coenti)),
           COALESCE(NULLIF(g.official_cogrupo, ''), NULLIF(e.official_cogrupo, ''), '99999'),
           COALESCE(NULLIF(g.official_nogrupo, ''), NULLIF(e.official_nogrupo, ''), 'NAO INFORMADO'),
           COALESCE(NULLIF(g.resolved_group_id, ''), 'IND_' || COALESCE(g.coenti, e.coenti)),
           COALESCE(NULLIF(g.resolved_group_name, ''), g.entity_name, e.entity_name,
                    'ENTIDADE ' || COALESCE(g.coenti, e.coenti))
    FROM main.dim_economic_groups g
    FULL OUTER JOIN gold.dim_entities e ON g.coenti = e.coenti
"""


def _dim_map(wh: Any, cur: Any) -> dict[str, dict[str, str]]:
    if hasattr(wh, "_get_entity_dim_map"):
        return wh._get_entity_dim_map(cur)
    try:
        rows = cur.execute(_DIM_SQL).fetchall()
    except Exception:  # noqa: BLE001 - group tables are optional
        return {}
    keys = ("entity_name", "official_cogrupo", "official_nogrupo", "resolved_group_id", "resolved_group_name")
    return {str(r[0]): {k: str(v) for k, v in zip(keys, r[1:])} for r in rows}


def _group_of(dim: dict[str, dict[str, str]], coenti: str, mode: str) -> tuple[str, str]:
    """Mesmo critério de dashboard/segments.py."""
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


def _cia_names(cur: Any) -> dict[str, str]:
    try:
        rows = cur.execute(
            "SELECT LPAD(TRIM(CAST(coenti AS VARCHAR)), 5, '0'), MAX(TRIM(noenti)) FROM bronze.ses_cias GROUP BY 1"
        ).fetchall()
    except Exception:  # noqa: BLE001 - optional table
        return {}
    return {str(r[0]): str(r[1]) for r in rows if r[1]}


def _parse_period(period: str) -> int | None:
    p = str(period or "").strip().replace("/", "-")
    digits = p.replace("-", "")
    if len(digits) == 6 and digits.isdigit():
        y, m = int(digits[:4]), int(digits[4:])
        if 1 <= m <= 12:
            return y * 100 + m
    return None


def _resolve_ref(wh: Any, cur: Any, period: str, year: int | None) -> int:
    ref = _parse_period(period)
    if ref is not None:
        return ref
    if hasattr(wh, "_resolve_period") and (year is not None or not period):
        try:
            p = wh._resolve_period(cur, period="", year=year)
            return int(p["year"]) * 100 + int(str(p["ref_month"]))
        except Exception:  # noqa: BLE001 - fall back to the latest month
            pass
    last = _last_month(cur)
    if last is None:
        raise ValueError("No market data found (ses_seguros, gold_pension_monthly, ses_dados_cap)")
    if year is not None:
        return min(last, int(year) * 100 + 12)
    return last


# ---------------------------------------------------------------------------------------
# Conferência
# ---------------------------------------------------------------------------------------
def _line(group: str, item: str, susep: float | None, ours: float | None, tol: float, status: str = "") -> dict[str, Any]:
    diff = None
    if susep and ours is not None:
        diff = round((ours / susep - 1.0) * 100.0, 4) + 0.0
    if not status:
        status = "ok" if diff is not None and abs(diff) <= tol else "divergente"
    return {
        "group": group,
        "item": item,
        "susep": None if susep is None else round(float(susep), 2),
        "ours": None if ours is None else round(float(ours), 2),
        "diff_pct": diff,
        "tolerance_pct": tol,
        "status": status,
    }


def market_reconciliation(kpis: dict[str, dict[str, Any]], period_id: str) -> dict[str, Any]:
    ref = _load_ref()
    comp = (ref.get("competencias") or {}).get(period_id) or {}
    tol = float(ref.get("tolerancia_pct", 0.001))
    rows: list[dict[str, Any]] = []
    blocks = (("ytd", "ytd", "Síntese, acumulado no ano"), ("month", "month", "Síntese, mês de referência"))
    for key, measure, group in blocks:
        vals = comp.get(key) or {}
        for seg in (*SEGMENTS, "total"):
            if seg not in vals:
                continue
            label = "Total" if seg == "total" else SEGMENT_LABEL[seg][0]
            rows.append(_line(group, label, vals[seg], kpis.get(seg, {}).get(measure), tol))
    checked = [r for r in rows if r["status"] in ("ok", "divergente")]
    return {
        "source": ref.get("fonte"),
        "url": ref.get("url"),
        "susep_updated_at": ref.get("atualizado_pela_susep_em"),
        "consulted_at": ref.get("consultado_em"),
        "scope": ref.get("escopo"),
        "period_id": period_id,
        "has_reference": bool(rows),
        "checked": len(checked),
        "ok": sum(1 for r in checked if r["status"] == "ok"),
        "all_ok": bool(checked) and all(r["status"] == "ok" for r in checked),
        "rows": rows,
    }


# ---------------------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------------------
def get_market(
    wh_or_con: Any,
    period: str = "",
    year: int | None = None,
    group_mode: str = "curated",
    ranking_limit: int | None = None,
    window: str = "ytd",
) -> dict[str, Any]:
    """Payload JSON da página Mercado Geral (Síntese do Painel da SUSEP).

    `wh_or_con` pode ser o ReadOnlyWarehouse do servidor ou uma conexão DuckDB (somente leitura).
    `period` no formato AAAA-MM. Sem período, usa o padrão do servidor ou o último mês com dados.
    `window` (month, ytd ou 12m) escolhe a janela do ranking de companhias e grupos. Os
    indicadores trazem as três janelas sempre.
    """
    win = {"month": "month", "mes": "month", "12m": "m12", "m12": "m12", "ltm": "m12"}.get(
        str(window or "ytd").strip().lower(), "ytd"
    )
    mode = "as_reported" if group_mode == "as_reported" else "curated"
    wh = wh_or_con
    cur = wh.cursor() if hasattr(wh, "_get_entity_dim_map") else wh
    ref = _resolve_ref(wh, cur, period, year)
    ref_year, ref_month = divmod(ref, 100)
    period_id = f"{ref_year}-{ref_month:02d}"

    load_start = min(SERIES_FROM_YEAR, ref_year - EVOLUTION_YEARS) * 100 + 1
    data = _load(cur, load_start, ref)

    # Totais de mercado por mês e segmento
    market: dict[int, dict[str, float]] = {}
    for (anomes, _coenti, seg), v in data.items():
        row = market.setdefault(anomes, {})
        row[seg] = row.get(seg, 0.0) + v

    def total(seg: str, a: int, b: int) -> float:
        out = 0.0
        for m in _months(a, b):
            row = market.get(m) or {}
            out += sum(row.values()) if seg == "total" else row.get(seg, 0.0)
        return out

    start = ref_year * 100 + 1
    windows = {
        "month": (ref, ref),
        "prev_month": (_shift(ref, 1), _shift(ref, 1)),
        "same_month_ly": (_shift(ref, 12), _shift(ref, 12)),
        "ytd": (start, ref),
        "ytd_ly": (start - 100, ref - 100),
        "m12": (_shift(ref, 11), ref),
        "m12_ly": (_shift(ref, 23), _shift(ref, 12)),
    }
    raw = {seg: {k: total(seg, a, b) for k, (a, b) in windows.items()} for seg in (*SEGMENTS, "total")}

    kpis: dict[str, dict[str, Any]] = {}
    for seg in (*SEGMENTS, "total"):
        v = raw[seg]
        pt, en = SEGMENT_LABEL.get(seg, ("Total", "Total"))
        kpis[seg] = {
            "key": seg,
            "label": pt,
            "label_en": en,
            **{k: _r(x) for k, x in v.items()},
            "share_month_pct": _pct(v["month"], raw["total"]["month"]),
            "share_ytd_pct": _pct(v["ytd"], raw["total"]["ytd"]),
            "share_m12_pct": _pct(v["m12"], raw["total"]["m12"]),
            "mom_pct": _growth(v["month"], v["prev_month"]),
            "month_yoy_pct": _growth(v["month"], v["same_month_ly"]),
            "ytd_yoy_pct": _growth(v["ytd"], v["ytd_ly"]),
            "m12_yoy_pct": _growth(v["m12"], v["m12_ly"]),
        }

    shares = {
        w: [
            {"key": s, "label": SEGMENT_LABEL[s][0], "label_en": SEGMENT_LABEL[s][1], "value": kpis[s][w],
             "share_pct": kpis[s][f"share_{w}_pct"]}
            for s in SEGMENTS
        ]
        for w in ("month", "m12", "ytd")
    }

    growth_table = [
        {
            "key": s,
            "label": kpis[s]["label"],
            "label_en": kpis[s]["label_en"],
            "month": kpis[s]["month"],
            "prev_month": kpis[s]["prev_month"],
            "mom_pct": kpis[s]["mom_pct"],
            "same_month_ly": kpis[s]["same_month_ly"],
            "month_yoy_pct": kpis[s]["month_yoy_pct"],
            "ytd": kpis[s]["ytd"],
            "ytd_ly": kpis[s]["ytd_ly"],
            "ytd_yoy_pct": kpis[s]["ytd_yoy_pct"],
            "m12": kpis[s]["m12"],
            "m12_yoy_pct": kpis[s]["m12_yoy_pct"],
        }
        for s in (*SEGMENTS, "total")
    ]

    # Evolução: por ano, acumulado no ano e 12 meses até o mês de referência de cada ano
    years = list(range(ref_year - EVOLUTION_YEARS + 1, ref_year + 1))
    evolution: dict[str, Any] = {"years": years, "ref_month": ref_month, "ytd": {}, "m12": {}}
    for s in (*SEGMENTS, "total"):
        evolution["ytd"][s] = [_r(total(s, y * 100 + 1, y * 100 + ref_month)) for y in years]
        evolution["m12"][s] = [_r(total(s, _shift(y * 100 + ref_month, 11), y * 100 + ref_month)) for y in years]

    # Série mensal desde 2020 (gráfico de linhas por ano, janeiro a dezembro)
    monthly = []
    for m in _months(SERIES_FROM_YEAR * 100 + 1, ref):
        row = market.get(m) or {}
        item: dict[str, Any] = {"anomes": m}
        for s in SEGMENTS:
            item[s] = _r(row.get(s, 0.0))
        item["total"] = _r(sum(row.values()))
        monthly.append(item)

    # Ranking de mercado: soma dos cinco segmentos no acumulado do ano
    dim = _dim_map(wh, cur)
    names = _cia_names(cur)
    ents: dict[str, dict[str, float]] = {}
    rank_key = {"month": ("month", "same_month_ly"), "ytd": ("ytd", "ytd_ly"), "m12": ("m12", "m12_ly")}[win]
    (r_a, r_b), (p_a, p_b) = windows[rank_key[0]], windows[rank_key[1]]
    for (anomes, coenti, seg), v in data.items():
        e = None
        if r_a <= anomes <= r_b:
            e = ents.setdefault(coenti, {})
            e[seg] = e.get(seg, 0.0) + v
        if p_a <= anomes <= p_b:
            e = ents.setdefault(coenti, {})
            e["prior"] = e.get("prior", 0.0) + v
        if anomes == ref:
            e = ents.setdefault(coenti, {})
            e["month"] = e.get("month", 0.0) + v
    tot_ytd = raw["total"][rank_key[0]]

    def ent_row(vals: dict[str, float]) -> dict[str, Any]:
        t = sum(vals.get(s, 0.0) for s in SEGMENTS)
        out: dict[str, Any] = {s: _r(vals.get(s, 0.0)) for s in SEGMENTS}
        out.update(
            {
                "total": _r(t),
                "share_pct": _pct(t, tot_ytd),
                "total_prior": _r(vals.get("prior", 0.0)),
                "yoy_pct": _growth(t, vals.get("prior", 0.0)),
                "month": _r(vals.get("month", 0.0)),
            }
        )
        return out

    entities = []
    groups: dict[str, dict[str, Any]] = {}
    for coenti, vals in ents.items():
        if abs(sum(vals.get(s, 0.0) for s in SEGMENTS)) < 0.5:
            continue
        gid, gname = _group_of(dim, coenti, mode)
        info = dim.get(coenti) or {}
        entities.append(
            {
                "coenti": coenti,
                "entity_name": info.get("entity_name") or names.get(coenti) or f"ENTIDADE {coenti}",
                "group_id": gid,
                "group_name": gname,
                **ent_row(vals),
            }
        )
        g = groups.setdefault(gid, {"group_id": gid, "group_name": gname, "members": 0, "_acc": {}})
        g["members"] += 1
        for k, v in vals.items():
            g["_acc"][k] = g["_acc"].get(k, 0.0) + v
    entities.sort(key=lambda r: -(r["total"] or 0.0))
    ranking_groups = [
        {"group_id": g["group_id"], "group_name": g["group_name"], "members": g["members"], **ent_row(g["_acc"])}
        for g in groups.values()
    ]
    ranking_groups.sort(key=lambda r: -(r["total"] or 0.0))
    for i, r in enumerate(ranking_groups, 1):
        r["rank"] = i
    for i, r in enumerate(entities, 1):
        r["rank"] = i
    if ranking_limit:
        ranking_groups = ranking_groups[:ranking_limit]
        entities = entities[:ranking_limit]

    m_idx = ref_month - 1
    return {
        "segment": "market",
        "filters": {"period": period_id, "group_mode": mode},
        "period": period_id,
        "period_label": f"{MONTHS_PT[m_idx]}/{ref_year}",
        "period_label_en": f"{MONTHS_EN[m_idx]} {ref_year}",
        "year": ref_year,
        "ref_month": f"{ref_month:02d}",
        "window": {"start_anomes": windows[rank_key[0]][0], "end_anomes": ref},
        "ranking_window": {"ytd": "ytd", "month": "month", "m12": "12m"}[win],
        "window_label": window_label(ref_year, ref_month, {"ytd": "ytd", "month": "month", "m12": "12m"}[win], "pt"),
        "window_label_en": window_label(ref_year, ref_month, {"ytd": "ytd", "month": "month", "m12": "12m"}[win], "en"),
        "windows": {k: {"start_anomes": a, "end_anomes": b} for k, (a, b) in windows.items()},
        "segments": [{"key": s, "label": SEGMENT_LABEL[s][0], "label_en": SEGMENT_LABEL[s][1]} for s in SEGMENTS],
        "kpis": kpis,
        "shares": shares,
        "growth_table": growth_table,
        "evolution": evolution,
        "monthly_columns": ["anomes", *SEGMENTS, "total"],
        "monthly": monthly,
        "ranking_groups": ranking_groups,
        "ranking_entities": entities,
        "susep_reconciliation": market_reconciliation(kpis, period_id),
        "definitions": {
            "danos": "Ses_seguros: premio_direto + premio_emitido_cap, ramos fora dos grupos 09, 13 e 22",
            "pessoas": "Ses_seguros: premio_direto + premio_emitido_cap, grupos 09, 13 e 22, sem os ramos 0992, 0994 e 1392",
            "vgbl": "Contribuições do VGBL (gold_pension_monthly)",
            "previdencia": "Contribuições do PGBL e da previdência tradicional (gold_pension_monthly)",
            "capitalizacao": "Ses_dados_cap: receitascap",
        },
    }
