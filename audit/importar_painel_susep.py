"""Grava nos arquivos de referência os números lidos na página Síntese do Painel de Inteligência.

Entrada: um JSON {"AAAAMM": [mes(6), acumulado(6), contrib_prev(3), resgates_prev(3), resgates_vgbl(1)]},
na ordem em que a página Síntese mostra as tabelas:
    mes / acumulado: Danos, Pessoas, VGBL, Previdência, Capitalização, Total
    contrib_prev / resgates_prev (acumulado no ano): PGBL, Prev. Tradicional, Total
    resgates_vgbl: acumulado no ano

Atualiza (sem apagar o que já existe):
    config/susep_sintese.json                 -> competencias[AAAA-MM].ytd e .month
    config/susep_painel_inteligencia.json     -> competencias[AAAA-MM].premio_total/premio_danos
                                                 previdencia.competencias[AAAA-MM] (contribuições e resgates)

Uso: uv run python audit/importar_painel_susep.py captura.json --consultado-em 2026-12-06
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SINTESE = ROOT / "config" / "susep_sintese.json"
PAINEL = ROOT / "config" / "susep_painel_inteligencia.json"
SEGS = ("danos", "pessoas", "vgbl", "previdencia", "capitalizacao", "total")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("captura")
    ap.add_argument("--consultado-em", required=True)
    args = ap.parse_args()
    cap = json.loads(Path(args.captura).read_text(encoding="utf-8"))
    sint = json.loads(SINTESE.read_text(encoding="utf-8"))
    pain = json.loads(PAINEL.read_text(encoding="utf-8"))
    prev = pain.setdefault("previdencia", {}).setdefault("competencias", {})
    for raw, (mes, ytd, contrib, resg, vgbl_resg) in sorted(cap.items()):
        pid = f"{raw[:4]}-{raw[4:]}"
        s = sint.setdefault("competencias", {}).setdefault(pid, {})
        s["ytd"] = dict(zip(SEGS, (float(v) for v in ytd)))
        s["month"] = dict(zip(SEGS, (float(v) for v in mes)))
        c = pain.setdefault("competencias", {}).setdefault(pid, {})
        c["premio_danos"] = float(ytd[0])
        c["premio_total"] = float(ytd[0] + ytd[1])
        p = prev.setdefault(pid, {})
        p.setdefault("VGBL", {}).update({"contribuicoes": float(ytd[2]), "resgates": float(vgbl_resg[0])})
        p.setdefault("PGBL", {}).update({"contribuicoes": float(contrib[0]), "resgates": float(resg[0])})
        p.setdefault("TRAD", {}).update({"contribuicoes": float(contrib[1]), "resgates": float(resg[1])})
    sint["consultado_em"] = args.consultado_em
    pain["previdencia"]["consultado_em"] = args.consultado_em
    sint["competencias"] = dict(sorted(sint["competencias"].items(), reverse=True))
    pain["competencias"] = dict(sorted(pain["competencias"].items(), reverse=True))
    pain["previdencia"]["competencias"] = dict(sorted(prev.items(), reverse=True))
    SINTESE.write_text(json.dumps(sint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    PAINEL.write_text(json.dumps(pain, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(cap)} competências gravadas.")


if __name__ == "__main__":
    main()
