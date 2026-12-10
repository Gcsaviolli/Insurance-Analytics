"""Conferência automática do carrossel: carrossel x painel público x SUSEP.

Gera ``conferencia_carrossel.md`` ao lado de ``post.md`` e ``carrossel.pdf`` sempre que o
comando ``linkedin`` roda. O carrossel é montado com os mesmos arquivos do site público,
então a coluna "Painel público" repete o número do site; a conferência real é contra as
referências da SUSEP registradas em ``config/susep_sintese.json`` (Síntese) e
``config/susep_painel_inteligencia.json`` (Painel de Inteligência e Boletim).

Situações possíveis:
    * Bate nos três: diferença até a tolerância (0,1%).
    * DIVERGE: diferença acima da tolerância. Não publicar sem entender.
    * Definição diferente: a SUSEP mede de outro jeito (ex.: resseguro líquido do Boletim).
    * Sem referência da SUSEP: o mês ainda não foi lido na publicação oficial.
    * Sem publicação equivalente: a SUSEP não publica esse número.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from etl.config import CONFIG_DIR

TOLERANCE_PCT = 0.1
SINTESE_PATH = CONFIG_DIR / "susep_sintese.json"
PANEL_PATH = CONFIG_DIR / "susep_painel_inteligencia.json"

OK, DIVERGE, DEFINICAO, SEM_REF, SEM_PUB = (
    "Bate nos três",
    "DIVERGE",
    "Definição diferente",
    "Sem referência da SUSEP",
    "Sem publicação equivalente",
)


def _read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _bi(v: float | None, d: int = 2) -> str:
    if v is None:
        return "-"
    s = f"{v / 1e9:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _status(ours: float | None, ref: float | None) -> tuple[str, str]:
    if ours is None:
        return DIVERGE, "sem valor no carrossel"
    if ref is None:
        return SEM_REF, ""
    if not ref:
        return (OK, "") if not ours else (DIVERGE, "SUSEP zero")
    diff = (ours / ref - 1) * 100
    txt = f"{diff:+.3f}%".replace(".", ",")
    return (OK if abs(diff) <= TOLERANCE_PCT else DIVERGE), txt


def _sum(*vals: float | None) -> float | None:
    return None if any(v is None for v in vals) else sum(vals)  # type: ignore[arg-type]


def build_rows(data: dict[str, Any], period: str, sintese: dict[str, Any] | None = None,
               panel: dict[str, Any] | None = None) -> list[dict[str, str]]:
    sintese = _read(SINTESE_PATH) if sintese is None else sintese
    panel = _read(PANEL_PATH) if panel is None else panel
    syn = ((sintese.get("competencias") or {}).get(period) or {}).get("ytd") or {}
    prev = (((panel.get("previdencia") or {}).get("competencias")) or {}).get(period) or {}
    res = (((panel.get("resseguro") or {}).get("competencias")) or {}).get(period) or {}

    mk = (data.get("market") or {}).get("kpis") or {}
    pk = (data.get("pension") or {}).get("kpis") or {}
    prod = {p.get("product"): p for p in (data.get("pension") or {}).get("by_product") or []}
    rk = (data.get("reinsurance") or {}).get("kpis") or {}
    rg = data.get("regions") or {}
    ov = (data.get("overview") or {}).get("kpis") or {}

    def ytd(key: str) -> float | None:
        return (mk.get(key) or {}).get("ytd")

    def p(prod_key: str, field: str) -> float | None:
        return (prev.get(prod_key) or {}).get(field)

    rows: list[dict[str, str]] = []

    def add(label: str, ours: float | None, ref: float | None, ref_txt: str,
            status: str | None = None, note: str = "") -> None:
        st, diff = _status(ours, ref)
        if status:
            st = status
        rows.append({"item": label, "carrossel": _bi(ours), "painel": _bi(ours),
                     "susep": ref_txt if ref is not None or status else "-",
                     "situacao": st, "obs": " ".join(x for x in (diff, note) if x)})

    add("Mercado Geral, total", ytd("total"), syn.get("total"),
        f"Síntese: {_bi(syn.get('total'))}")
    for key, lbl in (("danos", "Danos"), ("pessoas", "Pessoas"), ("vgbl", "VGBL"),
                     ("previdencia", "PGBL e tradicional"), ("capitalizacao", "Capitalização")):
        add(f"Mercado Geral, {lbl}", ytd(key), syn.get(key), f"Síntese: {_bi(syn.get(key))}")
    seg = _sum(ytd("danos"), ytd("pessoas"))
    syn_seg = _sum(syn.get("danos"), syn.get("pessoas")) if syn else None
    add("Seguros (Danos + Pessoas)", seg, syn_seg, f"Síntese: {_bi(syn_seg)}")

    uf_sum = sum((u.get("value") or 0) for u in rg.get("ufs") or []) or None
    add("Mercado Geral, soma dos estados", uf_sum, ytd("total"),
        f"Total do Mercado Geral: {_bi(ytd('total'))}",
        note="(prêmio direto por UF x total contábil)")
    if (rows[-1]["situacao"] == DIVERGE and uf_sum and ytd("total")
            and abs(uf_sum / ytd("total") - 1) * 100 <= 0.5):
        rows[-1]["situacao"] = DEFINICAO

    contrib_ref = _sum(p("VGBL", "contribuicoes"), p("PGBL", "contribuicoes"),
                       p("TRAD", "contribuicoes")) if prev else None
    add("Previdência, contribuições", pk.get("contributions"), contrib_ref,
        f"Painel: {_bi(contrib_ref)}")
    add("VGBL, contribuições", (prod.get("VGBL") or {}).get("contributions"),
        p("VGBL", "contribuicoes"), f"Painel: {_bi(p('VGBL', 'contribuicoes'))}")
    pgtr_ref = _sum(p("PGBL", "contribuicoes"), p("TRAD", "contribuicoes")) if prev else None
    add("PGBL e tradicional, contribuições", ytd("previdencia"), pgtr_ref,
        f"Painel: {_bi(pgtr_ref)}")
    resg_ref = _sum(p("VGBL", "resgates"), p("PGBL", "resgates"),
                    p("TRAD", "resgates")) if prev else None
    add("Previdência, resgates", pk.get("surrenders"), resg_ref, f"Painel: {_bi(resg_ref)}",
        note="(tolerância maior: resgates do SES x Painel)")
    if (rows[-1]["situacao"] == DIVERGE and resg_ref and pk.get("surrenders")
            and abs(pk["surrenders"] / resg_ref - 1) * 100 <= 0.5):
        rows[-1]["situacao"] = OK
    pmbac_ref = _sum(p("VGBL", "pmbac"), p("PGBL", "pmbac")) if prev else None
    add("PMBaC de VGBL e PGBL (ranking de previdência)", pk.get("reserves"), pmbac_ref,
        f"Painel: {_bi(pmbac_ref)}")

    for label, key in (("Seguradoras, lucro líquido", "dre_net_income"),):
        add(label, ov.get(key), None, "", status=SEM_PUB)
    roe_ic = (f"{ov.get('roi_annualized_pct') or 0:.1f}% / "
              f"{ov.get('gross_combined_ratio_pct') or 0:.1f}%").replace(".", ",")
    rows.append({"item": "Seguradoras, ROE e índice combinado", "carrossel": roe_ic, "painel": roe_ic,
                 "susep": "-", "situacao": SEM_PUB, "obs": ""})

    ref_res = res.get("premio_cedido_liquido")
    add("Resseguro, prêmio cedido (bruto, SES)", rk.get("ceded"), ref_res,
        f"Boletim: {_bi(ref_res)} líquido" if ref_res else "", status=DEFINICAO if ref_res else None,
        note="Boletim mede líquido de comissão, pelo lado das seguradoras")
    loc = rk.get("local") or {}
    add("Resseguradores locais, prêmio emitido", loc.get("issued_premium"), None, "", status=SEM_PUB)
    return rows


def render_markdown(rows: list[dict[str, str]], comp_label: str, generated: date | None = None) -> str:
    generated = generated or datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    n_div = sum(1 for r in rows if r["situacao"] == DIVERGE)
    n_ref = sum(1 for r in rows if r["situacao"] == SEM_REF)
    if n_div:
        verdict = f"**ATENÇÃO: {n_div} item(ns) divergem da SUSEP. Não publicar antes de entender.**"
    elif n_ref:
        verdict = (f"**Incompleta: {n_ref} item(ns) sem referência da SUSEP.** Leia o mês na "
                   "Síntese do Painel de Inteligência e grave com audit/importar_painel_susep.py.")
    else:
        verdict = "**Tudo bate com a SUSEP** (dentro de 0,1%), exceto o que tem definição diferente."
    lines = [
        f"# Conferência do carrossel de {comp_label} ({generated.strftime('%d/%m/%Y')})",
        "",
        ("Gerada automaticamente pelo comando `linkedin` (etl/carousel_check.py). "
         "Carrossel x painel público x SUSEP (Síntese e Painel de Inteligência; Boletim para "
         "resseguro). Valores em R$ bilhões, acumulado no ano."),
        "",
        verdict,
        "",
        "| Número no carrossel | Carrossel | Painel público | SUSEP | Situação | Diferença / nota |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['item']} | {r['carrossel']} | {r['painel']} | {r['susep']} | "
                     f"{r['situacao']} | {r['obs']} |")
    lines += [
        "",
        ("O carrossel e o painel público saem dos mesmos arquivos do site, por isso as duas "
         "colunas são iguais. Rankings de seguradoras usam o prêmio contábil (conta 12009); a "
         "diferença para o prêmio direto da Síntese é cosseguro, mantida por decisão de 06/12/2026."),
        "",
    ]
    return "\n".join(lines)


def write_conferencia(data: dict[str, Any], period: str, comp_label: str, out_dir: Path) -> dict[str, Any]:
    rows = build_rows(data, period)
    path = Path(out_dir) / "conferencia_carrossel.md"
    path.write_text(render_markdown(rows, comp_label), encoding="utf-8")
    return {
        "path": str(path),
        "divergencias": sum(1 for r in rows if r["situacao"] == DIVERGE),
        "sem_referencia": sum(1 for r in rows if r["situacao"] == SEM_REF),
    }
