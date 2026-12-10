from etl.carousel_check import DIVERGE, OK, SEM_REF, build_rows, render_markdown


def _data(total=100e9):
    return {
        "market": {"kpis": {"total": {"ytd": total}, "danos": {"ytd": 60e9}, "pessoas": {"ytd": 40e9}}},
        "pension": {"kpis": {"contributions": 10e9}, "by_product": []},
        "reinsurance": {"kpis": {"ceded": 5e9}},
        "regions": {"ufs": [{"value": total}]},
        "overview": {"kpis": {}},
    }


def _rows(data, syn):
    return {r["item"]: r for r in build_rows(data, "2026-09", sintese=syn, panel={})}


def test_bate_e_diverge():
    syn = {"competencias": {"2026-09": {"ytd": {"total": 100e9, "danos": 60e9, "pessoas": 41e9}}}}
    rows = _rows(_data(), syn)
    assert rows["Mercado Geral, total"]["situacao"] == OK
    assert rows["Mercado Geral, Pessoas"]["situacao"] == DIVERGE
    assert rows["Previdência, contribuições"]["situacao"] == SEM_REF


def test_markdown_avisa_divergencia():
    syn = {"competencias": {"2026-09": {"ytd": {"total": 90e9}}}}
    md = render_markdown(build_rows(_data(), "2026-09", sintese=syn, panel={}), "set/2026")
    assert "ATENÇÃO" in md and "| Mercado Geral, total |" in md
