"""Conferência dos segmentos Previdência e Resseguro contra as publicações da SUSEP.

Os valores de referência ficam em config/susep_painel_inteligencia.json:
- bloco "previdencia": Painel de Inteligência do Mercado de Seguros (páginas VGBL e Previdência).
- bloco "resseguro": Boletim SUSEP, seção de resseguro (o Painel não tem aba de resseguro).

Cada linha traz o valor da SUSEP, o nosso, a diferença em % e a situação:
- "ok": diferença dentro da tolerância.
- "divergente": fora da tolerância. Precisa de causa.
- "fora_da_base": a base SES não publica o item nesse recorte. Mostramos só o valor da SUSEP.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REF_PATH = Path(__file__).resolve().parents[1] / "config" / "susep_painel_inteligencia.json"

PRODUCT_LABEL = {"VGBL": "VGBL", "PGBL": "PGBL", "TRAD": "Tradicional"}
MEASURE_LABEL = {
    "contribuicoes": "Contribuições",
    "resgates": "Resgates",
    "pmbac": "PMBAC",
    "pmbc": "PMBC",
    "outras": "Outras provisões",
}
# PMBC e outras provisões só existem por produto no VGBL (ses_provramos). PGBL tem só o PMBAC
# (ses_pgbl_fundos). O tradicional não tem provisões por produto na base SES.
NOT_IN_SES = {("PGBL", "pmbc"), ("PGBL", "outras"), ("TRAD", "pmbac"), ("TRAD", "pmbc"), ("TRAD", "outras")}


def _load() -> dict[str, Any]:
    try:
        return json.loads(REF_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _line(
    group: str, item: str, susep: float | None, ours: float | None, tol: float, status: str = ""
) -> dict[str, Any]:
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


def _summary(ref: dict[str, Any], rows: list[dict[str, Any]], period_id: str) -> dict[str, Any]:
    checked = [r for r in rows if r["status"] in ("ok", "divergente")]
    return {
        "source": ref.get("fonte"),
        "url": ref.get("url"),
        "page": ref.get("pagina"),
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


def pension_reconciliation(cur: Any, period_id: str) -> dict[str, Any]:
    ref = (_load().get("previdencia")) or {}
    comp = (ref.get("competencias") or {}).get(period_id)
    if not comp:
        return _summary(ref, [], period_id)
    tol = float(ref.get("tolerancia_pct", 0.1))
    y, m = (int(x) for x in period_id.split("-"))
    start, end = y * 100 + 1, y * 100 + m
    flows = {
        str(r[0]): (float(r[1] or 0.0), float(r[2] or 0.0))
        for r in cur.execute(
            """
            SELECT product, SUM(contributions), SUM(surrenders) FROM gold.gold_pension_monthly
            WHERE anomes BETWEEN ? AND ? GROUP BY 1
            """,
            [start, end],
        ).fetchall()
    }
    stocks = {
        str(r[0]): (float(r[1] or 0.0), float(r[2] or 0.0), float(r[3] or 0.0))
        for r in cur.execute(
            """
            SELECT product, SUM(reserves), SUM(reserves_pmbc), SUM(reserves_other)
            FROM gold.gold_pension_monthly WHERE anomes = ? GROUP BY 1
            """,
            [end],
        ).fetchall()
    }
    rows: list[dict[str, Any]] = []
    totals: dict[str, list[float]] = {}
    for product in ("VGBL", "PGBL", "TRAD"):
        vals = comp.get(product) or {}
        f = flows.get(product, (0.0, 0.0))
        s = stocks.get(product, (0.0, 0.0, 0.0))
        ours = {"contribuicoes": f[0], "resgates": f[1], "pmbac": s[0], "pmbc": s[1], "outras": s[2]}
        for measure in ("contribuicoes", "resgates", "pmbac", "pmbc", "outras"):
            if measure not in vals:
                continue
            label = f"{MEASURE_LABEL[measure]}"
            if (product, measure) in NOT_IN_SES:
                rows.append(_line(PRODUCT_LABEL[product], label, vals[measure], None, tol, "fora_da_base"))
                continue
            rows.append(_line(PRODUCT_LABEL[product], label, vals[measure], ours[measure], tol))
            if measure in ("contribuicoes", "resgates"):
                t = totals.setdefault(measure, [0.0, 0.0])
                t[0] += float(vals[measure])
                t[1] += ours[measure]
    for measure, (susep, ours) in totals.items():
        rows.append(_line("Previdência total", MEASURE_LABEL[measure], susep, ours, tol))
    if all(p in comp and "pmbac" in comp[p] for p in ("VGBL", "PGBL")):
        rows.append(
            _line(
                "Previdência total",
                "PMBAC de VGBL e PGBL",
                float(comp["VGBL"]["pmbac"]) + float(comp["PGBL"]["pmbac"]),
                stocks.get("VGBL", (0.0,))[0] + stocks.get("PGBL", (0.0,))[0],
                tol,
            )
        )

    companies = ((ref.get("companhias") or {}).get(period_id)) or {}
    for coenti, v in companies.items():
        product = v.get("produto", "VGBL")
        f = cur.execute(
            """
            SELECT SUM(contributions), SUM(surrenders) FROM gold.gold_pension_monthly
            WHERE coenti = ? AND product = ? AND anomes BETWEEN ? AND ?
            """,
            [coenti, product, start, end],
        ).fetchone()
        s = cur.execute(
            "SELECT SUM(reserves) FROM gold.gold_pension_monthly WHERE coenti = ? AND product = ? AND anomes = ?",
            [coenti, product, end],
        ).fetchone()
        name = f"{v.get('nome', coenti)} ({product})"
        rows.append(_line(name, "Contribuições", v.get("contribuicoes"), f[0] if f else None, tol))
        rows.append(_line(name, "Resgates", v.get("resgates"), f[1] if f else None, tol))
        rows.append(_line(name, "PMBAC", v.get("pmbac"), s[0] if s else None, tol))

    sint = ((ref.get("sintese") or {}).get(period_id)) or {}
    if sint:
        vgbl = flows.get("VGBL", (0.0, 0.0))[0]
        prev = flows.get("PGBL", (0.0, 0.0))[0] + flows.get("TRAD", (0.0, 0.0))[0]
        rows.append(_line("Síntese do Painel", "VGBL", sint.get("vgbl"), vgbl, tol))
        rows.append(_line("Síntese do Painel", "Previdência (PGBL e tradicional)", sint.get("previdencia"), prev, tol))
        rows.append(_line("Síntese do Painel", "Capitalização", sint.get("capitalizacao"), None, tol, "fora_da_base"))
    return _summary(ref, rows, period_id)


# Itens em que a SUSEP mede outra coisa: mostramos os dois valores e a diferença, sem chamar de "ok"
DEFINITION_DIFFERS = {"premio_cedido_liquido", "cedido_locais_liquido", "cedido_estrangeiras_liquido"}


def reinsurance_reconciliation(
    kpis: dict[str, Any],
    period_id: str,
    cessionaires: list[dict[str, Any]] | None = None,
    extra: dict[str, float | None] | None = None,
) -> dict[str, Any]:
    ref = (_load().get("resseguro")) or {}
    comp = (ref.get("competencias") or {}).get(period_id)
    if not comp:
        return _summary(ref, [], period_id)
    tol = float(ref.get("tolerancia_pct", 0.1))
    lo = kpis.get("local") or {}

    def net(rows: list[dict[str, Any]]) -> float:
        return sum(float(r.get("ceded") or 0.0) - float(r.get("commission") or 0.0) for r in rows)

    cs = cessionaires or []
    ours: dict[str, Any] = {
        "premio_cedido": kpis.get("ceded"),
        "sinistros_recuperados": kpis.get("recovered"),
        "comissao": kpis.get("commission"),
        "participacao_locais_pct": kpis.get("local_share_pct"),
        "retrocessao_cedida": kpis.get("retro_ceded"),
        "locais_premio_emitido": lo.get("issued_premium"),
        "locais_premio_ganho": lo.get("earned_premium"),
        "locais_sinistros_ocorridos": lo.get("incurred_claims"),
        "locais_resultado_tecnico": lo.get("technical_result"),
        "locais_lucro_liquido": lo.get("net_income"),
    }
    if kpis.get("ceded") is not None:
        ours["premio_cedido_liquido"] = float(kpis.get("ceded") or 0.0) - float(kpis.get("commission") or 0.0)
    if cs:
        ours["cedido_locais_liquido"] = net([c for c in cs if c.get("is_local")])
        ours["cedido_estrangeiras_liquido"] = net([c for c in cs if not c.get("is_local")])
    for k, v in (extra or {}).items():
        if v is not None:
            ours[k] = v
    labels = ref.get("rotulos") or {}
    rows: list[dict[str, Any]] = []
    for key, susep in comp.items():
        if key.startswith("_"):
            continue
        group = "Resseguradores locais" if key.startswith("locais_") else "Cessões"
        item = labels.get(key, key)
        if ours.get(key) is None:
            rows.append(_line(group, item, susep, None, tol, "fora_da_base"))
            continue
        line = _line(group, item, susep, ours[key], tol)
        if key in DEFINITION_DIFFERS and line["status"] != "ok":
            line["status"] = "definicao_diferente"
        rows.append(line)
    out = _summary(ref, rows, period_id)
    out["definition_differs"] = sum(1 for r in rows if r["status"] == "definicao_diferente")
    return out
