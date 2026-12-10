"""Monthly LinkedIn publication kit built from the read-only warehouse.

One command produces, for a chosen competence (period):

- `post.md`: the post text, filled from `config/linkedin/modelo_post.md`
- `slides/*.html` and `slides/*.png`: carousel cards (1080 x 1350, 4:5 portrait)
- `carrossel.pdf`: the same cards in one PDF, ready for a LinkedIn document post
- `dados.json`: every number used, for audit and traceability

The numbers come from the same functions that feed the web dashboard
(`ReadOnlyWarehouse.get_overview`), so the post and the dashboard never disagree.
The images are rendered by a local Chromium browser (Edge or Chrome) in headless
mode, so no extra Python dependency is needed.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from etl.config import CONFIG_DIR, DUCKDB_PATH, PROJECT_ROOT

TEMPLATE_PATH = CONFIG_DIR / "linkedin" / "modelo_post.md"
TEMPLATE_FULL_PATH = CONFIG_DIR / "linkedin" / "modelo_post_completo.md"
LOCAL_SETTINGS_PATH = CONFIG_DIR / "local.json"  # personal, gitignored
PUBLIC_PANEL_URL = "https://gcsaviolli.github.io/Insurance-Analytics/"
PUBLIC_REPO_URL = "https://github.com/Gcsaviolli/Insurance-Analytics"


def _default_output_dir() -> Path:
    """Where kits are saved. `config/local.json` may point to a personal folder.

    Example of `config/local.json` (never versioned):
        {"publicacoes_dir": "D:/Minha Pasta/Insurance Analytics/Publicacoes"}
    """
    try:
        data = json.loads(LOCAL_SETTINGS_PATH.read_text(encoding="utf-8"))
        custom = data.get("publicacoes_dir")
        if custom:
            return Path(custom) / "linkedin"
    except (OSError, ValueError, AttributeError):
        pass
    return PROJECT_ROOT / "publicacoes" / "linkedin"


DEFAULT_OUTPUT_DIR = _default_output_dir()

SLIDE_W = 1080
SLIDE_H = 1350
MIN_SHARE_FOR_HIGHLIGHT = 2.0  # macro-LoBs below 2% market share are ignored in highlights

MONTHS_PT = {
    "01": ("janeiro", "Jan"),
    "02": ("fevereiro", "Fev"),
    "03": ("março", "Mar"),
    "04": ("abril", "Abr"),
    "05": ("maio", "Mai"),
    "06": ("junho", "Jun"),
    "07": ("julho", "Jul"),
    "08": ("agosto", "Ago"),
    "09": ("setembro", "Set"),
    "10": ("outubro", "Out"),
    "11": ("novembro", "Nov"),
    "12": ("dezembro", "Dez"),
}

AUTHOR_SLOT = (
    "[SUA LEITURA: escreva aqui 2 ou 3 linhas com a sua interpretação. "
    "Apague este trecho se não quiser comentar.]"
)


# ---------------------------------------------------------------------------
# Brazilian number formatting
# ---------------------------------------------------------------------------


def _br_number(value: float, decimals: int) -> str:
    text = f"{abs(value):,.{decimals}f}"
    text = text.replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if value < 0 else "") + text


def fmt_brl(value: float | None) -> str:
    """`159340263716.8` -> `R$ 159,3 bi`."""
    if value is None:
        return "n/d"
    sign = "-" if value < 0 else ""
    v = abs(value)
    if v >= 1e9:
        decimals = 1 if v >= 1e11 else 2
        return f"{sign}R$ {_br_number(v / 1e9, decimals)} bi"
    if v >= 1e6:
        return f"{sign}R$ {_br_number(v / 1e6, 1)} mi"
    return f"{sign}R$ {_br_number(v, 0)}"


def fmt_bi(value: float | None, decimals: int = 1) -> str:
    """Compact billions with sign, for crowded charts: `-20806212031.91` -> `-20,8`."""
    if value is None:
        return "n/d"
    return ("+" if value > 0 else "") + _br_number(value / 1e9, decimals)


def fmt_pct(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return "n/d"
    return f"{_br_number(value, decimals)}%"


def fmt_signed_pct(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return "n/d"
    return ("+" if value > 0 else "") + fmt_pct(value, decimals)


def fmt_pp(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return "n/d"
    return ("+" if value > 0 else "") + f"{_br_number(value, decimals)} p.p."


def clean_lob_name(raw: str | None) -> str:
    """`05 - Automóvel` -> `Automóvel` and `11 - RURAL` -> `Rural`."""
    name = re.sub(r"^\s*\d+\s*-\s*", "", str(raw or "")).strip()
    if name.isupper():
        name = name.capitalize()
    return name or "Sem nome"


def _delta(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None:
        return None
    return round(cur - prev, 2)


def _yoy(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev in (None, 0):
        return None
    return round((cur / prev - 1.0) * 100.0, 2)


# ---------------------------------------------------------------------------
# Data snapshot
# ---------------------------------------------------------------------------


@dataclass
class Snapshot:
    period: dict[str, Any]
    kpis: dict[str, Any]
    prior_kpis: dict[str, Any] | None
    macro_lobs: list[dict[str, Any]]
    monthly_trend: list[dict[str, Any]]
    ranking_groups: list[dict[str, Any]]
    derived: dict[str, Any] = field(default_factory=dict)


def _open_warehouse(db_path: Path) -> Any:
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from dashboard.server import ReadOnlyWarehouse

    return ReadOnlyWarehouse(db_path=db_path)


def latest_period_id(db_path: Path = DUCKDB_PATH) -> str:
    """Newest competence available in the warehouse (for example `2026-09`)."""
    wh = _open_warehouse(db_path)
    try:
        cur = wh.cursor()
        return str(wh._get_reference_periods(cur)[0]["period_id"])
    finally:
        wh.close()


def collect_snapshot(period: str, db_path: Path = DUCKDB_PATH) -> Snapshot:
    """Read every number the post needs for `period` (format `AAAA-MM`)."""
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from dashboard.server import sanitize_for_json

    wh = _open_warehouse(db_path)
    try:
        cur_ov = sanitize_for_json(wh.get_overview(period=period, basis="gross"))
        filters = cur_ov["filters"]
        prior_id = f"{int(filters['year']) - 1}-{period[-2:]}"
        known = {p["period_id"] for p in wh._get_reference_periods(wh.cursor())}
        prior_kpis = None
        if prior_id in known:
            prior_kpis = sanitize_for_json(wh.get_overview(period=prior_id, basis="gross"))["kpis"]
    finally:
        wh.close()

    snap = Snapshot(
        period=filters,
        kpis=cur_ov["kpis"],
        prior_kpis=prior_kpis,
        macro_lobs=cur_ov.get("by_macro_lob", []),
        monthly_trend=cur_ov.get("monthly_trend", []),
        ranking_groups=cur_ov.get("ranking_groups", []),
    )
    snap.derived = _derive(snap)
    return snap


def collect_snapshot_from_site(period: str, site_dir: Path, group_mode: str = "curated") -> Snapshot:
    """Same snapshot, read from the published static site (`data/overview/*.json.gz`).

    Lets the kit run anywhere (no DuckDB) and guarantees the carousel shows exactly the
    numbers of the public dashboard. `site_dir` is a clone of `gh-pages` or `site_publico`.
    """
    import gzip

    base = Path(site_dir) / "data" / "overview"

    def load(pid: str) -> dict[str, Any] | None:
        f = base / f"basis-gross__group_mode-{group_mode}__period-{pid}.json.gz"
        if not f.exists():
            return None
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            return json.load(fh)

    cur = load(period)
    if cur is None:
        raise FileNotFoundError(f"Competência {period} não está no site em {base}")
    prior = load(f"{int(period[:4]) - 1}-{period[-2:]}")
    snap = Snapshot(
        period=cur["filters"],
        kpis=cur["kpis"],
        prior_kpis=prior["kpis"] if prior else None,
        macro_lobs=cur.get("by_macro_lob", []),
        monthly_trend=cur.get("monthly_trend", []),
        ranking_groups=cur.get("ranking_groups", []),
    )
    snap.derived = _derive(snap)
    return snap


def latest_site_period(site_dir: Path) -> str:
    data = json.loads((Path(site_dir) / "build.json").read_text(encoding="utf-8"))
    return str(data["periods"][0])


def _monthly_combined(rows: list[dict[str, Any]]) -> float | None:
    earned = sum(float(r.get("earned_premium") or 0) for r in rows)
    cost = sum(
        float(r.get("incurred_claims") or 0)
        + float(r.get("commission_expense") or 0)
        + float(r.get("other_expenses") or 0)
        for r in rows
    )
    return round(cost / earned * 100.0, 2) if earned else None


def _derive(snap: Snapshot) -> dict[str, Any]:
    k, p = snap.kpis, snap.prior_kpis or {}
    out: dict[str, Any] = {
        "combined_gross_delta_pp": _delta(k.get("gross_combined_ratio_pct"),
                                          p.get("gross_combined_ratio_pct")),
        "combined_net_delta_pp": _delta(k.get("net_combined_ratio_pct"),
                                        p.get("net_combined_ratio_pct")),
        "roi_delta_pp": _delta(k.get("roi_annualized_pct"), p.get("roi_annualized_pct")),
        "retention_delta_pp": _delta(k.get("retention_ratio_pct"), p.get("retention_ratio_pct")),
        "net_income_yoy_pct": k.get("dre_net_income_yoy_pct"),
        "premium_yoy_pct": k.get("yoy_growth_pct"),
        "financial_yoy_pct": _yoy(k.get("dre_financial_and_equity_result"),
                                  p.get("dre_financial_and_equity_result")),
    }

    big = [r for r in snap.macro_lobs
           if (r.get("market_share_pct") or 0) >= MIN_SHARE_FOR_HIGHLIGHT]
    with_growth = [r for r in big if r.get("yoy_growth_pct") is not None]
    # Vida individual de longo prazo: boa parte do prêmio vai para provisão matemática e não vira
    # prêmio ganho, então a margem sobre o prêmio ganho não é comparável com os outros ramos.
    # Só entram no destaque de margem os macro-ramos com prêmio ganho >= 50% do emitido.
    with_margin = [r for r in big if r.get("contribution_margin_pct") is not None
                   and (r.get("earned_premium") or 0) >= 0.5 * (r.get("issued_premium") or 0)]
    if with_growth:
        out["top_growth"] = max(with_growth, key=lambda r: r["yoy_growth_pct"])
        out["bottom_growth"] = min(with_growth, key=lambda r: r["yoy_growth_pct"])
    if with_margin:
        out["top_margin"] = max(with_margin, key=lambda r: r["contribution_margin_pct"])
        out["bottom_margin"] = min(with_margin, key=lambda r: r["contribution_margin_pct"])

    trend = sorted(snap.monthly_trend, key=lambda r: int(r["anomes"]))
    if len(trend) >= 15:
        last3, prev3 = trend[-3:], trend[-15:-12]
        out["trend_last3"] = {
            "from": int(last3[0]["anomes"]),
            "to": int(last3[-1]["anomes"]),
            "combined_pct": _monthly_combined(last3),
            "prior_combined_pct": _monthly_combined(prev3),
        }
    return out


# ---------------------------------------------------------------------------
# Post text
# ---------------------------------------------------------------------------


def _period_words(snap: Snapshot) -> dict[str, str]:
    year = int(snap.period["year"])
    month = str(snap.period.get("period", ""))[-2:] or "12"
    long_m, short_m = MONTHS_PT[month]
    if month == "12":
        extenso = f"ano de {year}"
        curto = f"{year}"
    elif month == "01":
        extenso = f"janeiro de {year}"
        curto = f"janeiro de {year}"
    else:
        extenso = f"janeiro a {long_m} de {year}"
        curto = f"janeiro a {long_m} de {year}"
    return {
        "periodo_extenso": extenso[0].upper() + extenso[1:],
        "periodo_curto": curto,
        "competencia": f"{short_m}/{year}",
        "ano": str(year),
        "ano_anterior": str(year - 1),
    }


def _ym_label(anomes: int) -> str:
    s = str(anomes)
    return f"{MONTHS_PT[s[4:6]][1].lower()}/{s[:4]}"


def build_placeholders(snap: Snapshot) -> dict[str, str]:
    k, d = snap.kpis, snap.derived
    words = _period_words(snap)
    prem_yoy = d.get("premium_yoy_pct")
    if prem_yoy is None:
        var_frase = "sem base de comparação disponível"
    elif prem_yoy >= 0:
        var_frase = f"alta de {fmt_pct(prem_yoy)}"
    else:
        var_frase = f"queda de {fmt_pct(abs(prem_yoy))}"

    dg = ""
    if "top_growth" in d:
        tg, bg = d["top_growth"], d["bottom_growth"]
        dg = (f"Entre os maiores ramos, {clean_lob_name(tg['lob_group_name'])} "
              f"liderou o crescimento ({fmt_signed_pct(tg['yoy_growth_pct'])})")
        if bg is not tg:
            verb = "a maior retração" if bg["yoy_growth_pct"] < 0 else "o menor avanço"
            dg += (f" e {clean_lob_name(bg['lob_group_name'])} teve {verb} "
                   f"({fmt_signed_pct(bg['yoy_growth_pct'])})")
        dg += "."

    dm = ""
    if "top_margin" in d:
        tm, bm = d["top_margin"], d["bottom_margin"]
        dm = (f"A maior margem entre os grandes ramos ficou com "
              f"{clean_lob_name(tm['lob_group_name'])} ({fmt_pct(tm['contribution_margin_pct'])})"
              f" e a menor com {clean_lob_name(bm['lob_group_name'])} "
              f"({fmt_pct(bm['contribution_margin_pct'])}).")

    dt = "Sem série mensal suficiente para comparar o último trimestre."
    t = d.get("trend_last3")
    if t and t["combined_pct"] is not None and t["prior_combined_pct"] is not None:
        diff = t["combined_pct"] - t["prior_combined_pct"]
        movimento = "piora" if diff > 0 else "melhora"
        dt = (f"Olhando só os últimos três meses ({_ym_label(t['from'])} a {_ym_label(t['to'])}),"
              f" o índice combinado mensal ficou em {fmt_pct(t['combined_pct'])}, contra "
              f"{fmt_pct(t['prior_combined_pct'])} no mesmo trimestre do ano anterior. "
              f"Uma {movimento} de {fmt_pp(abs(diff)).lstrip('+')} na subscrição recente.")

    audit_note = (
        "Competência de fechamento, com demonstrações financeiras publicadas."
        if snap.period.get("is_df_audit_base")
        else "Dados mensais enviados pelas companhias à SUSEP, sem auditoria intermediária."
    )

    return {
        **words,
        "premio_emitido": fmt_brl(k.get("gross_issued_premium")),
        "variacao_premio": fmt_signed_pct(prem_yoy),
        "variacao_premio_frase": var_frase,
        "ic_bruto": fmt_pct(k.get("gross_combined_ratio_pct")),
        "ic_bruto_delta": fmt_pp(d.get("combined_gross_delta_pp")),
        "ic_retido": fmt_pct(k.get("net_combined_ratio_pct")),
        "margem_bruta": fmt_brl(k.get("gross_contribution_margin")),
        "margem_bruta_pct": fmt_pct(k.get("gross_contribution_margin_pct")),
        "premio_cedido": fmt_brl(k.get("ceded_reinsurance_premium")),
        "retencao": fmt_pct(k.get("retention_ratio_pct")),
        "impacto_resseguro": fmt_brl(k.get("reinsurance_net_impact")),
        "lucro_liquido": fmt_brl(k.get("dre_net_income")),
        "variacao_lucro": fmt_signed_pct(d.get("net_income_yoy_pct")),
        "roi": fmt_pct(k.get("roi_annualized_pct")),
        "resultado_financeiro": fmt_brl(k.get("dre_financial_and_equity_result")),
        "destaque_crescimento": dg,
        "destaque_margem": dm,
        "destaque_tendencia": dt,
        "leitura_do_autor": AUTHOR_SLOT,
        "nota_auditoria": audit_note,
        "link_painel": _panel_link(
            str(snap.period.get("period") or snap.period.get("period_id") or "")
        ),
    }


def _panel_link(period_id: str) -> str:
    """Line with the public dashboard link, or empty while there is no public page.

    Set it in config/local.json: {"painel_publico_url": "https://<usuario>.github.io/<repositorio>/"}
    """
    try:
        url = str(json.loads(LOCAL_SETTINGS_PATH.read_text(encoding="utf-8")).get("painel_publico_url") or "")
    except (OSError, ValueError, AttributeError):
        url = ""
    if not url.startswith("https://"):
        url = PUBLIC_PANEL_URL
    url = url if url.endswith("/") else url + "/"
    return f"Painel interativo com todos os números da competência: {url}#report/{period_id}"


_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


def render_post(template: str, values: dict[str, str]) -> tuple[str, list[str]]:
    """Fill `{{nome}}` placeholders. Returns the text and any unknown placeholder names."""
    unknown: list[str] = []

    def repl(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in values:
            unknown.append(key)
            return m.group(0)
        return values[key]

    text = _PLACEHOLDER_RE.sub(repl, template)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text, unknown


# ---------------------------------------------------------------------------
# SVG charts (pure Python, no plotting library)
# ---------------------------------------------------------------------------

VIOLET = "#7C3AED"
VIOLET_L = "#A78BFA"
GOLD = "#C4B5FD"  # destaque em lilás: a identidade é só em tons de roxo
GOLD_L = "#DDD6FE"
INK = "#F8F7FC"
MUTED = "#9C96B0"
BORDER = "#262038"
NEG = "#E0607E"


def _esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _svg_open(width: float, height: float) -> str:
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            'xmlns="http://www.w3.org/2000/svg">')


def svg_hbars(rows: list[dict[str, Any]], width: int, color: str,
              label_w: int = 330, row_h: int = 78, ref_line: float | None = None,
              ref_label: str = "") -> str:
    """Horizontal bars. Each row: label, value, text (value label), sub (small note)."""
    values = [float(r["value"]) for r in rows]
    vmax = max([0.0, *values])
    vmin = min([0.0, *values])
    if ref_line is not None:
        vmax = max(vmax, ref_line)
    span = (vmax - vmin) or 1.0
    plot_w = width - label_w - 190
    x0 = label_w + plot_w * (-vmin / span)
    height = row_h * len(rows) + 30
    parts = [_svg_open(width, height)]
    for i, r in enumerate(rows):
        y = 10 + i * row_h
        v = float(r["value"])
        w = plot_w * abs(v) / span
        x = x0 if v >= 0 else x0 - w
        fill = color if v >= 0 else NEG
        parts.append(f'<text x="0" y="{y + 30}" class="lbl">{_esc(r["label"])}</text>')
        if r.get("sub"):
            parts.append(f'<text x="0" y="{y + 58}" class="sub">{_esc(r["sub"])}</text>')
        parts.append(f'<rect x="{x:.1f}" y="{y + 8}" width="{max(w, 2):.1f}" height="38" '
                     f'rx="2" fill="{fill}"/>')
        tx = (x0 + w + 14) if v >= 0 else (x0 + 14)
        parts.append(f'<text x="{tx:.1f}" y="{y + 36}" class="val">{_esc(r["text"])}</text>')
    parts.append(f'<line x1="{x0:.1f}" y1="4" x2="{x0:.1f}" y2="{height - 20}" '
                 f'stroke="{BORDER}" stroke-width="2"/>')
    if ref_line is not None:
        rx = x0 + plot_w * ref_line / span
        parts.append(f'<line x1="{rx:.1f}" y1="0" x2="{rx:.1f}" y2="{height - 16}" '
                     f'stroke="{GOLD}" stroke-width="2" stroke-dasharray="6 6"/>')
        parts.append(f'<text x="{rx:.1f}" y="{height - 0}" class="ref" text-anchor="middle">'
                     f'{_esc(ref_label)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_waterfall(steps: list[dict[str, Any]], width: int, height: int) -> str:
    """Vertical waterfall. Each step: label, value, kind in {start, delta, total}, text."""
    running = 0.0
    bars: list[tuple[float, float, dict[str, Any]]] = []
    for s in steps:
        v = float(s["value"])
        if s["kind"] in ("start", "total"):
            lo, hi = sorted((0.0, v))
            running = v
        else:
            lo, hi = sorted((running, running + v))
            running += v
        bars.append((lo, hi, s))
    vmin = min(0.0, *[b[0] for b in bars])
    vmax = max(0.0, *[b[1] for b in bars])
    top, bottom = 70, 150
    plot_h = height - top - bottom
    span = (vmax - vmin) or 1.0

    def ypos(v: float) -> float:
        return top + plot_h * (vmax - v) / span

    n = len(bars)
    slot = width / n
    bw = min(96.0, slot * 0.62)
    parts = [_svg_open(width, height)]
    parts.append(f'<line x1="0" y1="{ypos(0):.1f}" x2="{width}" y2="{ypos(0):.1f}" '
                 f'stroke="{BORDER}" stroke-width="2"/>')
    prev_end: float | None = None
    for i, (lo, hi, s) in enumerate(bars):
        cx = slot * i + slot / 2
        x = cx - bw / 2
        if s["kind"] in ("start", "total"):
            fill = GOLD if s["kind"] == "total" else VIOLET
        else:
            fill = VIOLET_L if float(s["value"]) >= 0 else NEG
        y1, y2 = ypos(hi), ypos(lo)
        parts.append(f'<rect x="{x:.1f}" y="{y1:.1f}" width="{bw:.1f}" '
                     f'height="{max(y2 - y1, 2):.1f}" rx="2" fill="{fill}"/>')
        if prev_end is not None:
            parts.append(f'<line x1="{x - (slot - bw):.1f}" y1="{ypos(prev_end):.1f}" '
                         f'x2="{x:.1f}" y2="{ypos(prev_end):.1f}" stroke="{MUTED}" '
                         'stroke-width="1.5" stroke-dasharray="4 4"/>')
        end_val = hi if (s["kind"] != "delta" or float(s["value"]) >= 0) else lo
        if s["kind"] in ("start", "total"):
            end_val = float(s["value"])
        prev_end = end_val
        ty = y1 - 14 if float(s["value"]) >= 0 or s["kind"] != "delta" else y2 + 32
        parts.append(f'<text x="{cx:.1f}" y="{ty:.1f}" class="wval" text-anchor="middle">'
                     f'{_esc(s["text"])}</text>')
        label_lines = str(s["label"]).split("\n")
        for j, line in enumerate(label_lines):
            parts.append(f'<text x="{cx:.1f}" y="{height - bottom + 44 + j * 28:.1f}" '
                         f'class="wlbl" text-anchor="middle">{_esc(line)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_trend(trend: list[dict[str, Any]], width: int, height: int) -> str:
    """Monthly issued premium bars (violet) and monthly combined ratio line (gold)."""
    rows = sorted(trend, key=lambda r: int(r["anomes"]))[-24:]
    top, bottom, left, right = 60, 90, 20, 20
    plot_h = height - top - bottom
    plot_w = width - left - right
    prem = [float(r.get("issued_premium") or 0) / 1e9 for r in rows]
    comb = [_monthly_combined([r]) or 0.0 for r in rows]
    pmax = max(prem) * 1.15 if prem else 1.0
    cmin, cmax = min(comb) - 6, max(comb) + 4
    slot = plot_w / max(len(rows), 1)
    parts = [_svg_open(width, height)]
    pts = []
    for i, r in enumerate(rows):
        cx = left + slot * i + slot / 2
        bh = plot_h * prem[i] / pmax
        parts.append(f'<rect x="{cx - slot * 0.33:.1f}" y="{top + plot_h - bh:.1f}" '
                     f'width="{slot * 0.66:.1f}" height="{bh:.1f}" rx="2" fill="{VIOLET}" '
                     'fill-opacity="0.75"/>')
        cy = top + plot_h * (cmax - comb[i]) / (cmax - cmin)
        pts.append(f"{cx:.1f},{cy:.1f}")
        s = str(r["anomes"])
        if s[4:6] in ("01", "07") or i == len(rows) - 1:
            parts.append(f'<text x="{cx:.1f}" y="{height - bottom + 36}" class="wlbl" '
                         f'text-anchor="middle">{MONTHS_PT[s[4:6]][1]}/{s[2:4]}</text>')
    parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{GOLD}" '
                 'stroke-width="4" stroke-linejoin="round"/>')
    for i in (0, len(rows) - 1):
        x, y = pts[i].split(",")
        parts.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{GOLD_L}"/>')
        anchor = "start" if i == 0 else "end"
        parts.append(f'<text x="{x}" y="{float(y) - 22:.1f}" class="wval" '
                     f'text-anchor="{anchor}">{fmt_pct(comb[i])}</text>')
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Slides
# ---------------------------------------------------------------------------

SLIDE_CSS = f"""
@page {{ size: {SLIDE_W}px {SLIDE_H}px; margin: 0; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ background: #08070B; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.slide {{ width: {SLIDE_W}px; height: {SLIDE_H}px; padding: 84px 84px 72px; position: relative;
  overflow: hidden; color: {INK}; background: #08070B;
  font-family: 'Segoe UI', 'Inter', Arial, sans-serif; page-break-after: always;
  display: flex; flex-direction: column; }}
