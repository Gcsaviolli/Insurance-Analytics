"""Carrossel enxuto (5 cards) montado a partir de um site público mínimo."""

import gzip
import json
from pathlib import Path

from etl.social import TEMPLATE_PATH, render_post
from etl.social_compact import build_compact_placeholders, build_compact_slides, collect_compact


def _w(base: Path, rel: str, data: dict) -> None:
    f = base / "data" / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(f, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)


def _group(name: str, prem: float, ni: float, share: float) -> dict:
    return {"group_name": name, "issued_premium": prem, "net_income": ni, "market_share_pct": share,
            "yoy_growth_pct": 5.0, "combined_ratio_pct": 80.0, "roi_annualized_pct": 20.0,
            "dre_net_income_yoy_pct": 3.0}


def test_compact_carousel_has_overview_and_four_rankings(tmp_path: Path) -> None:
    groups = [_group("GRUPO SEGURADOR NUMERO UM COMPLETO", 10e9, 1e9, 50.0),
              _group("OUTROS GRUPOS", 9e9, 5e9, 40.0),
              _group("GRUPO PEQUENO", 1e8, 9e9, 0.1)]
    _w(tmp_path, "overview/basis-gross__group_mode-curated__period-2026-09.json.gz", {
        "filters": {"period": "2026-09", "year": 2026},
        "kpis": {"gross_issued_premium": 20e9, "yoy_growth_pct": 5.0, "dre_net_income": 2e9},
        "segment_subtotals": {"danos": {"issued_premium": 12e9}, "pessoas": {"issued_premium": 8e9}},
        "ranking_groups": groups,
    })
    _w(tmp_path, "pension/group_mode-curated__period-2026-09.json.gz", {
        "kpis": {"contributions": 5e9}, "by_product": [],
        "ranking_groups": [{"group_name": "PREVIDENCIA A", "contributions": 5e9}]})
    _w(tmp_path, "reinsurance/group_mode-curated__period-2026-09.json.gz", {
        "kpis": {"ceded": 3e9, "local": {}},
        "ranking_groups": [{"group_name": "RESSEGURADOR A", "ceded": 3e9, "is_local": True}]})

    slides = build_compact_slides(collect_compact(tmp_path, "2026-09"), "assinatura")
    stems = [s for s, _ in slides]
    assert stems == ["01_overview", "03_ranking_emissao", "04_ranking_resultado",
                     "05_ranking_previdencia", "06_ranking_resseguro"]
    html = dict(slides)
    assert "Insurance Analytics" in html["01_overview"]
    assert "GRUPO SEGURADOR NUMERO UM COMPLETO" in html["03_ranking_emissao"]  # nome inteiro
    assert "OUTROS GRUPOS" not in html["03_ranking_emissao"]
    assert "GRUPO PEQUENO" not in html["04_ranking_resultado"]  # abaixo de 0,5% do prêmio
    assert "5/5" in html["06_ranking_resseguro"]

    text, unknown = render_post(TEMPLATE_PATH.read_text(encoding="utf-8"),
                                build_compact_placeholders(collect_compact(tmp_path, "2026-09")))
    assert unknown == []
    assert text.startswith("Insurance Analytics - Brasil | Janeiro a Setembro de 2026")


def test_modelo_post_mantem_notas_de_rodape():
    from etl.social import TEMPLATE_PATH

    texto = TEMPLATE_PATH.read_text(encoding="utf-8")
    assert "*A visualização da plataforma em dispositivos móveis" in texto
    assert "**Todo o projeto, premissas e validações realizadas estão disponíveis no meu GitHub: {{url_github}}" in texto
    assert texto.startswith("Insurance Analytics - Brasil | {{periodo_titulo}}\nCompartilho com a rede minha plataforma interativa")
    assert texto.index("**Todo o projeto") < texto.index("Fontes: SUSEP")
    assert "ROE" not in texto
