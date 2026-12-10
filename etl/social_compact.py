"""Carrossel enxuto do LinkedIn (modelo padrão desde 10/12/2026, pedido do Saviolli).

Cinco cards, todos lidos do site público gerado (mesmos números do painel):

1. Overview geral: Seguros (Danos e Pessoas), Previdência e Resseguro
2. Ranking das seguradoras por prêmio emitido
3. Ranking das seguradoras por lucro líquido
4. Ranking da previdência por contribuições
5. Ranking das resseguradoras por prêmio recebido em cessão

Grupos econômicos no agrupamento curado, acumulado no ano. Nomes nunca abreviados.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from etl.social import (
    _esc,
    _period_words,
    Snapshot,
    fmt_bi,
    fmt_brl,
    fmt_pct,
    fmt_pp,
    fmt_signed_pct,
)

TOP_N = 10
# Ranking por resultado: só grupos com pelo menos 0,5% do prêmio de seguros, para não misturar
# companhias que quase não vendem seguro (o lucro delas vem de previdência).
MIN_SHARE_RESULT_RANKING = 0.5

GROUP_PLACEHOLDERS = {"OUTROS GRUPOS", "INDEPENDENTE"}


def _load(site_dir: Path, rel: str) -> dict[str, Any] | None:
    f = Path(site_dir) / "data" / rel
    if not f.exists():
        return None
    with gzip.open(f, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def collect_compact(site_dir: Path, period: str) -> dict[str, Any]:
    ov = _load(site_dir, f"overview/basis-gross__group_mode-curated__period-{period}.json.gz")
    if ov is None:
        raise FileNotFoundError(f"Competência {period} não está no site em {site_dir}")
    prior = _load(site_dir, f"overview/basis-gross__group_mode-curated__period-{int(period[:4]) - 1}-{period[-2:]}.json.gz")
    return {
        "overview": ov,
        "prior_kpis": prior["kpis"] if prior else None,
        "market": _load(site_dir, f"market/group_mode-curated__period-{period}.json.gz") or {},
        "pension": _load(site_dir, f"pension/group_mode-curated__period-{period}.json.gz") or {},
        "reinsurance": _load(site_dir, f"reinsurance/group_mode-curated__period-{period}.json.gz") or {},
    }


def _bi(v: Any, d: int = 1) -> str:
    return fmt_bi(v, d).lstrip("+") if v is not None else "N/D"


def _tri_or_bi(v: Any) -> str:
    if v is None:
        return "N/D"
    if abs(v) >= 1e12:
        return f"R$ {v / 1e12:.2f} tri".replace(".", ",")
    return fmt_brl(v)


def _table(head: list[str], rows: list[list[str]], num_from: int = 2) -> str:
    th = "".join(f'<th class="{"r" if i >= num_from else ""}">{h}</th>' for i, h in enumerate(head))
    trs = "".join(
        "<tr>" + "".join(f'<td class="{"r num" if i >= num_from else ("rk" if i == 0 else "nm")}">{c}</td>'
                         for i, c in enumerate(r)) + "</tr>"
        for r in rows
    )
    return f'<table class="rtable mid"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>'


def _name(raw: Any) -> str:
    """Nome como está no cadastro, só trocando o acento agudo usado como apóstrofo (LLOYD´S)."""
    return _esc(str(raw or "").replace("´", "'"))


def _spark(rows: list[tuple[int, float | None]], year: int, month: int) -> str:
    """Acumulado no ano mês a mês: de janeiro até o mês da competência, ano anterior (barra
    apagada) ao lado do ano atual (barra lilás). Sem eixo, para não poluir."""
    by = {int(a): v for a, v in rows if v is not None}
    pairs = [(by.get((year - 1) * 100 + m), by.get(year * 100 + m)) for m in range(1, month + 1)]
    if not pairs or any(c is None for _, c in pairs):
        return ""
    w, h, gap, inner = 300, 74, 6, 2
    top = max(max(p or 0, c or 0) for p, c in pairs) or 1
    gw = (w - gap * (len(pairs) - 1)) / len(pairs)
    bw = (gw - inner) / 2
    bars = []
    for i, (p, c) in enumerate(pairs):
        x = i * (gw + gap)
        for j, (v, color) in enumerate(((p, "#3B2A6E"), (c, "#C4B5FD"))):
            if v is None:
                continue
            bh = max(3.0, v / top * h)
            bars.append(f'<rect x="{x + j * (bw + inner):.1f}" y="{h - bh:.1f}" width="{bw:.1f}" '
                        f'height="{bh:.1f}" rx="1.5" fill="{color}"/>')
    from etl.social import MONTHS_PT

    last = MONTHS_PT[f"{month:02d}"][1].lower()
    return (f'<div class="spark"><svg width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'{"".join(bars)}</svg><span><i class="k1"></i>{year - 1} <i class="k2"></i>{year}'
            f' &middot; jan a {last}</span></div>')


def _seg_card(title: str, value: str, delta: str, lines: list[str], spark: str = "") -> str:
    li = "".join(f"<p>{x}</p>" for x in lines)
    return (f'<div class="seg"><div class="seg-h"><span class="seg-t">{title}</span>'
            f'<span class="seg-d">{delta}</span></div>'
            f'<div class="seg-row"><div class="seg-v">{value}</div>{spark}</div>'
            f'<div class="seg-l">{li}</div></div>')


COMPACT_CSS = """
.seg { background: #100E17; border: 1px solid #2E2546; border-left: 6px solid #7C3AED;
  border-radius: 4px; padding: 26px 30px; margin-top: 22px; }
