from dashboard.names import clean_display_name
from dashboard.server import sanitize_for_json


def test_cleans_registry_notes_and_suffix():
    assert clean_display_name("BRASILPREV SEGUROS E PREVIDÊNCIA S/A(dados a partir de Junho/2002)") == "BRASILPREV SEGUROS E PREVIDÊNCIA S.A."
    assert clean_display_name("AWP P&C S.A.(ANTIGA AGA INTERNATIONAL S.A).") == "AWP P&C S.A."
    assert clean_display_name("XL RE LATIN AMERICA LTD. (CANCELADA)") == "XL RE LATIN AMERICA LTD."
    assert clean_display_name("ARUANA SEGURADORA S. A.") == "ARUANA SEGURADORA S.A."
    # Parênteses que fazem parte do nome ficam
    assert clean_display_name("VALIDUS REINSURANCE (SWITZERLAND), LTD.") == "VALIDUS REINSURANCE (SWITZERLAND), LTD."


def test_group_display_names_and_sanitize_hook():
    out = sanitize_for_json({"group_name": "BRASIL", "rows": [{"entity_name": "ESSOR SEGUROS S.A", "label": "S/A"}]})
    assert out["group_name"] == "BANCO DO BRASIL"
    assert out["rows"][0]["entity_name"] == "ESSOR SEGUROS S.A."
    assert out["rows"][0]["label"] == "S/A"  # outras chaves não mudam
