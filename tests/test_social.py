"""Tests for the monthly LinkedIn kit helpers (no warehouse needed)."""

from etl.social import (
    AUTHOR_SLOT,
    TEMPLATE_FULL_PATH,
    TEMPLATE_PATH,
    clean_lob_name,
    fmt_bi,
    fmt_brl,
    fmt_pct,
    fmt_pp,
    fmt_signed_pct,
    render_post,
    svg_waterfall,
)


def test_brazilian_formatting() -> None:
    assert fmt_brl(159_340_263_716.8) == "R$ 159,3 bi"
    assert fmt_brl(-8_700_806_644.38) == "-R$ 8,70 bi"
    assert fmt_brl(28_194_557.84) == "R$ 28,2 mi"
    assert fmt_pct(70.43) == "70,4%"
    assert fmt_signed_pct(5.33) == "+5,3%"
    assert fmt_signed_pct(-8.9) == "-8,9%"
    assert fmt_pp(0.8) == "+0,8 p.p."
    assert fmt_bi(-20_806_212_031.91) == "-20,8"
    assert fmt_pct(None) == "n/d"


def test_clean_lob_name() -> None:
    assert clean_lob_name("05 - Automóvel") == "Automóvel"
    assert clean_lob_name("13- Pessoas Individual") == "Pessoas Individual"
    assert clean_lob_name("11 - RURAL") == "Rural"


def test_template_placeholders_are_all_known() -> None:
    template = TEMPLATE_FULL_PATH.read_text(encoding="utf-8")
    names = {
        "periodo_extenso", "periodo_curto", "competencia", "ano", "ano_anterior",
        "premio_emitido", "variacao_premio", "variacao_premio_frase", "ic_bruto",
        "ic_bruto_delta", "ic_retido", "margem_bruta", "margem_bruta_pct", "premio_cedido",
        "retencao", "impacto_resseguro", "lucro_liquido", "variacao_lucro", "roi",
        "resultado_financeiro", "destaque_crescimento", "destaque_margem",
        "destaque_tendencia", "leitura_do_autor", "nota_auditoria", "link_painel",
    }
    text, unknown = render_post(template, {n: "X" for n in names})
    assert unknown == []
    assert "{{" not in text


def test_template_follows_writing_rules() -> None:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    for forbidden in ("—", "–", ";"):
        assert forbidden not in template
    assert ";" not in AUTHOR_SLOT


def test_unknown_placeholder_is_reported() -> None:
    text, unknown = render_post("A {{nao_existe}} B", {})
    assert unknown == ["nao_existe"]
    assert "{{nao_existe}}" in text


def test_waterfall_svg_is_well_formed() -> None:
    svg = svg_waterfall(
        [
            {"label": "A", "value": 10, "kind": "start", "text": "10"},
            {"label": "B", "value": -4, "kind": "delta", "text": "-4"},
            {"label": "C", "value": 6, "kind": "total", "text": "6"},
        ],
        600,
        400,
    )
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert svg.count("<rect") == 3
