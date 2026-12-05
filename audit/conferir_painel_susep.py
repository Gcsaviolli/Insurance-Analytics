"""Confere prêmio emitido e sinistros ocorridos contra o Painel de Inteligência da SUSEP.

Hipótese testada: o prêmio que falta em pessoas está na coluna `premio_emitido_cap`
da própria Ses_seguros (prêmio emitido em regime de capitalização). O painel usa só
`premio_emitido2`, então vida individual vendida em capitalização (Prudential, MetLife,
Mongeral, Bradesco Vida) fica de fora. A SUSEP exclui só o VGBL.

Uso (lê o DuckDB do projeto, sem alterar nada):
    .venv\\Scripts\\python.exe audit\\conferir_painel_susep.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from etl.config import DUCKDB_PATH

# Valores do Painel Susep (aba "Danos e Pessoas"). A mesma referência alimenta a aba Validations.
# Para uma competência nova, acrescente os totais em config/susep_painel_inteligencia.json.
_REF = json.loads((ROOT / "config" / "susep_painel_inteligencia.json").read_text(encoding="utf-8"))
PAINEL: dict[tuple[str, str, str], float] = {}
for _p, _c in _REF["competencias"].items():
    PAINEL[(_p, "danos", "premio")] = _c["premio_danos"]
    PAINEL[(_p, "pessoas", "premio")] = _c["premio_total"] - _c["premio_danos"]
    PAINEL[(_p, "danos", "sinistro")] = _c["sinistro_danos"]
    PAINEL[(_p, "pessoas", "sinistro")] = _c["sinistro_total"] - _c["sinistro_danos"]
PESSOAS = ("09", "13", "22")
# VGBL e afins: fora do painel de seguros da SUSEP
VGBL = ("0992", "0994", "1392")


def bi(v: float | None) -> str:
    return "-" if v is None else f"{v / 1e9:,.3f}"


def diff(a: float | None, b: float | None) -> str:
    if a is None or not b:
        return "-"
    return f"{(a / b - 1) * 100:+.2f}%"


def main() -> None:
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    vgbl = ", ".join(f"'{c}'" for c in VGBL)
    pessoas = ", ".join(f"'{c}'" for c in PESSOAS)
    for period in sorted(_REF["competencias"]):
        y, m = period.split("-")
        rows = con.execute(
            f"""
            SELECT
                CASE WHEN lob.lob_group_code IN ({pessoas}) THEN 'pessoas' ELSE 'danos' END AS seg,
                TRIM(s.coramo) AS coramo,
                SUM(COALESCE(s.premio_emitido2, 0)) AS premio,
                SUM(COALESCE(s.premio_emitido_cap, 0)) AS premio_cap,
                SUM(COALESCE(s.sinistro_ocorrido, 0)) AS sinistro,
                SUM(COALESCE(s.sinistros_ocorridos_cap, 0)) AS sinistro_cap
            FROM bronze.ses_seguros s
            LEFT JOIN gold.dim_lines_of_business lob ON TRIM(s.coramo) = lob.coramo
            WHERE s.damesano BETWEEN '{y}01' AND '{y}{m}'
            GROUP BY 1, 2
            """
        ).fetchall()

        print(f"\n=== {period} (acumulado no ano, R$ bi) ===")
        print(f"{'segmento':9} {'medida':34} {'painel':>10} {'calculado':>10} {'dif.':>8}")
        for seg in ("danos", "pessoas"):
            r = [x for x in rows if x[0] == seg]
            sem_vgbl = [x for x in r if x[1] not in VGBL]
            premio = sum(x[2] for x in r)
            premio_cap = sum(x[3] for x in sem_vgbl)
            sinistro = sum(x[4] for x in r)
            sinistro_cap = sum(x[5] for x in sem_vgbl)
            p_ref = PAINEL[(period, seg, "premio")]
            s_ref = PAINEL[(period, seg, "sinistro")]
            print(f"{seg:9} {'premio_emitido2 (painel atual)':34} {bi(p_ref):>10} {bi(premio):>10} {diff(premio, p_ref):>8}")
            print(f"{'':9} {'+ premio_emitido_cap sem VGBL':34} {bi(p_ref):>10} {bi(premio + premio_cap):>10} {diff(premio + premio_cap, p_ref):>8}")
            print(f"{'':9} {'sinistro_ocorrido':34} {bi(s_ref):>10} {bi(sinistro):>10} {diff(sinistro, s_ref):>8}")
            print(f"{'':9} {'+ sinistros_ocorridos_cap sem VGBL':34} {bi(s_ref):>10} {bi(sinistro + sinistro_cap):>10} {diff(sinistro + sinistro_cap, s_ref):>8}")

        print("\nRamos de pessoas com prêmio em capitalização (R$ bi):")
        cap = sorted((x for x in rows if x[0] == "pessoas" and abs(x[3]) > 1e6), key=lambda x: -x[3])
        for x in cap:
            flag = " (VGBL, fora)" if x[1] in VGBL else ""
            print(f"  {x[1]}  premio_cap {bi(x[3]):>9}  sinistro_cap {bi(x[5]):>9}{flag}")

        top = con.execute(
            f"""
            SELECT LPAD(s.coenti, 5, '0'), MAX(c.noenti), SUM(COALESCE(s.premio_emitido_cap, 0))
            FROM bronze.ses_seguros s
            LEFT JOIN bronze.ses_cias c ON LPAD(c.coenti, 5, '0') = LPAD(s.coenti, 5, '0')
            WHERE s.damesano BETWEEN '{y}01' AND '{y}{m}' AND TRIM(s.coramo) NOT IN ({vgbl})
            GROUP BY 1 ORDER BY 3 DESC LIMIT 10
            """
        ).fetchall()
        print("\nCompanhias com mais prêmio em capitalização fora do VGBL (R$ bi):")
        for co, nm, v in top:
            print(f"  {co}  {(nm or '').strip()[:45]:45} {bi(v):>9}")


def previdencia() -> None:
    """Contribuições, resgates e provisões por produto contra as páginas VGBL e Previdência do Painel."""
    from dashboard.reconciliation import pension_reconciliation

    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    for period in sorted((_REF.get("previdencia") or {}).get("competencias") or {}):
        rec = pension_reconciliation(con, period)
        print()
        print(f"=== Previdência {period} (R$ bi) ===")
        print(f"{'grupo':38} {'item':34} {'SUSEP':>12} {'nosso':>12} {'dif.':>9}  situação")
        for r in rec["rows"]:
            dif = "-" if r["diff_pct"] is None else f"{r['diff_pct']:+.4f}%"
            print(f"{r['group'][:38]:38} {r['item'][:34]:34} {bi(r['susep']):>12} {bi(r['ours']):>12} {dif:>9}  {r['status']}")
        print(f"conferidos: {rec['checked']}, dentro da tolerância: {rec['ok']}")


if __name__ == "__main__":
    main()
    previdencia()