.slide::before {{ content: ""; position: absolute; inset: 28px; border: 1px solid {BORDER};
  border-radius: 3px; pointer-events: none; }}
.kicker {{ font-size: 22px; letter-spacing: 4px; text-transform: uppercase; color: {VIOLET_L};
  font-weight: 600; }}
h1 {{ font-family: 'Newsreader', Georgia, serif; font-weight: 500; font-size: 68px;
  line-height: 1.08; margin-top: 22px; }}
h1 em {{ color: {GOLD_L}; font-style: italic; }}
.lede {{ font-size: 30px; line-height: 1.4; color: #CFCADF; margin-top: 26px; }}
.chart {{ margin-top: 44px; flex: 1; }}
.num, .val, .wval {{ font-family: 'JetBrains Mono', Consolas, monospace; }}
svg .lbl {{ font: 600 28px 'Segoe UI', Arial, sans-serif; fill: {INK}; }}
svg .sub {{ font: 22px 'Segoe UI', Arial, sans-serif; fill: {MUTED}; }}
svg .val {{ font: 600 27px 'JetBrains Mono', Consolas, monospace; fill: {INK}; }}
svg .wval {{ font: 600 25px 'JetBrains Mono', Consolas, monospace; fill: {INK};
  paint-order: stroke; stroke: #08070B; stroke-width: 6px; stroke-linejoin: round; }}
svg .wlbl {{ font: 22px 'Segoe UI', Arial, sans-serif; fill: {MUTED}; }}
svg .hlbl {{ font: 21px 'Segoe UI', Arial, sans-serif; fill: {INK}; }}
svg .hval {{ font: 600 21px 'JetBrains Mono', Consolas, monospace; fill: {INK}; }}
svg .ref {{ font: 600 22px 'Segoe UI', Arial, sans-serif; fill: {GOLD_L}; }}
.tiles {{ display: grid; grid-template-columns: 1fr 1fr; gap: 22px; margin-top: 56px; }}
.tile {{ background: #100E17; border: 1px solid {BORDER}; border-radius: 3px; padding: 34px 32px; }}
.tile .t {{ font-size: 22px; color: {MUTED}; letter-spacing: 1px; text-transform: uppercase; }}
.tile .n {{ font-family: 'JetBrains Mono', Consolas, monospace; font-size: 54px; font-weight: 600;
  margin-top: 14px; color: {INK}; }}
.tile .n.gold {{ color: {GOLD_L}; }}
.tile .d {{ font-family: 'JetBrains Mono', Consolas, monospace; font-size: 24px; margin-top: 10px;
  color: {VIOLET_L}; }}
.legend {{ display: flex; gap: 34px; font-size: 22px; color: {MUTED}; margin-top: 18px; }}
.legend i {{ display: inline-block; width: 22px; height: 14px; margin-right: 10px;
  border-radius: 2px; vertical-align: middle; }}
.note {{ font-size: 22px; color: {MUTED}; line-height: 1.5; margin-top: 18px; }}
.foot {{ display: flex; justify-content: space-between; font-size: 19px; color: {MUTED};
  border-top: 1px solid {BORDER}; padding-top: 22px; margin-top: auto; }}
.list {{ margin-top: 40px; font-size: 28px; line-height: 1.55; color: #CFCADF; }}
.list p {{ margin-bottom: 22px; }}
.list b {{ color: {INK}; }}
.author {{ font-size: 26px; color: {MUTED}; margin-top: 14px; letter-spacing: 0.5px; }}
.rtable {{ width: 100%; border-collapse: collapse; margin-top: 44px; font-size: 25px; }}
.rtable th {{ text-align: left; font-size: 19px; letter-spacing: 1px; text-transform: uppercase;
  color: {MUTED}; font-weight: 600; padding: 0 10px 16px; border-bottom: 1px solid {BORDER}; }}
.slide.slide-dense {{ padding: 76px 46px 64px; }}
.rtable.dense {{ font-size: 16px; margin-top: 28px; table-layout: auto; }}
.rtable.dense th {{ font-size: 11px; letter-spacing: 0; padding: 0 3.5px 14px; vertical-align: bottom;
  line-height: 1.25; hyphens: none; overflow-wrap: normal; }}
.rtable.dense td {{ padding: 14px 3.5px; line-height: 1.25; }}
.rtable.dense .num {{ font-size: 14.5px; white-space: nowrap; }}
.rtable td {{ padding: 17px 10px; border-bottom: 1px solid {BORDER}; color: {INK}; }}
.rtable .r {{ text-align: right; }}
.rtable .num {{ font-family: 'JetBrains Mono', Consolas, monospace; font-size: 24px; }}
.rtable tr:last-child td {{ border-bottom: none; }}
.rtable.mid {{ font-size: 23px; margin-top: 36px; }}
.rtable.mid th {{ font-size: 15px; letter-spacing: 0.5px; padding: 0 8px 14px; vertical-align: bottom;
  line-height: 1.25; }}
.rtable.mid td {{ padding: 15px 8px; line-height: 1.2; }}
.rtable.mid .num {{ font-size: 22px; white-space: nowrap; }}
.cover-tiles {{ margin-top: 40px; }}
.cover-tiles .tile {{ padding: 26px 28px; }}
.cover-tiles .tile .n {{ font-size: 46px; }}
"""


def _page(
    kicker: str, title: str, body: str, foot_left: str, foot_right: str, dense: bool = False
) -> str:
    cls = "slide slide-dense" if dense else "slide"
    return (f'<section class="{cls}"><div class="kicker">{kicker}</div><h1>{title}</h1>'
            f'{body}<div class="foot"><span>{foot_left}</span><span>{foot_right}</span></div>'
            "</section>")


# Ordem dos quadros do Summary do painel. O carrossel segue a mesma sequência, para o post do
# mês e a aba Summary contarem a mesma história com os mesmos números.
SUMMARY_SECTIONS = [
    ("ranking", "Ranking"),
    ("indicadores", "Indicadores"),
    ("tendencia", "Tendência mensal"),
    ("dre", "DRE do mercado"),
    ("ramos", "Margem por ramo"),
    ("resseguro", "Resseguro"),
    ("rentabilidade", "Rentabilidade"),
]

SCOPE_TEXT = ("Mercado de seguros de danos e pessoas, no mesmo escopo do Painel de Inteligência "
              "da SUSEP")


def dre_ladder(k: dict[str, Any]) -> list[tuple[str, float | None, str]]:
    """Linhas da DRE com os mesmos nomes e a mesma ordem do painel (report.js, dreLadder).

    Base bruta, como o Quadro 23. kind: start, delta ou total.
    """

    def val(key: str) -> float | None:
        v = k.get(key)
        return None if v is None else float(v)

    lair, operating = val("dre_lair"), val("dre_operating_result")
    non_op = None if lair is None or operating is None else lair - operating
    head: list[tuple[str, float | None, str]] = []
    if k.get("q23_seg_earned_premium") is not None:
        earned = val("q23_seg_earned_premium") or 0.0
        claims = val("q23_seg_claims") or 0.0
        acq = val("q23_seg_acquisition") or 0.0
        reins = val("q23_seg_reinsurance_net") or 0.0
        other = val("dre_technical_other")
        if other is None:
            other = (val("dre_technical_result") or 0.0) - (earned + claims + acq + reins)
        head = [
            ("Prêmio ganho bruto", earned, "start"),
            ("Sinistros ocorridos brutos", claims, "delta"),
            ("Custos de aquisição brutos", acq, "delta"),
            ("Resultado com resseguro", reins, "delta"),
            ("Outros técnicos", other, "delta"),
        ]
    tech_kind = "total" if head else "start"
    return head + [
        ("Resultado técnico", val("dre_technical_result"), tech_kind),
        ("Outras receitas e despesas operacionais", val("dre_other_operational_do"), "delta"),
        ("Despesas administrativas", val("dre_admin_expenses_da"), "delta"),
        ("Despesas com tributos", val("dre_tax_expenses"), "delta"),
        ("Resultado técnico após despesas", val("dre_technical_post_da_do_trib"), "total"),
        ("Resultado financeiro", val("dre_financial_result"), "delta"),
        ("Resultado patrimonial", val("dre_equity_result"), "delta"),
        ("Resultado operacional", operating, "total"),
        ("Ganhos e perdas não operacionais", non_op, "delta"),
        ("Resultado antes de impostos (LAIR)", lair, "total"),
        ("IR, CSLL e participações", val("dre_income_taxes_and_part"), "delta"),
        ("Resultado do exercício", val("dre_net_income"), "total"),
    ]


def reins_bridge_rows(b: dict[str, Any]) -> list[tuple[str, float | None, float | None, float | None, str]]:
    """Ponte do resseguro com as mesmas linhas do painel (report.js, reinsBridgeRows)."""

    def val(key: str) -> float | None:
        v = b.get(key)
        return None if v is None else float(v)

    def neg(key: str) -> float | None:
        v = val(key)
        return None if v is None else -v

    def pp(net: str, gross: str) -> float | None:
        x, y = val(net), val(gross)
        return None if x is None or y is None else x - y

    comm = val("reinsurance_commission_recovered") or 0.0
    acq_net = val("net_commission_expense")
    if acq_net is None:
        acq_net = val("gross_commission_expense")

    def other(earned: float | None, claims: float | None, acq: float | None, cm: float | None) -> float | None:
        if None in (earned, claims, acq, cm):
            return None
        return earned - claims - acq - cm  # type: ignore[operator]

    g_other = other(val("gross_earned_premium"), val("gross_incurred_claims"), val("gross_commission_expense"),
                    val("gross_contribution_margin"))
    n_other = other(val("net_earned_premium"), val("net_incurred_claims"), acq_net, val("net_contribution_margin"))
    return [
        ("Prêmio emitido", val("gross_issued_premium"), neg("ceded_reinsurance_premium"),
         val("retained_issued_premium"), "money"),
        ("Prêmio ganho", val("gross_earned_premium"), neg("ceded_earned_reinsurance_expense"),
         val("net_earned_premium"), "money"),
        ("Sinistros ocorridos", val("gross_incurred_claims"), neg("ceded_claims_recovered"),
         val("net_incurred_claims"), "money"),
        ("Custos de aquisição", val("gross_commission_expense"), -comm, acq_net, "money"),
        ("Outras despesas técnicas", g_other,
         None if g_other is None or n_other is None else n_other - g_other, n_other, "money"),
        ("Margem de contribuição", val("gross_contribution_margin"), val("reinsurance_net_impact"),
         val("net_contribution_margin"), "money"),
        ("Sinistralidade", val("gross_loss_ratio_pct"), pp("net_loss_ratio_pct", "gross_loss_ratio_pct"),
         val("net_loss_ratio_pct"), "pct"),
        ("Custos de aquisição / prêmio ganho", val("gross_commercial_ratio_pct"),
         pp("net_commercial_expense_ratio_pct", "gross_commercial_ratio_pct"),
         val("net_commercial_expense_ratio_pct"), "pct"),
        ("Índice combinado operacional", val("gross_combined_ratio_pct"),
         pp("net_combined_ratio_pct", "gross_combined_ratio_pct"), val("net_combined_ratio_pct"), "pct"),
        ("Margem de contribuição %", val("gross_contribution_margin_pct"),
         pp("net_contribution_margin_pct", "gross_contribution_margin_pct"),
         val("net_contribution_margin_pct"), "pct"),
    ]


# Colunas dos rankings do painel (app.js: getMasterColumns e MACRO_LOB_COLS), na mesma ordem.
RANKING_HEADERS = ["#", "Grupo", "Prêmio emitido bruto", "Participação %", "Variação anual %", "Retenção %",
                   "Margem de contribuição", "Margem de contribuição %", "Sinistralidade %",
                   "Índice combinado operacional %", "Lucro líquido", "Patrimônio líquido"]
MACRO_HEADERS = ["Macro-ramo", "Prêmio emitido bruto", "Retenção %", "Variação anual %", "Participação %",
                 "Prêmio ganho bruto", "Sinistros ocorridos brutos", "Custos de aquisição brutos",
                 "Margem de contribuição", "Sinistralidade %", "Custos de aquisição brutos %",
                 "Índice combinado operacional %", "Seguradoras"]


def svg_hwaterfall(steps: list[tuple[str, float | None, str]], width: int, height: int) -> str:
    """Waterfall deitado: o nome inteiro de cada linha à esquerda, a barra à direita."""
    label_w, value_w = 400, 120
    plot_x, plot_w = label_w + 10, width - label_w - value_w - 20
    bars: list[tuple[float, float, str, float, str]] = []
    running = 0.0
    for label, v, kind in steps:
        x = float(v or 0.0)
        if kind in ("start", "total"):
            lo, hi = sorted((0.0, x))
            running = x
        else:
            lo, hi = sorted((running, running + x))
            running += x
        bars.append((lo, hi, label, x, kind))
    vmin = min(0.0, *[b[0] for b in bars])
    vmax = max(0.0, *[b[1] for b in bars])
    span = (vmax - vmin) or 1.0
    row_h = height / len(bars)

    def xpos(v: float) -> float:
        return plot_x + plot_w * (v - vmin) / span

    parts = [_svg_open(width, height)]
    parts.append(f'<line x1="{xpos(0):.1f}" y1="0" x2="{xpos(0):.1f}" y2="{height}" stroke="{BORDER}" stroke-width="2"/>')
    for i, (lo, hi, label, x, kind) in enumerate(bars):
        cy = row_h * i + row_h / 2
        if kind in ("start", "total"):
            fill = GOLD if kind == "total" else VIOLET
        else:
            fill = VIOLET_L if x >= 0 else NEG
        x1, x2 = xpos(lo), xpos(hi)
        bh = min(26.0, row_h * 0.62)
        parts.append(f'<rect x="{x1:.1f}" y="{cy - bh / 2:.1f}" width="{max(x2 - x1, 2):.1f}" '
                     f'height="{bh:.1f}" rx="2" fill="{fill}"/>')
        weight = "600" if kind in ("start", "total") else "400"
        parts.append(f'<text x="0" y="{cy + 7:.1f}" class="hlbl" font-weight="{weight}">{_esc(label)}</text>')
        text = fmt_bi(x, 1).lstrip("+") if kind != "delta" else fmt_bi(x, 1)
        parts.append(f'<text x="{width}" y="{cy + 7:.1f}" class="hval" text-anchor="end">{_esc(text)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _table(head: list[str], rows: list[list[str]], num_from: int = 1, dense: bool = False,
           mid: bool = False) -> str:
    th = "".join(f'<th class="{"r" if i >= num_from else ""}">{_esc(h)}</th>' for i, h in enumerate(head))
    trs = "".join(
        "<tr>" + "".join(f'<td class="{"r num" if i >= num_from else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>"
        for r in rows
    )
    cls = "rtable dense" if dense else ("rtable mid" if mid else "rtable")
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>'


def build_slides(snap: Snapshot, signature: str, include_ranking: bool = True) -> list[tuple[str, str]]:
    """Return a list of (file stem, section HTML), na ordem dos quadros do Summary."""
    k, d = snap.kpis, snap.derived
    bridge = k.get("reinsurance_bridge") or {}
    words = _period_words(snap)
    comp = words["competencia"]
    src = "Fonte: SUSEP (SES e Quadro 23)"
    sig = _esc(signature)
    width = SLIDE_W - 168
    slides: list[tuple[str, str]] = []
    numbers = {key: i for i, (key, _) in enumerate(SUMMARY_SECTIONS, start=1)}

    def kick(key: str) -> str:
        label = dict(SUMMARY_SECTIONS)[key]
        return f"Summary {numbers[key]:02d} &middot; {_esc(label)} &middot; {_esc(comp)}"

    month = str(snap.period.get("period") or snap.period.get("period_id") or "")[-2:] or "12"
    vs_lbl = "em 12 meses" if month == "12" else f"vs. {words['ano_anterior']}"
    ind_title = "Os números <em>do ano</em>" if month == "12" else "Os números <em>do acumulado</em>"

    # Capa
    bullets = []
    if "top_growth" in d:
        tg = d["top_growth"]
        bullets.append(f"<b>{_esc(clean_lob_name(tg['lob_group_name']))}</b> lidera o "
                       f"crescimento entre os grandes ramos ({fmt_signed_pct(tg['yoy_growth_pct'])})")
    bullets.append(f"Índice combinado bruto de <b>{fmt_pct(k.get('gross_combined_ratio_pct'))}</b> "
                   f"e retido de <b>{fmt_pct(k.get('net_combined_ratio_pct'))}</b>")
    bullets.append(f"Lucro líquido de <b>{fmt_brl(k.get('dre_net_income'))}</b> "
                   f"({fmt_signed_pct(d.get('net_income_yoy_pct'))} {vs_lbl})")
    cover_tiles = "".join(
        f'<div class="tile"><div class="t">{t}</div><div class="n{c}">{n}</div>'
        f'<div class="d">{dd}</div></div>'
        for t, n, dd, c in [
            ("Prêmio emitido", fmt_brl(k.get("gross_issued_premium")),
             f"{fmt_signed_pct(d.get('premium_yoy_pct'))} {vs_lbl}", ""),
            ("Índice combinado bruto", fmt_pct(k.get("gross_combined_ratio_pct")),
             f"{fmt_pp(d.get('combined_gross_delta_pp'))} {vs_lbl}", ""),
            ("Lucro líquido", fmt_brl(k.get("dre_net_income")),
             f"{fmt_signed_pct(d.get('net_income_yoy_pct'))} {vs_lbl}", " gold"),
            ("ROE anualizado", fmt_pct(k.get("roi_annualized_pct")),
             f"{fmt_pp(d.get('roi_delta_pp'))} {vs_lbl}", " gold"),
        ]
    )
    cover_body = (f'<p class="author">{_esc("Gabriel Cardoso Saviolli")}</p>'
                  f'<p class="lede">Mercado de seguros de danos e pessoas &middot; '
                  f'{_esc(words["periodo_extenso"].lower() if words["periodo_extenso"].startswith("Janeiro") else words["periodo_extenso"])}</p>'
                  f'<div class="tiles cover-tiles">{cover_tiles}</div>'
                  '<div class="list" style="margin-top:36px">' + "".join(f"<p>{b}</p>" for b in bullets[:1])
                  + "</div>")
    slides.append(("00_capa", _page(f"Dados públicos da SUSEP &middot; {_esc(comp)}",
                                    "Insurance Analytics <em>- Brasil</em>", cover_body, src, sig)))

    # 01 Ranking: as mesmas colunas, na mesma ordem, do ranking do painel. Nome inteiro.
    if include_ranking and snap.ranking_groups:
        top = snap.ranking_groups[:10]

        def margin_pct(r: dict[str, Any]) -> float | None:
            if r.get("technical_margin_pct") is not None:
                return r.get("technical_margin_pct")
            earned, uw = r.get("earned_premium"), r.get("underwriting_result")
            return uw / earned * 100 if earned and earned > 0 and uw is not None else None

        def bi(v: Any, d: int = 1) -> str:
            return fmt_bi(v, d).lstrip("+") if v is not None else "N/D"

        rows = [[
            str(r.get("rank") or i + 1),
            _esc(str(r.get("group_name") or "")),
            bi(r.get("issued_premium")),
            fmt_pct(r.get("market_share_pct")),
            fmt_signed_pct(r.get("yoy_growth_pct")),
            fmt_pct(r.get("retention_ratio_pct")),
            bi(r.get("underwriting_result"), 2),
            fmt_pct(margin_pct(r)),
            fmt_pct(r.get("loss_ratio_pct")),
            fmt_pct(r.get("combined_ratio_pct")),
            bi(r.get("net_income", r.get("dre_net_income")), 2),
            bi(r.get("equity", r.get("total_equity")), 1),
        ] for i, r in enumerate(top)]
        # As 12 colunas do ranking do painel, divididas em dois cards para ficarem legíveis no
        # celular: mesmos rótulos e mesma ordem, primeiro tamanho e depois resultado.
        size_cols, result_cols = [0, 1, 2, 3, 4, 5], [0, 1, 6, 7, 8, 9, 10, 11]
        body = ('<p class="lede">Os 10 maiores grupos econômicos por prêmio emitido bruto. '
                'Valores em R$ bilhões.</p>'
                + _table([RANKING_HEADERS[c] for c in size_cols],
                         [[r[c] for c in size_cols] for r in rows], num_from=2, mid=True))
        slides.append(("01_ranking", _page(kick("ranking"), "Os maiores <em>grupos</em>", body, src, sig)))
        body = ('<p class="lede">Os mesmos 10 grupos: subscrição e resultado. '
                'Valores em R$ bilhões.</p>'
                + _table([RANKING_HEADERS[c] for c in result_cols],
                         [[r[c] for c in result_cols] for r in rows], num_from=2, mid=True))
        slides.append(("01b_ranking_resultado",
                       _page(kick("ranking"), "Quem <em>entrega resultado</em>", body, src, sig)))

    # 02 Indicadores
    tiles = "".join(
        f'<div class="tile"><div class="t">{t}</div><div class="n{c}">{n}</div>'
        f'<div class="d">{dd}</div></div>'
        for t, n, dd, c in [
            ("Prêmio emitido", fmt_brl(k.get("gross_issued_premium")),
             f"{fmt_signed_pct(d.get('premium_yoy_pct'))} {vs_lbl}", ""),
            ("Índice combinado bruto", fmt_pct(k.get("gross_combined_ratio_pct")),
             f"{fmt_pp(d.get('combined_gross_delta_pp'))} {vs_lbl}", ""),
            ("Sinistralidade bruta", fmt_pct(bridge.get("gross_loss_ratio_pct")), "sinistros sobre prêmio ganho", ""),
            ("Custos de aquisição brutos", fmt_pct(bridge.get("gross_commercial_ratio_pct")),
             f"retidos: {fmt_pct(bridge.get('net_commercial_expense_ratio_pct'))}", ""),
            ("Lucro líquido", fmt_brl(k.get("dre_net_income")),
             f"{fmt_signed_pct(d.get('net_income_yoy_pct'))} {vs_lbl}", " gold"),
            ("ROE anualizado", fmt_pct(k.get("roi_annualized_pct")),
             f"{fmt_pp(d.get('roi_delta_pp'))} {vs_lbl}", " gold"),
        ]
    )
    slides.append(("02_indicadores", _page(kick("indicadores"), ind_title,
                                           f'<div class="tiles">{tiles}</div>', src, sig)))

    # 03 Tendência mensal
    body = ('<p class="lede">Prêmio emitido de cada mês e índice combinado mensal.</p>'
            f'<div class="chart">{svg_trend(snap.monthly_trend, width, 700)}</div>'
            f'<div class="legend"><span><i style="background:{VIOLET}"></i>Prêmio emitido '
            f'no mês</span><span><i style="background:{GOLD}"></i>Índice combinado do mês'
            '</span></div>')
    t = d.get("trend_last3")
    if t and t.get("combined_pct") is not None and t.get("prior_combined_pct") is not None:
        body += (f'<p class="note">Últimos três meses: índice combinado de '
                 f'{fmt_pct(t["combined_pct"])}, contra {fmt_pct(t["prior_combined_pct"])} '
                 'no mesmo trimestre do ano anterior.</p>')
    slides.append(("03_tendencia_mensal", _page(kick("tendencia"), "O ritmo <em>mês a mês</em>", body, src, sig)))

    # 04 DRE do mercado: as mesmas linhas, com os mesmos nomes, do Overview e do Summary
    body = ('<p class="lede">DRE somada das seguradoras, do prêmio ganho ao lucro líquido. '
            'Valores em R$ bilhões.</p>'
            f'<div class="chart">{svg_hwaterfall(dre_ladder(k), width, 820)}</div>')
    slides.append(("04_dre_mercado", _page(kick("dre"), "Do prêmio ao <em>lucro</em>", body, src, sig)))

    # 05 Macro-ramos: as mesmas colunas da tabela de macro-ramos do painel (aba LoB Analytics)
    big = sorted(snap.macro_lobs, key=lambda r: -(r.get("issued_premium") or 0))[:8]

    def bi1(v: Any) -> str:
        return fmt_bi(v, 1).lstrip("+") if v is not None else "N/D"

    rows = [[
        _esc(clean_lob_name(r["lob_group_name"])),
        bi1(r.get("issued_premium")),
        fmt_pct(r.get("retention_ratio_pct")),
        fmt_signed_pct(r.get("yoy_growth_pct")),
        fmt_pct(r.get("market_share_pct")),
        bi1(r.get("earned_premium")),
        bi1(r.get("incurred_claims")),
        bi1(r.get("commission_expense")),
        bi1(r.get("underwriting_result")),
        fmt_pct(r.get("loss_ratio_pct")),
        fmt_pct(r.get("expense_ratio_pct")),
        fmt_pct(r.get("combined_ratio_pct")),
        str(r.get("entity_count") or "N/D"),
    ] for r in big]
    # As 13 colunas da tabela de macro-ramos do painel, em dois cards legíveis no celular.
    size_cols, uw_cols = [0, 1, 4, 3, 2, 12], [0, 5, 6, 7, 8, 9, 10, 11]
    body = ('<p class="lede">Os 8 maiores macro-ramos, base bruta. Valores em R$ bilhões.</p>'
            + _table([MACRO_HEADERS[c] for c in size_cols], [[r[c] for c in size_cols] for r in rows],
                     mid=True))
    slides.append(("05_ramos_tamanho", _page(kick("ramos"), "Onde está o <em>prêmio</em>", body, src, sig)))
    body = ('<p class="lede">Do prêmio ganho à margem de contribuição, por macro-ramo. '
            'Valores em R$ bilhões.</p>'
            + _table([MACRO_HEADERS[c] for c in uw_cols], [[r[c] for c in uw_cols] for r in rows],
                     mid=True))
    slides.append(("05b_margem_por_ramo",
                   _page(kick("ramos"), "Quem ganha na <em>subscrição</em>", body, src, sig)))

    # 06 Resseguro: bruto, efeito e retido, com custos de aquisição nas duas bases
    def money(v: Any) -> str:
        return fmt_bi(v, 2).lstrip("+") if v is not None else "N/D"

    def bridge_cell(v: float | None, kind: str, effect: bool) -> str:
        if v is None:
            return "N/D"
        if abs(v) < (0.05 if kind == "pct" else 5e6):
            v = 0.0  # evita "-0,00" por arredondamento
        if kind == "pct":
            return fmt_pp(v) if effect else fmt_pct(v)
        return money(v)

    rows = [[_esc(lbl), bridge_cell(g, kind, False), bridge_cell(e, kind, True), bridge_cell(n, kind, False)]
            for lbl, g, e, n, kind in reins_bridge_rows(bridge)]
    body = (f'<p class="lede">Prêmio cedido de {fmt_brl(k.get("ceded_reinsurance_premium"))} e retenção de '
            f'{fmt_pct(k.get("retention_ratio_pct"))}. Valores em R$ bilhões.</p>'
            + _table(["Linha", "Bruto", "Efeito do resseguro", "Retido"], rows))
    slides.append(("06_resseguro", _page(kick("resseguro"), "A ponte do <em>resseguro</em>", body, src, sig)))

    # 07 Rentabilidade
    tiles = "".join(
        f'<div class="tile"><div class="t">{t}</div><div class="n{c}">{n}</div>'
        f'<div class="d">{dd}</div></div>'
        for t, n, dd, c in [
            ("ROE anualizado", fmt_pct(k.get("roi_annualized_pct")),
             "lucro anualizado sobre PL médio", " gold"),
            ("ROA anualizado", fmt_pct(k.get("roa_annualized_pct")),
             "lucro anualizado sobre ativo total", ""),
            ("Retorno técnico", fmt_pct(k.get("technical_roi_before_tax_pct")),
             "antes de IR, sobre PL médio", ""),
            ("Retorno financeiro", fmt_pct(k.get("financial_roi_before_tax_pct")),
             "antes de IR, sobre PL médio", ""),
            ("Solvência", fmt_pct(k.get("solvency_ratio_pct"), 0),
             "PLA sobre capital mínimo requerido", ""),
            ("Patrimônio líquido", fmt_brl(k.get("total_equity")),
             f"{k.get('cias_count') or 'n/d'} seguradoras", ""),
        ]
    )
    slides.append(("07_rentabilidade", _page(kick("rentabilidade"), "Rentabilidade do <em>capital</em>",
                                             f'<div class="tiles">{tiles}</div>', src, sig)))

    audit = ("competência de fechamento, com demonstrações financeiras publicadas"
             if snap.period.get("is_df_audit_base")
             else "dados mensais enviados à SUSEP, sem auditoria intermediária")
    body = ('<div class="list">'
            f'<p><b>Escopo.</b> {SCOPE_TEXT}. Só entram seguradoras com prêmio no SES. '
            'O prêmio de pessoas inclui vida em capitalização; VGBL, previdência e resseguradores '
            'ficam fora.</p>'
            f'<p><b>Fonte.</b> SUSEP, SES e Quadro 23. Competência {_esc(comp)}, {audit}. '
            'Valores acumulados no ano, comparados ao mesmo período do ano anterior.</p>'
            '<p><b>Bruto e retido.</b> Retido = depois do resseguro. A comissão de resseguro '
            'reduz o custo de aquisição retido e entra na cessão.</p>'
            '<p><b>Companhias.</b> DRE individual somada. ROE = lucro anualizado sobre o PL médio.</p>'
            f'<p><b>Painel interativo.</b> {_esc(PUBLIC_PANEL_URL.replace("https://", ""))}</p>'
            '</div>')
    slides.append(("99_metodologia", _page(f"Insurance Analytics - Brasil &middot; {_esc(comp)}",
                                           "Como ler <em>estes números</em>", body, src, sig)))

    total = len(slides)
    numbered = []
    for i, (stem, sec) in enumerate(slides, start=1):
        numbered.append((stem, sec.replace(f"<span>{sig}</span></div></section>",
                                           f"<span>{sig} &middot; {i}/{total}</span></div>"
                                           "</section>")))
    return numbered


def _doc(sections: list[str], extra_css: str = "") -> str:
    return ('<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
            f"<style>{SLIDE_CSS}{extra_css}</style></head><body>{''.join(sections)}</body></html>")


# ---------------------------------------------------------------------------
# Rendering with a local Chromium browser
# ---------------------------------------------------------------------------


def find_browser() -> str | None:
    env = os.environ.get("IA_BROWSER")
    if env and Path(env).exists():
        return env
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _wait_for_file(path: Path, timeout_s: float = 60.0) -> bool:
    """Edge on Windows may hand the job to a background process and return early."""
    deadline = time.monotonic() + timeout_s
    last_size = -1
    while time.monotonic() < deadline:
        if path.exists():
            size = path.stat().st_size
            if size > 0 and size == last_size:
                return True
            last_size = size
        time.sleep(0.5)
    return path.exists() and path.stat().st_size > 0


def _run_browser(browser: str, args: list[str], expect: Path) -> bool:
    if expect.exists():
        expect.unlink()
    with tempfile.TemporaryDirectory(prefix="ia_browser_", ignore_cleanup_errors=True) as profile:
        cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
               "--no-first-run", "--no-default-browser-check",
               f"--user-data-dir={profile}", "--force-device-scale-factor=1", *args]
        try:
            subprocess.run(cmd, check=False, timeout=120, capture_output=True)
        except (subprocess.SubprocessError, OSError):
            return False
        return _wait_for_file(expect)


def render_images(browser: str, html_files: list[Path], pdf_source: Path, pdf_out: Path) -> dict:
    ok_png = 0
    for f in html_files:
        png = f.with_suffix(".png")
        if _run_browser(browser, [f"--window-size={SLIDE_W},{SLIDE_H}",
                                  f"--screenshot={png}", f.resolve().as_uri()], png):
            ok_png += 1
    ok_pdf = _run_browser(browser, ["--no-pdf-header-footer", "--print-to-pdf-no-header",
                                    f"--print-to-pdf={pdf_out}", pdf_source.resolve().as_uri()],
                          pdf_out)
    return {"png": ok_png, "pdf": ok_pdf}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_linkedin_kit(
    period: str | None = None,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    db_path: Path = DUCKDB_PATH,
    template_path: Path = TEMPLATE_PATH,
    signature: str = "Insurance Analytics - Brasil · Gabriel Cardoso Saviolli",
    include_ranking: bool = True,
    render: bool = True,
    site_dir: Path | None = None,
    compact: bool = True,
) -> dict[str, Any]:
    """`compact=True` (padrão desde 10/12/2026): 5 cards (overview geral e 4 rankings), lidos do
    site público. `compact=False`: carrossel completo na ordem do Summary."""
    if compact and site_dir is None:
        from etl.static_site import default_site_dir

        site_dir = default_site_dir()
    if site_dir is not None:
        period_id = period or latest_site_period(site_dir)
        snap = collect_snapshot_from_site(period_id, site_dir)
    else:
        period_id = period or latest_period_id(db_path)
        snap = collect_snapshot(period_id, db_path)

    out = Path(output_dir) / period_id
    slides_dir = out / "slides"
    slides_dir.mkdir(parents=True, exist_ok=True)

    if compact:
        from etl.social_compact import build_compact_placeholders, collect_compact

        compact_data = collect_compact(Path(site_dir), period_id)
        values = build_compact_placeholders(compact_data)
    else:
        values = build_placeholders(snap)
        if Path(template_path) == TEMPLATE_PATH:
            template_path = TEMPLATE_FULL_PATH
    text, unknown = render_post(Path(template_path).read_text(encoding="utf-8"), values)
    (out / "post.md").write_text(text, encoding="utf-8")

    conferencia: dict[str, Any] | None = None
    if compact:
        from etl.carousel_check import write_conferencia

        conferencia = write_conferencia(compact_data, period_id,
                                        _period_words(snap)["competencia"], out)

    extra_css = ""
    if compact:
        from etl.social_compact import COMPACT_CSS, build_compact_slides, collect_compact

        slides = build_compact_slides(compact_data, signature)
        extra_css = COMPACT_CSS
    else:
        slides = build_slides(snap, signature, include_ranking)
    for old in slides_dir.glob("*"):
        if old.suffix in (".html", ".png"):
            old.unlink()
    html_files = []
    for stem, section in slides:
        f = slides_dir / f"{stem}.html"
        f.write_text(_doc([section], extra_css), encoding="utf-8")
        html_files.append(f)
    pdf_source = out / "carrossel.html"
    pdf_source.write_text(_doc([s for _, s in slides], extra_css), encoding="utf-8")

    rendered: dict[str, Any] = {"png": 0, "pdf": False, "browser": None}
    if render:
        browser = find_browser()
        rendered["browser"] = Path(browser).name if browser else None
        if browser:
            rendered.update(render_images(browser, html_files, pdf_source,
                                          out / "carrossel.pdf"))

    audit = {
        "period": snap.period,
        "placeholders": values,
        "kpis": snap.kpis,
        "prior_kpis_available": snap.prior_kpis is not None,
        "derived": snap.derived,
        "macro_lobs": [
            {key: r.get(key) for key in ("lob_group_name", "issued_premium", "market_share_pct",
                                         "yoy_growth_pct", "contribution_margin_pct",
                                         "combined_ratio_pct")}
            for r in snap.macro_lobs
        ],
    }
    (out / "dados.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2, default=str),
                                    encoding="utf-8")

    return {
        "period": period_id,
        "output_dir": str(out),
        "post": str(out / "post.md"),
        "conferencia": conferencia,
        "slides": len(slides),
        "rendered": rendered,
        "unknown_placeholders": unknown,
        "author_slot_present": AUTHOR_SLOT in text,
    }
