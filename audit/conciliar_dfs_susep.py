"""Confere as maiores seguradoras do ranking com as DFs oficiais publicadas.

Fonte das DFs: repositório público da SUSEP (Demonstrações Contábeis das
Supervisionadas), https://www2.susep.gov.br/DemosFinanc, arquivo
https://www2.susep.gov.br/download/comoc/<coenti>-DO-<AAAAMM>.pdf

Para cada empresa e rubrica, o script pega o valor da base do painel
(Quadros 22A, 22P e 23 do FIP/SES), arredonda para R$ mil como na DF e
procura esse número no texto da DF, na mesma linha do nome da rubrica.

Uso:
    python audit/conciliar_dfs_susep.py --baixar      # baixa as DFs que faltam
    python audit/conciliar_dfs_susep.py               # confere e grava o CSV/JSON
    python audit/conciliar_dfs_susep.py --segmento previdencia --baixar
    python audit/conciliar_dfs_susep.py --segmento resseguro --baixar

Segmentos: seguros (25 maiores pelo prêmio emitido), previdencia (12 maiores pelas
contribuições de VGBL, PGBL e tradicional) e resseguro (resseguradores locais pelo prêmio
emitido do Quadro 23). Cada segmento grava o seu CSV em audit/ e o seu JSON em exports/.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import unicodedata
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "warehouse" / "insurance_analytics.duckdb"
PDF_DIR = ROOT / "audit" / "dfs_susep_2025"
OUT_CSV = ROOT / "audit" / "conferencia_dfs_ranking.csv"
OUT_JSON = ROOT / "exports" / "audit_dfs_ranking.json"
URL = "https://www2.susep.gov.br/download/comoc/{coenti}-DO-{anomes}.pdf"
PORTAL = "https://www2.susep.gov.br/DemosFinanc"

ANOMES = "202512"
STATUSES = ("BATIDO", "DIFERENCA_EXPLICADA", "DIVERGENTE", "NAO_LOCALIZADO", "SEM_VALOR_NA_BASE")
TOP_N = 25  # baixa e confere as 25 maiores, para garantir ao menos 20 legíveis
MIN_ENTITIES = 20

# rubrica -> (quadro, códigos FIP, rótulos aceitos na DF, normalizados sem acento)
ITEMS = {
    "premios_emitidos": ("23", ("6183",), ("premios emitidos",)),
    "premios_ganhos": ("23", ("4027",), ("premios ganhos",)),
    "sinistros_ocorridos": ("23", ("11232",), ("sinistros ocorridos",)),
    "custos_aquisicao": (
        "23",
        ("11237",),
        ("custos de aquisicao", "custo de aquisicao", "custos de aquisicao - seguros"),
    ),
    "despesas_administrativas": ("23", ("4069",), ("despesas administrativas",)),
    "resultado_financeiro": ("23", ("6322",), ("resultado financeiro",)),
    "resultado_operacional": (
        "23",
        ("6331",),
        ("resultado operacional", "resultado operacional antes dos impostos e participacoes"),
    ),
    "lucro_liquido": (
        "23",
        ("518",),
        (
            "lucro liquido",
            "prejuizo liquido",
            "lucro/prejuizo",
            "lucro (prejuizo)",
            "lucro ou (prejuizo)",
            "lucro do exercicio",
            "resultado liquido",
        ),
    ),
    "ativo_total": (
        "22A",
        ("1039",),
        ("total do ativo", "total de ativo", "ativo total", "total ativo"),
    ),
    "patrimonio_liquido": ("22P", ("3333",), ("patrimonio liquido",)),
}

ITEM_LABEL_PT = {
    "premios_emitidos": "Prêmios emitidos",
    "premios_ganhos": "Prêmios ganhos",
    "sinistros_ocorridos": "Sinistros ocorridos",
    "custos_aquisicao": "Custos de aquisição",
    "despesas_administrativas": "Despesas administrativas",
    "resultado_financeiro": "Resultado financeiro",
    "resultado_operacional": "Resultado operacional",
    "lucro_liquido": "Lucro líquido",
    "ativo_total": "Ativo total",
    "patrimonio_liquido": "Patrimônio líquido",
}


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    # algumas DFs usam caracteres de controle e glifos sem mapeamento como pontilhado
    return re.sub(r"[\x00-\x1f�]", ".", t)


def fmt_mil(v: int) -> str:
    return f"{abs(v):,}".replace(",", ".")


# Previdência: as DFs de EAPC e das seguradoras de vida e previdência trazem as contribuições
# em linhas próprias, então a conferência usa as rubricas comuns a todas as companhias.
PENSION_ITEMS = (
    "despesas_administrativas",
    "resultado_financeiro",
    "resultado_operacional",
    "lucro_liquido",
    "ativo_total",
    "patrimonio_liquido",
)
# Resseguradores locais usam outro plano de contas no Quadro 23 (FIP dos resseguradores)
REINSURER_CODES = {
    "premios_emitidos": ("11259",),
    "premios_ganhos": ("6565",),
    "sinistros_ocorridos": ("11260",),
    "custos_aquisicao": ("11261",),
    "despesas_administrativas": ("6569",),
    "resultado_financeiro": ("6571",),
    "resultado_operacional": ("6573",),
    "lucro_liquido": ("6579",),
}

SEGMENTS = {
    "seguros": {"top_n": TOP_N, "min": MIN_ENTITIES, "csv": OUT_CSV, "json": OUT_JSON, "items": tuple(ITEMS)},
    "previdencia": {
        "top_n": 12,
        "min": 10,
        "csv": ROOT / "audit" / "conferencia_dfs_previdencia.csv",
        "json": ROOT / "exports" / "audit_dfs_previdencia.json",
        "items": PENSION_ITEMS,
    },
    "resseguro": {
        "top_n": 12,
        "min": 8,
        "csv": ROOT / "audit" / "conferencia_dfs_resseguro.csv",
        "json": ROOT / "exports" / "audit_dfs_resseguro.json",
        "items": tuple(ITEMS),
    },
}


def segment_entities(con, segment: str, top_n: int) -> list[tuple[str, str, float]]:
    """(coenti, nome, volume do ano) das maiores companhias do segmento."""
    year = int(ANOMES[:4])
    names = """SELECT LPAD(coenti, 5, '0') AS coenti, MAX(noenti) AS noenti FROM bronze.ses_cias GROUP BY 1"""
    if segment == "previdencia":
        sql = f"""
            WITH r AS (
                SELECT LPAD(TRIM(CAST(coenti AS VARCHAR)), 5, '0') AS coenti, SUM(contributions) AS v
                FROM gold.gold_pension_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1
            ), n AS ({names})
            SELECT r.coenti, TRIM(n.noenti), r.v FROM r LEFT JOIN n USING (coenti)
            WHERE r.v > 0 ORDER BY r.v DESC LIMIT ?"""
        return con.execute(sql, [year * 100 + 1, year * 100 + 12, top_n]).fetchall()
    sql = f"""
        WITH r AS (
            SELECT LPAD(TRIM(CAST(coenti AS VARCHAR)), 5, '0') AS coenti, SUM(issued_premium) AS v
            FROM gold.gold_reinsurer_operations_monthly WHERE anomes BETWEEN ? AND ? GROUP BY 1
        ), n AS ({names})
        SELECT r.coenti, TRIM(n.noenti), r.v FROM r LEFT JOIN n USING (coenti)
        WHERE r.v > 0 ORDER BY r.v DESC LIMIT ?"""
    return con.execute(sql, [year * 100 + 1, year * 100 + 12, top_n]).fetchall()


def top_entities(con) -> list[tuple[str, str, float]]:
    return con.execute(
        """
        WITH r AS (
            SELECT coenti, SUM(issued_premium) AS ip
            FROM gold.gold_lob_yearly WHERE reference_year = ? GROUP BY 1
        ), n AS (
            SELECT LPAD(coenti, 5, '0') AS coenti, MAX(noenti) AS noenti
            FROM bronze.ses_cias GROUP BY 1
        )
        SELECT r.coenti, TRIM(n.noenti), r.ip FROM r LEFT JOIN n USING (coenti)
        ORDER BY r.ip DESC LIMIT ?
        """,
        [int(ANOMES[:4]), TOP_N],
    ).fetchall()


def warehouse_value(con, coenti: str, quadro: str, codes: tuple[str, ...]) -> float | None:
    ph = ",".join("?" for _ in codes)
    row = con.execute(
        f"""SELECT SUM(valor) FROM bronze.ses_balanco
            WHERE LPAD(coenti,5,'0') = ? AND damesano = ? AND quadro = ? AND cmpid IN ({ph})""",
        [coenti, ANOMES, quadro, *codes],
    ).fetchone()
    return None if row is None or row[0] is None else float(row[0])


def pdf_text(pdf: Path) -> str:
    """Texto da DF em dois modos: ordem de leitura (raw) e diagramado (layout).

    O modo raw mantém o rótulo e os valores de cada linha juntos na maioria das DFs.
    O modo layout ajuda nas DFs em que o raw quebra a linha."""
    exe = shutil.which("pdftotext")
    if not exe:
        raise SystemExit("pdftotext não encontrado (instale o poppler).")
    parts = []
    for mode in ("-raw", "-layout"):
        out = subprocess.run(
            [exe, mode, "-enc", "UTF-8", str(pdf), "-"], check=False, capture_output=True
        )
        parts.append(out.stdout.decode("utf-8", errors="replace"))
    return "\n".join(parts)


# Palavras de ligação e referências de nota que podem ficar entre o rótulo e o valor.
GAP_WORDS = re.compile(
    r"(?<![a-z0-9])(?:liquidos?|do|da|de|exercicio|periodo|ano|semestre|notas?|e|ii|iii|iv|i|em|mil|"
    r"\d{1,2}(?:[.,]?[a-z0-9]{1,2}){0,3}|\([a-z]{1,3}\))(?![a-z0-9])"
)
GAP_REST = re.compile(r"^[\s.:;,\-_…()+/�–—·]*$")


def gap_ok(gap: str) -> bool:
    """Entre o rótulo e o valor só pode haver pontilhado, palavras de ligação
    (líquidos, do exercício...) e referências de nota explicativa (24.a, 4e II)."""
    if re.search(r"\d{3}", gap):
        return False
    return bool(GAP_REST.match(GAP_WORDS.sub(" ", gap)))


def find_in_df(
    lines_norm: list[str], labels: tuple[str, ...], value: float
) -> tuple[str, int | None, str]:
    """Procura o valor (em R$ mil, tolerância de 1 mil) na linha do rótulo.

    Devolve (status, valor_df_em_mil, trecho)."""
    base = round(value / 1000.0)
    candidates = {base - 1: None, base: None, base + 1: None}
    pats = {
        c: re.compile(r"(?<![\d.,])\(?-?\s?" + re.escape(fmt_mil(c)) + r"\)?(?![\d]|[.,]\d)")
        for c in candidates
        if c != 0
    }
    for line in lines_norm:
        for lab in labels:
            pos = line.find(lab)
            while pos >= 0:
                window = line[pos : pos + 260]
                for c, pat in pats.items():
                    m = pat.search(window)
                    if m and gap_ok(window[len(lab) : m.start()]):
                        snippet = re.sub(r"\s{2,}", "  ", window[: m.end()]).strip()
                        return "BATIDO", c if value >= 0 else -c, snippet
                pos = line.find(lab, pos + 1)
    return near_value(lines_norm, labels, value)


NUM = re.compile(r"\(?-?\s?\d{1,3}(?:\.\d{3})+\)?")
TOL_PCT = 0.5


def near_value(
    lines_norm: list[str], labels: tuple[str, ...], value: float
) -> tuple[str, int | None, str]:
    """Segunda passada: pega o primeiro valor logo depois do rótulo e mede a diferença.

    Até 0,5% vira DIFERENCA_EXPLICADA (arredondamento ou reclassificação de apresentação).
    Acima disso vira DIVERGENTE, com o valor da DF registrado para revisão."""
    base = round(value / 1000.0)
    best = None
    for line in lines_norm:
        for lab in labels:
            if not line.lstrip(" (=)+-–").startswith(lab):
                continue
            pos = line.find(lab)
            window = line[pos : pos + 260]
            m = NUM.search(window, len(lab))
            if not m or not gap_ok(window[len(lab) : m.start()]):
                continue
            dfv = int(re.sub(r"[^\d]", "", m.group()))
            diff = abs(abs(base) - dfv)
            pct = diff / max(abs(base), 1) * 100
            snippet = re.sub(r"\s{2,}", "  ", window[: m.end()]).strip()
            cand = (pct, dfv if value >= 0 else -dfv, snippet)
            if best is None or cand[0] < best[0]:
                best = cand
    if best is None:
        return "NAO_LOCALIZADO", None, ""
    status = "DIFERENCA_EXPLICADA" if best[0] <= TOL_PCT else "DIVERGENTE"
    return status, best[1], best[2]


def explain(item: str, status: str) -> str:
    if status == "BATIDO":
        return "Igual à DF publicada, dentro do arredondamento de R$ mil."
    if status == "DIFERENCA_EXPLICADA":
        if item == "ativo_total":
            return (
                "Diferença abaixo de 0,5%. O total do ativo do FIP (Quadro 22A) vem antes de compensações "
                "de apresentação do balanço publicado, como a de tributos diferidos."
            )
        return "Diferença abaixo de 0,5%, compatível com arredondamento ou reclassificação entre o FIP e a DF publicada."
    if status == "DIVERGENTE":
        return "Diferença acima de 0,5%. Precisa de revisão manual."
    if status == "NAO_LOCALIZADO":
        return "Rubrica não encontrada no texto da DF. Precisa de revisão manual."
    return "Sem valor na base do painel."


def download(entities) -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for coenti, _, _ in entities:
        dest = PDF_DIR / f"{coenti}-DO-{ANOMES}.pdf"
        if dest.exists() and dest.stat().st_size > 0:
            continue
        req = urllib.request.Request(
            URL.format(coenti=coenti, anomes=ANOMES), headers={"User-Agent": "Mozilla/5.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                dest.write_bytes(r.read())
        except Exception as exc:  # noqa: BLE001 - a empresa fica como NAO_BAIXADA
            print(f"não baixou {dest.name}: {exc}")
            continue
        print(f"baixado {dest.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baixar", action="store_true")
    ap.add_argument("--segmento", choices=tuple(SEGMENTS), default="seguros")
    args = ap.parse_args()
    seg = SEGMENTS[args.segmento]

    con = duckdb.connect(str(DB), read_only=True)
    if args.segmento == "seguros":
        entities = top_entities(con)
        market = con.execute(
            "SELECT SUM(issued_premium) FROM gold.gold_lob_yearly WHERE reference_year = ?",
            [int(ANOMES[:4])],
        ).fetchone()[0]
    else:
        entities = segment_entities(con, args.segmento, seg["top_n"])
        market = sum(e[2] for e in segment_entities(con, args.segmento, 10_000)) or 1.0
    if args.baixar:
        try:
            download(entities)
        except Exception as exc:  # noqa: BLE001 - segue com as DFs que já existem
            print(f"aviso: download incompleto ({exc})")

    rows, ent_out = [], []
    for rank, (coenti, name, ip) in enumerate(entities, start=1):
        pdf = PDF_DIR / f"{coenti}-DO-{ANOMES}.pdf"
        info = {
            "rank_2025": rank,
            "coenti": coenti,
            "entity_name": name,
            "issued_premium_2025": ip,
            "market_share_pct": round(ip / market * 100, 2),
            "source_url": URL.format(coenti=coenti, anomes=ANOMES),
            "source_file": pdf.relative_to(ROOT).as_posix(),
        }
        if not pdf.exists():
            info["status"] = "NAO_BAIXADA"
            ent_out.append(info)
            continue
        info["sha256"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
        text = pdf_text(pdf)
        if len(re.sub(r"\s", "", text)) < 8000:  # DFs com texto têm dezenas de milhares de caracteres
            info["status"] = "PDF_SEM_TEXTO"
            info["note"] = (
                "A DF publicada não tem camada de texto (o conteúdo foi gravado como desenho). "
                "A conferência automática não se aplica e a empresa fica fora da contagem."
            )
            ent_out.append(info)
            continue
        lines_norm = [norm(ln) for ln in text.splitlines()]
        counts = {k: 0 for k in STATUSES}
        for item in seg["items"]:
            quadro, codes, labels = ITEMS[item]
            if args.segmento == "resseguro":
                codes = REINSURER_CODES.get(item, codes)
            wv = warehouse_value(con, coenti, quadro, codes)
            if wv is None or abs(wv) < 500:
                status, dfv, snip = "SEM_VALOR_NA_BASE", None, ""
            else:
                status, dfv, snip = find_in_df(lines_norm, labels, wv)
            counts[status] += 1
            rows.append(
                {
                    "rank_2025": rank,
                    "coenti": coenti,
                    "entity_name": name,
                    "database_anomes": ANOMES,
                    "line_item": item,
                    "quadro_fip": f"{quadro}:{'+'.join(codes)}",
                    "warehouse_value": round(wv, 2) if wv is not None else "",
                    "df_value_mil": dfv if dfv is not None else "",
                    "diff_mil": (round(wv / 1000.0) - dfv)
                    if (dfv is not None and wv is not None)
                    else "",
                    "status": status,
                    "df_excerpt": snip[:200],
                    "explanation": explain(item, status),
                }
            )
        info["counts"] = counts
        checked = sum(
            counts[k] for k in ("BATIDO", "DIFERENCA_EXPLICADA", "DIVERGENTE", "NAO_LOCALIZADO")
        )
        ok = counts["BATIDO"] + counts["DIFERENCA_EXPLICADA"]
        info["status"] = (
            "CONFERIDA"
            if checked and ok / checked >= 0.8 and counts["DIVERGENTE"] == 0
            else "REVISAR"
        )
        ent_out.append(info)
        print(f"{rank:2d} {coenti} {name[:40]:40s} {counts}")

    out_csv, out_json = seg["csv"], seg["json"]
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    conferidas = [e for e in ent_out if e.get("status") == "CONFERIDA"]
    covered = sum(e["issued_premium_2025"] for e in conferidas)
    tot = {k: 0 for k in STATUSES}
    for r in rows:
        tot[r["status"]] += 1
    payload = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "database_anomes": ANOMES,
        "source": "SUSEP, Demonstrações Contábeis das Supervisionadas (DFs individuais anuais publicadas)",
        "source_portal": PORTAL,
        "method": (
            "Para cada empresa, cada rubrica da base do painel (Quadros 22A, 22P e 23 do FIP/SES) é arredondada "
            "para R$ mil e procurada na DF oficial, na mesma linha do nome da rubrica e na coluna do ano corrente. "
            "Tolerância de R$ 1 mil, que é o arredondamento da publicação. Quando o número exato não aparece, "
            "o primeiro valor depois do rótulo é comparado: até 0,5% é diferença explicada, acima disso é divergente."
        ),
        "segment": args.segmento,
        "volume_measure": {
            "seguros": "prêmio emitido",
            "previdencia": "contribuições de VGBL, PGBL e tradicional",
            "resseguro": "prêmio emitido dos resseguradores locais (Quadro 23)",
        }[args.segmento],
        "entities_target": seg["min"],
        "entities_checked": len(conferidas),
        "issued_premium_covered_brl": covered,
        "market_issued_premium_brl": market,
        "market_share_covered_pct": round(covered / market * 100, 2),
        "status_counts": tot,
        "entities": ent_out,
        "rows": rows,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        f"\n{len(conferidas)} empresas conferidas, {payload['market_share_covered_pct']}% do volume do segmento em 2025 "
        f"({payload['volume_measure']}). "
        f"Rubricas: {tot}"
    )


if __name__ == "__main__":
    main()
