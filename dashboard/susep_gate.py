"""Camada final de validação: Insurance Analytics contra as publicações oficiais da SUSEP.

Confere, para cada competência de 2025 e 2026 que tem referência registrada:
    * Seguros (danos e pessoas, sem VGBL): Painel de Inteligência, aba Danos e Pessoas;
    * Previdência (VGBL, PGBL e tradicional): Painel de Inteligência, páginas de detalhe;
    * Mercado Geral (Síntese: danos, pessoas, VGBL, previdência e capitalização);
    * Resseguro: Boletim SUSEP (o Painel não tem aba de resseguro).

As referências ficam em config/susep_painel_inteligencia.json e config/susep_sintese.json,
lidas à mão nas publicações da SUSEP. Para cobrir um mês novo basta acrescentar os valores
desse mês nesses arquivos: o placar passa a conferir o mês sozinho.

Usado por `insurance-analytics validate --susep`, pelos testes e pela aba Validations da
versão completa (/api/susep_gate). Nunca entra na versão pública.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PANEL_PATH = ROOT / "config" / "susep_painel_inteligencia.json"
SINTESE_PATH = ROOT / "config" / "susep_sintese.json"
YEARS = ("2025", "2026")
# "definicao_diferente" e "fora_da_base" são medidas que a SUSEP calcula de outro jeito
# (ver notas explicativas): aparecem no placar, mas não reprovam a conferência.
NEUTRAL = ("definicao_diferente", "fora_da_base")


def _read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def reference_periods() -> dict[str, list[str]]:
    """Competências de 2025 e 2026 com referência registrada, por segmento."""
    panel = _read(PANEL_PATH)
    sintese = _read(SINTESE_PATH)
    keep = lambda ids: sorted((p for p in ids if p[:4] in YEARS), reverse=True)  # noqa: E731
    return {
        "seguros": keep(panel.get("competencias") or {}),
        "previdencia": keep(((panel.get("previdencia") or {}).get("competencias")) or {}),
        "resseguro": keep(((panel.get("resseguro") or {}).get("competencias")) or {}),
        "mercado": keep(sintese.get("competencias") or {}),
    }


def _block(segment: str, pid: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    checked = [r for r in rows if r.get("status") not in NEUTRAL]
    ok = sum(1 for r in checked if r.get("status") == "ok")
    return {
        "segment": segment,
        "period_id": pid,
        "checked": len(checked),
        "ok": ok,
        "neutral": len(rows) - len(checked),
        "all_ok": bool(rows) and ok == len(checked),
        "rows": rows,
    }


def _seguros_rows(sp: dict[str, Any] | None, pid: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in (sp or {}).get("rows") or []:
        if r.get("period_id") != pid:
            continue
        out.append(
            {
                "group": "Prêmio emitido bruto" if r["measure"] == "premio" else "Sinistros ocorridos brutos",
                "item": {"total": "Danos + pessoas", "danos": "Danos", "pessoas": "Pessoas"}.get(
                    r["segment"], r["segment"]
                ),
                "susep": r.get("susep"),
                "ours": r.get("insurance_analytics"),
                "diff_pct": r.get("diff_pct"),
                "tolerance_pct": r.get("tolerance_pct"),
                "status": "ok" if r.get("ok") else "divergente",
            }
        )
    return out


def _direct_premium(cur: Any, pid: str) -> dict[str, float]:
    """Prêmio direto + prêmio em regime de capitalização, sem VGBL: a definição do Painel."""
    from dashboard.market import _load

    y, m = int(pid[:4]), int(pid[5:7])
    out = {"danos": 0.0, "pessoas": 0.0}
    for (_a, _c, seg), v in _load(cur, y * 100 + 1, y * 100 + m).items():
        if seg in out:
            out[seg] += v
    out["total"] = out["danos"] + out["pessoas"]
    return out


def _seguros_with_definition(cur: Any, pid: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """O painel usa prêmio direto; o Insurance Analytics mostra o prêmio emitido contábil (conta
    12009, o mesmo das demonstrações financeiras). A diferença é o cosseguro e o tempo de emissão.
    Por isso o prêmio é conferido duas vezes: na definição do painel (tem de bater) e na do
    painel do Insurance Analytics (diferença explicada)."""
    direct = _direct_premium(cur, pid)
    keys = {"Danos + pessoas": "total", "Danos": "danos", "Pessoas": "pessoas"}
    extra: list[dict[str, Any]] = []
    for r in rows:
        if r["group"] != "Prêmio emitido bruto":
            continue
        ours = direct[keys[r["item"]]]
        susep = r["susep"]
        diff = round((ours / susep - 1.0) * 100.0, 4) + 0.0 if susep else None
        tol = 0.01
        ok = diff is not None and abs(diff) <= tol
        extra.append(
            {
                "group": "Prêmio direto + capitalização (definição do Painel)",
                "item": r["item"],
                "susep": susep,
                "ours": round(ours, 2),
                "diff_pct": diff,
                "tolerance_pct": tol,
                "status": "ok" if ok else "divergente",
            }
        )
        if r["status"] == "divergente" and ok:
            r["status"] = "definicao_diferente"
            r["note"] = "Prêmio emitido contábil (conta 12009) contra prêmio direto do Painel: diferença de cosseguro."
    return rows + extra


def run_susep_gate(wh: Any) -> dict[str, Any]:
    """Placar consolidado. `wh` é um ReadOnlyWarehouse."""
    from dashboard.market import get_market
    from dashboard.segments import get_pension, get_reinsurance

    refs = reference_periods()
    cur = wh.cursor()
    available = {
        str(r[0])
        for r in cur.execute(
            "SELECT DISTINCT period_id FROM gold.gold_lob_reference_periods"
        ).fetchall()
    }
    blocks: list[dict[str, Any]] = []
    for pid in refs["seguros"]:
        if pid in available:
            rows = _seguros_rows(wh._susep_panel_check(cur, pid, all_months=True), pid)
            blocks.append(_block("seguros", pid, _seguros_with_definition(cur, pid, rows)))
    for pid in refs["previdencia"]:
        if pid in available:
            rec = get_pension(wh, period=pid, window="ytd").get("susep_reconciliation") or {}
            blocks.append(_block("previdencia", pid, rec.get("rows") or []))
    for pid in refs["resseguro"]:
        if pid in available:
            rec = get_reinsurance(wh, period=pid, window="ytd").get("susep_reconciliation") or {}
            blocks.append(_block("resseguro", pid, rec.get("rows") or []))
    for pid in refs["mercado"]:
        if pid in available:
            rec = get_market(wh, period=pid, window="ytd").get("susep_reconciliation") or {}
            blocks.append(_block("mercado", pid, rec.get("rows") or []))

    months = sorted((p for p in available if p[:4] in YEARS), reverse=True)
    covered = {b["period_id"] for b in blocks}
    checked = sum(b["checked"] for b in blocks)
    ok = sum(b["ok"] for b in blocks)
    return {
        "sources": {
            "painel": "Painel de Inteligência do Mercado de Seguros da SUSEP",
            "url_painel": "https://www2.susep.gov.br/safe/menuestatistica/pims.html",
            "resseguro": "Boletim SUSEP",
        },
        "months_in_base": months,
        "months_with_reference": sorted(covered, reverse=True),
        "months_without_reference": [m for m in months if m not in covered],
        "checked": checked,
        "ok": ok,
        "neutral": sum(b["neutral"] for b in blocks),
        "all_ok": bool(blocks) and checked == ok,
        "blocks": blocks,
    }


def format_gate(result: dict[str, Any]) -> str:
    """Placar em texto, para o terminal."""
    names = {"seguros": "Seguros", "previdencia": "Previdência", "resseguro": "Resseguro", "mercado": "Mercado Geral"}
    lines = ["Conferência com a SUSEP (Painel de Inteligência e Boletim)", ""]
    for b in result["blocks"]:
        mark = "OK " if b["all_ok"] else "DIV"
        extra = f" ({b['neutral']} com definição diferente)" if b["neutral"] else ""
        lines.append(f"  [{mark}] {b['period_id']} {names[b['segment']]:<14} {b['ok']}/{b['checked']}{extra}")
        for r in b["rows"]:
            if r.get("status") == "divergente":
                lines.append(f"        {r.get('group')} / {r.get('item')}: dif {r.get('diff_pct')}%")
    lines += [
        "",
        f"Total: {result['ok']}/{result['checked']} itens dentro da tolerância.",
        f"Meses com referência: {', '.join(result['months_with_reference']) or 'nenhum'}",
        f"Meses de 2025-2026 sem referência registrada: {', '.join(result['months_without_reference']) or 'nenhum'}",
    ]
    return "\n".join(lines)
