"""Nomes de companhias e grupos para exibição.

O cadastro da SUSEP traz notas históricas dentro do nome, por exemplo
"(dados a partir de Junho/2002)", "(ANTIGA ...)" ou "(CANCELADA)", e escreve
o sufixo societário de várias formas (S.A, S/A, S. A.). Aqui o nome continua
completo (nunca abreviado); só saem as notas e o sufixo fica padronizado.
"""

from __future__ import annotations

import re

# Chaves do JSON que carregam nomes de companhia ou de grupo.
NAME_KEYS = frozenset({"entity_name", "group_name", "resolved_group_name", "official_nogrupo"})

# Grupos cujo nome no cadastro da SUSEP é curto demais para o leitor reconhecer.
GROUP_DISPLAY = {
    "BRASIL": "BANCO DO BRASIL",
    "BANCO PACTUAL": "BTG PACTUAL",
}

_NOTE = re.compile(
    r"\s*\((?:ANTIGA|ANTIGO|ATUAL DENOMINA|NOVA DENOMINA|EX-|CANCELAD|DADOS A PARTIR)[^()]*(?:\([^()]*\)[^()]*)*\)\s*\.?",
    re.IGNORECASE,
)
_SUFFIX = re.compile(r"\bS\s*[./]\s*A\b\.?", re.IGNORECASE)


def clean_display_name(name: str) -> str:
    if not name:
        return name
    out = _NOTE.sub(" ", name)
    out = _SUFFIX.sub("S.A.", out)
    out = re.sub(r"\s{2,}", " ", out).strip().rstrip(",")
    out = GROUP_DISPLAY.get(out, out)
    return out or name