.seg-h { display: flex; justify-content: space-between; align-items: baseline; }
.seg-t { font-size: 24px; letter-spacing: 3px; text-transform: uppercase; color: #C4B5FD; font-weight: 700; }
.seg-d { font-family: 'JetBrains Mono', Consolas, monospace; font-size: 24px; color: #DDD6FE; }
.seg-v { font-family: 'JetBrains Mono', Consolas, monospace; font-size: 58px; font-weight: 600;
  color: #F8F7FC; margin-top: 6px; }
.seg-l { font-size: 23px; color: #CFCADF; line-height: 1.45; margin-top: 8px; }
.seg-l b { color: #F8F7FC; font-family: 'JetBrains Mono', Consolas, monospace; font-weight: 600; }
.rtable.mid td.nm { font-size: 21px; line-height: 1.2; }
.rtable.mid td.rk { color: #A78BFA; font-weight: 700; width: 34px; }
.rtable.mid tbody tr:nth-child(odd) td { background: #0E0C15; }
.seg-row { display: flex; justify-content: space-between; align-items: flex-end; }
.spark { display: flex; flex-direction: column; align-items: flex-end; margin-bottom: 8px; }
.spark span { font-size: 15px; color: #9C96B0; margin-top: 4px; letter-spacing: 0.5px; }
.spark i { display: inline-block; width: 12px; height: 10px; border-radius: 2px; margin: 0 5px 0 8px; }
.spark i.k1 { background: #3B2A6E; } .spark i.k2 { background: #C4B5FD; }
.foot span { white-space: nowrap; }
.foot-note { font-size: 18px; color: #9C96B0; line-height: 1.45; margin-top: 18px; }
"""


def build_compact_slides(data: dict[str, Any], signature: str) -> list[tuple[str, str]]:
    from etl.social import _page

    ov = data["overview"]
    k = ov["kpis"]
    prior = data.get("prior_kpis") or {}
    snap = Snapshot(period=ov["filters"], kpis=k, prior_kpis=prior, macro_lobs=[], monthly_trend=[],
                    ranking_groups=[])
    words = _period_words(snap)
    comp = words["competencia"]
    month = str(ov["filters"].get("period", ""))[-2:]
    vs = "em 12 meses" if month == "12" else f"vs. {words['ano_anterior']}"
    periodo = ("Acumulado de " + words["periodo_curto"]) if month != "12" else f"Ano de {words['ano']}"
    src = "Fonte: SUSEP · acumulado no ano"
    sig = _esc(signature)
    slides: list[tuple[str, str]] = []

    # 1. Overview geral
    subs = ov.get("segment_subtotals") or {}
    dn, ps = subs.get("danos") or {}, subs.get("pessoas") or {}
    pk = (data.get("pension") or {}).get("kpis") or {}
    prod = {p.get("product"): p for p in (data.get("pension") or {}).get("by_product", [])}
    mk = (data.get("market") or {}).get("kpis") or {}
    rk = (data.get("reinsurance") or {}).get("kpis") or {}
    loc = rk.get("local") or {}
    roi_delta = None
    if k.get("roi_annualized_pct") is not None and prior.get("roi_annualized_pct") is not None:
        roi_delta = k["roi_annualized_pct"] - prior["roi_annualized_pct"]

    # Seguros no card geral: mesma definição da aba Mercado Geral e do Painel de Inteligência da
    # SUSEP (Síntese), para os três baterem. Os rankings usam o prêmio contábil da aba Seguros.
    md, mp = mk.get("danos") or {}, mk.get("pessoas") or {}
    if md.get("ytd") is not None and mp.get("ytd") is not None:
        ins_total = md["ytd"] + mp["ytd"]
        prev_total = (md.get("ytd_ly") or 0) + (mp.get("ytd_ly") or 0)
        ins_yoy = (ins_total / prev_total - 1) * 100 if prev_total else None
        dn_v, dn_y, ps_v, ps_y = md["ytd"], md.get("ytd_yoy_pct"), mp["ytd"], mp.get("ytd_yoy_pct")
    else:
        ins_total, ins_yoy = k.get("gross_issued_premium"), k.get("yoy_growth_pct")
        dn_v, dn_y = dn.get("issued_premium"), dn.get("yoy_growth_pct")
        ps_v, ps_y = ps.get("issued_premium"), ps.get("yoy_growth_pct")
    yr, mo = int(ov["filters"]["year"]), int(str(ov["filters"]["period"])[-2:])
    monthly = (data.get("market") or {}).get("monthly") or []
    sp_seg = _spark([(r["anomes"], (r.get("danos") or 0) + (r.get("pessoas") or 0)) for r in monthly], yr, mo)
    sp_prev = _spark([(r["anomes"], (r.get("vgbl") or 0) + (r.get("previdencia") or 0)) for r in monthly], yr, mo)
    sp_res = _spark([(r["anomes"], r.get("ceded"))
                     for r in (data.get("reinsurance") or {}).get("monthly_trend") or []], yr, mo)
    cards = _seg_card(
        "Seguros", fmt_brl(ins_total),
        f"{fmt_signed_pct(ins_yoy)} {vs}",
        [f"Danos <b>{fmt_brl(dn_v)}</b> ({fmt_signed_pct(dn_y)})"
         f" &middot; Pessoas <b>{fmt_brl(ps_v)}</b> ({fmt_signed_pct(ps_y)})",
         f"Lucro líquido <b>{fmt_brl(k.get('dre_net_income'))}</b> &middot; ROE <b>{fmt_pct(k.get('roi_annualized_pct'))}</b>"
         f" &middot; Índice combinado <b>{fmt_pct(k.get('gross_combined_ratio_pct'))}</b>"],
        sp_seg,
    )
    vg, pg = prod.get("VGBL") or {}, (mk.get("previdencia") or {})
    cards += _seg_card(
        "Previdência", fmt_brl(pk.get("contributions")),
        f"{fmt_signed_pct(pk.get('contributions_yoy_pct'))} {vs}",
        [f"VGBL <b>{fmt_brl(vg.get('contributions'))}</b> ({fmt_signed_pct(vg.get('contributions_yoy_pct'))})"
         f" &middot; PGBL e tradicional <b>{fmt_brl(pg.get('ytd'))}</b> ({fmt_signed_pct(pg.get('ytd_yoy_pct'))})",
         f"Resgates <b>{fmt_brl(pk.get('surrenders'))}</b>"],
        sp_prev,
    )
    cards += _seg_card(
        "Resseguro", fmt_brl(rk.get("ceded")),
        f"{fmt_signed_pct(rk.get('ceded_yoy_pct'))} {vs}",
        ["Prêmio cedido pelas seguradoras, "
         f"<b>{fmt_pct(rk.get('local_share_pct'))}</b> para resseguradores locais",
         f"Locais: prêmio emitido <b>{fmt_brl(loc.get('issued_premium'))}</b> &middot; lucro "
         f"<b>{fmt_brl(loc.get('net_income'))}</b> &middot; índice combinado <b>{fmt_pct(loc.get('combined_ratio_pct'))}</b>"],
        sp_res,
    )
    body = (f'<p class="author">{_esc("Gabriel Cardoso Saviolli")}</p>'
            f'<p class="lede" style="margin-top:14px">Mercado segurador brasileiro &middot; {_esc(periodo)}</p>'
            f'{cards}')
    slides.append(("01_overview", _page(f"Dados públicos da SUSEP &middot; {_esc(comp)}",
                                        "Insurance Analytics <em>- Brasil</em>", body, src, sig)))

    groups = [g for g in ov.get("ranking_groups", []) if g.get("group_name") not in GROUP_PLACEHOLDERS]

    # 2. Ranking por emissão
    top = sorted(groups, key=lambda g: -(g.get("issued_premium") or 0))[:TOP_N]
    rows = [[str(i), _name(g["group_name"]), _bi(g.get("issued_premium")), fmt_pct(g.get("market_share_pct")),
             fmt_signed_pct(g.get("yoy_growth_pct")), fmt_pct(g.get("combined_ratio_pct"))]
            for i, g in enumerate(top, start=1)]
    body = ('<p class="lede">Os 10 maiores grupos em prêmio emitido bruto de seguros (danos e pessoas). '
            'Valores em R$ bilhões.</p>'
            + _table(["#", "Grupo", "Prêmio emitido", "Participação<br>de mercado", f"Variação {vs.replace('vs. ', 'vs ')}",
                      "Índice combinado"], rows))
    slides.append(("02_ranking_emissao", _page(f"Seguradoras &middot; {_esc(comp)}",
                                               "Ranking por <em>emissão</em>", body, src, sig)))

    # 3. Ranking por resultado
    eligible = [g for g in groups if (g.get("market_share_pct") or 0) >= MIN_SHARE_RESULT_RANKING
                and g.get("net_income") is not None]
    top = sorted(eligible, key=lambda g: -(g.get("net_income") or 0))[:TOP_N]
    rows = [[str(i), _name(g["group_name"]), _bi(g.get("net_income"), 2),
             fmt_signed_pct(g.get("dre_net_income_yoy_pct")), fmt_pct(g.get("roi_annualized_pct")),
             _bi(g.get("issued_premium"))]
            for i, g in enumerate(top, start=1)]
    body = ('<p class="lede">Os 10 grupos com maior lucro líquido entre as seguradoras. '
            'Valores em R$ bilhões.</p>'
            + _table(["#", "Grupo", "Lucro líquido", f"Variação {vs.replace('vs. ', 'vs ')}", "ROE anualizado",
                      "Prêmio emitido"], rows)
            + '<p class="foot-note">Lucro da DRE inteira das companhias (nas seguradoras que também têm '
              'previdência, inclui esse resultado). Só grupos com pelo menos 0,5% do prêmio de seguros.</p>')
    slides.append(("03_ranking_resultado", _page(f"Seguradoras &middot; {_esc(comp)}",
                                                 "Ranking por <em>resultado</em>", body, src, sig)))

    # 4. Ranking previdência
    pg_groups = sorted((data.get("pension") or {}).get("ranking_groups", []),
                       key=lambda g: -(g.get("contributions") or 0))[:TOP_N]
    rows = [[str(i), _name(g["group_name"]), _bi(g.get("contributions")),
             fmt_pct(g.get("share_contributions_pct")), fmt_signed_pct(g.get("contributions_yoy_pct")),
             _bi(g.get("reserves"), 0)]
            for i, g in enumerate(pg_groups, start=1)]
    body = ('<p class="lede">Os 10 maiores grupos em contribuições de previdência (VGBL, PGBL e '
            'tradicional). Valores em R$ bilhões.</p>'
            + _table(["#", "Grupo", "Contribuições", "Participação<br>de mercado", f"Variação {vs.replace('vs. ', 'vs ')}",
                      "PMBaC"], rows))
    slides.append(("04_ranking_previdencia", _page(f"Previdência &middot; {_esc(comp)}",
                                                   "Ranking da <em>previdência</em>", body, src, sig)))

    # 5. Ranking resseguradoras
    rs_groups = sorted((data.get("reinsurance") or {}).get("ranking_groups", []),
                       key=lambda g: -(g.get("ceded") or 0))[:TOP_N]
    rows = [[str(i), _name(g["group_name"]), _bi(g.get("ceded"), 2), fmt_pct(g.get("share_pct")),
             fmt_signed_pct(g.get("ceded_yoy_pct")), "Local" if g.get("is_local") else "Exterior"]
            for i, g in enumerate(rs_groups, start=1)]
    body = ('<p class="lede">Os 10 maiores resseguradores pelo prêmio que receberam das seguradoras '
            'brasileiras. Valores em R$ bilhões.</p>'
            + _table(["#", "Ressegurador", "Prêmio recebido", "Participação<br>de mercado",
                      f"Variação {vs.replace('vs. ', 'vs ')}", "Tipo"], rows))
    slides.append(("05_ranking_resseguro", _page(f"Resseguro &middot; {_esc(comp)}",
                                                 "Ranking do <em>resseguro</em>", body, src, sig)))

    total = len(slides)
    return [(stem, sec.replace(f"<span>{sig}</span></div></section>",
                               f"<span>{sig} &middot; {i}/{total}</span></div></section>"))
            for i, (stem, sec) in enumerate(slides, start=1)]


def _verb(v: Any, plural: bool) -> str:
    if v is None:
        return "ficou sem comparação"
    if v >= 0:
        return f"{'cresceram' if plural else 'cresceu'} {fmt_pct(v)}"
    return f"{'caíram' if plural else 'caiu'} {fmt_pct(abs(v))}"


def _verb_recuo(v: Any, plural: bool) -> str:
    """Como _verb, mas usa 'recuou/recuaram' na queda (texto do post)."""
    if v is not None and v < 0:
        return f"{'recuaram' if plural else 'recuou'} {fmt_pct(abs(v))}"
    return _verb(v, plural)


def _variacao(v: Any) -> str:
    """'alta de 5,7%' ou 'queda de 4,2%' para o texto do post."""
    if v is None:
        return "sem comparação"
    return f"{'alta' if v >= 0 else 'queda'} de {fmt_pct(abs(v))}"


def _por_extenso(valor: str) -> str:
    """'R$ 174,2 bi' -> 'R$ 174,2 bilhões' (mesmos dígitos do carrossel)."""
    for curto, longo in ((" tri", " trilhões"), (" bi", " bilhões"), (" mi", " milhões")):
        if valor.endswith(curto):
            return valor[: -len(curto)] + longo
    return valor


def build_compact_placeholders(data: dict[str, Any]) -> dict[str, str]:
    """Campos do modelo do post (config/linkedin/modelo_post.md), com os mesmos números do card 1."""
    from etl.social import PUBLIC_PANEL_URL

    ov = data["overview"]
    k = ov["kpis"]
    mk = (data.get("market") or {}).get("kpis") or {}
    pk = (data.get("pension") or {}).get("kpis") or {}
    prod = {p.get("product"): p for p in (data.get("pension") or {}).get("by_product", [])}
    rk = (data.get("reinsurance") or {}).get("kpis") or {}
    md, mp, pg = mk.get("danos") or {}, mk.get("pessoas") or {}, mk.get("previdencia") or {}
    total = (md.get("ytd") or 0) + (mp.get("ytd") or 0)
    prior = (md.get("ytd_ly") or 0) + (mp.get("ytd_ly") or 0)
    snap = Snapshot(period=ov["filters"], kpis=k, prior_kpis=None, macro_lobs=[], monthly_trend=[],
                    ranking_groups=[])
    words = _period_words(snap)
    titulo = " ".join(w if w in ("a", "de") else w[:1].upper() + w[1:]
                      for w in words["periodo_extenso"].split(" "))
    seg_var = (total / prior - 1) * 100 if prior else None
    return {
        **words,
        "periodo_titulo": titulo,
        "url_painel": PUBLIC_PANEL_URL,
        "seg_premio": _por_extenso(fmt_brl(total)),
        "seg_var": _variacao(seg_var),
        "danos": _por_extenso(fmt_brl(md.get("ytd"))),
        "danos_var": fmt_signed_pct(md.get("ytd_yoy_pct")),
        "pessoas": _por_extenso(fmt_brl(mp.get("ytd"))),
        "pessoas_var": fmt_signed_pct(mp.get("ytd_yoy_pct")),
        "lucro": _por_extenso(fmt_brl(k.get("dre_net_income"))),
        "roe": fmt_pct(k.get("roi_annualized_pct")),
        "ic": fmt_pct(k.get("gross_combined_ratio_pct")),
        "prev_contrib": _por_extenso(fmt_brl(pk.get("contributions"))),
        "prev_var": _variacao(pk.get("contributions_yoy_pct")),
        "vgbl_frase": _verb_recuo((prod.get("VGBL") or {}).get("contributions_yoy_pct"), False),
        "pgbl_frase": _verb_recuo(pg.get("ytd_yoy_pct"), True),
        "cedido": _por_extenso(fmt_brl(rk.get("ceded"))),
        "cedido_var": _variacao(rk.get("ceded_yoy_pct")),
        "local_share": fmt_pct(rk.get("local_share_pct")),
    }
