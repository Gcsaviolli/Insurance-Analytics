"""Regiões / UF: volume do mercado por estado e por macrorregião.

Mesma leitura das páginas "Danos e Pessoas (UF)" e "Previdência (UF)" do Painel de
Inteligência da SUSEP, montada sobre as tabelas SES por UF (camada bronze).

Fontes por segmento:
- danos, pessoas, seguros: bronze.ses_uf2, coluna premio_dir (Prêmios Diretos por UF e ramo).
  Pessoas = macro-ramos 09, 13 e 22 (o mesmo corte do restante do painel). Danos = o restante.
  Os ramos de acumulação (0992, 0994 e 1392) ficam fora de seguros e formam o segmento vgbl.
  Nos ramos de pessoas o premio_dir por UF já inclui o prêmio emitido em regime de
  capitalização (vida individual, dotais), como o prêmio emitido bruto do painel.
- vgbl: bronze.ses_uf2, ramos de acumulação 0992, 0994 e 1392 (contribuições de VGBL e afins).
- previdencia: bronze.ses_pgbl_uf (PGBL) + bronze.ses_prev_uf (tradicional), coluna contrib.
  Também disponíveis em separado como pgbl e tradicional.
- capitalizacao: bronze.ses_cap_uf, coluna premio.
- mercado: soma de danos, pessoas, vgbl, PGBL, tradicional e capitalização (sem dupla contagem).

Janelas (window):
- ytd: janeiro até o mês de referência.
- month: só o mês de referência.
- 12m: os 12 meses que terminam no mês de referência.
A variação anual compara com a mesma janela deslocada 12 meses para trás.

A conferência interna (reconciliation) compara a soma das 27 UF com o total nacional da
mesma fonte e com os totais nacionais usados no resto do painel.
"""

from __future__ import annotations

import math
from typing import Any

# --------------------------------------------------------------------------------------
# Referência geográfica
# --------------------------------------------------------------------------------------
REGIONS: tuple[str, ...] = ("Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul")
REGION_EN: dict[str, str] = {
    "Norte": "North",
    "Nordeste": "Northeast",
    "Centro-Oeste": "Center-West",
    "Sudeste": "Southeast",
    "Sul": "South",
}

# UF: (nome, macrorregião)
UFS: dict[str, tuple[str, str]] = {
    "AC": ("Acre", "Norte"),
    "AP": ("Amapá", "Norte"),
    "AM": ("Amazonas", "Norte"),
    "PA": ("Pará", "Norte"),
    "RO": ("Rondônia", "Norte"),
    "RR": ("Roraima", "Norte"),
    "TO": ("Tocantins", "Norte"),
    "AL": ("Alagoas", "Nordeste"),
    "BA": ("Bahia", "Nordeste"),
    "CE": ("Ceará", "Nordeste"),
    "MA": ("Maranhão", "Nordeste"),
    "PB": ("Paraíba", "Nordeste"),
    "PE": ("Pernambuco", "Nordeste"),
    "PI": ("Piauí", "Nordeste"),
    "RN": ("Rio Grande do Norte", "Nordeste"),
    "SE": ("Sergipe", "Nordeste"),
    "DF": ("Distrito Federal", "Centro-Oeste"),
    "GO": ("Goiás", "Centro-Oeste"),
    "MT": ("Mato Grosso", "Centro-Oeste"),
    "MS": ("Mato Grosso do Sul", "Centro-Oeste"),
    "ES": ("Espírito Santo", "Sudeste"),
    "MG": ("Minas Gerais", "Sudeste"),
    "RJ": ("Rio de Janeiro", "Sudeste"),
    "SP": ("São Paulo", "Sudeste"),
    "PR": ("Paraná", "Sul"),
    "RS": ("Rio Grande do Sul", "Sul"),
    "SC": ("Santa Catarina", "Sul"),
}

# --------------------------------------------------------------------------------------
# Segmentos
# --------------------------------------------------------------------------------------
PESSOAS_LOB_GROUPS: tuple[str, ...] = ("09", "13", "22")
ACCUMULATION_RAMOS: tuple[str, ...] = ("0992", "0994", "1392")

COMPONENTS: tuple[str, ...] = ("danos", "pessoas", "vgbl", "pgbl", "tradicional", "capitalizacao")
COMPONENT_LABEL: dict[str, tuple[str, str]] = {
    "danos": ("Danos", "Property and casualty"),
    "pessoas": ("Pessoas", "Life and health"),
    "vgbl": ("VGBL", "VGBL"),
    "pgbl": ("PGBL", "PGBL"),
    "tradicional": ("Previdência tradicional", "Traditional pension"),
    "capitalizacao": ("Capitalização", "Capitalization"),
}

SEGMENTS: dict[str, dict[str, Any]] = {
    "danos": {
        "components": ("danos",),
        "label": ("Seguros de danos", "Property and casualty insurance"),
        "measure": ("Prêmios diretos", "Direct premiums"),
    },
    "pessoas": {
        "components": ("pessoas",),
        "label": ("Seguros de pessoas", "Life and health insurance"),
        "measure": ("Prêmios diretos", "Direct premiums"),
    },
    "seguros": {
        "components": ("danos", "pessoas"),
        "label": ("Seguros (danos e pessoas)", "Insurance (P&C and life)"),
        "measure": ("Prêmios diretos", "Direct premiums"),
    },
    "vgbl": {
        "components": ("vgbl",),
        "label": ("VGBL", "VGBL"),
        "measure": ("Contribuições", "Contributions"),
    },
    "previdencia": {
        "components": ("pgbl", "tradicional"),
        "label": ("Previdência (PGBL e tradicional)", "Pensions (PGBL and traditional)"),
        "measure": ("Contribuições", "Contributions"),
    },
    "pgbl": {
        "components": ("pgbl",),
        "label": ("PGBL", "PGBL"),
        "measure": ("Contribuições", "Contributions"),
    },
    "tradicional": {
        "components": ("tradicional",),
        "label": ("Previdência tradicional", "Traditional pension"),
        "measure": ("Contribuições", "Contributions"),
    },
    "capitalizacao": {
        "components": ("capitalizacao",),
        "label": ("Capitalização", "Capitalization"),
        "measure": ("Receitas de capitalização", "Capitalization revenues"),
    },
    "mercado": {
        "components": COMPONENTS,
        "label": ("Mercado supervisionado", "Supervised market"),
        "measure": ("Prêmios e contribuições", "Premiums and contributions"),
    },
}

WINDOWS: tuple[str, ...] = ("ytd", "month", "12m")
WINDOW_LABEL: dict[str, tuple[str, str]] = {
    "ytd": ("Acumulado no ano", "Year to date"),
    "month": ("Mês de referência", "Reference month"),
    "12m": ("Últimos 12 meses", "Trailing 12 months"),
}

SOURCES: dict[str, tuple[str, str]] = {
    "danos": ("ses_uf2", "premio_dir"),
    "pessoas": ("ses_uf2", "premio_dir"),
    "vgbl": ("ses_uf2", "premio_dir"),
    "pgbl": ("ses_pgbl_uf", "contrib"),
    "tradicional": ("ses_prev_uf", "contrib"),
    "capitalizacao": ("ses_cap_uf", "premio"),
}


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
def _num(col: str) -> str:
    return f"COALESCE(TRY_CAST(REPLACE(TRIM(CAST({col} AS VARCHAR)), ',', '.') AS DOUBLE), 0.0)"


def _sql_list(vals: tuple[str, ...]) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in vals)


def _f(v: Any) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(x) or math.isinf(x) else x


def _r(v: float | None, d: int = 2) -> float | None:
    return None if v is None else round(_f(v), d) + 0.0


def _pct(num: float | None, den: float | None, d: int = 2) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    return round(num / den * 100.0, d) + 0.0


def _yoy(cur: float | None, prior: float | None) -> float | None:
    if cur is None or prior is None or prior <= 0:
        return None
    return round((cur - prior) / prior * 100.0, 2) + 0.0


def _diff_pct(ours: float, ref: float) -> float | None:
    if not ref:
        return None
    return round((ours / ref - 1.0) * 100.0, 4) + 0.0


def _shift(anomes: int, months: int) -> int:
    """anomes deslocado em `months` meses (negativo volta no tempo)."""
    y, m = divmod(anomes, 100)
    total = y * 12 + (m - 1) + months
    return (total // 12) * 100 + (total % 12) + 1


def _cursor(con: Any) -> tuple[Any, bool]:
    if hasattr(con, "cursor"):
        try:
            return con.cursor(), True
        except Exception:  # noqa: BLE001 - fall back to the object itself
            pass
    return con, False


def _existing_tables(cur: Any) -> set[str]:
    rows = cur.execute(
        "SELECT LOWER(table_schema) || '.' || LOWER(table_name) FROM information_schema.tables"
    ).fetchall()
    return {str(r[0]) for r in rows}


def _parse_period(cur: Any, period: Any, tables: set[str]) -> int:
    """Mês de referência como anomes (AAAAMM). Vazio: último mês disponível nas fontes por UF."""
    if isinstance(period, dict):
        if period.get("year") and period.get("ref_month"):
            return int(period["year"]) * 100 + int(str(period["ref_month"]))
        period = period.get("period_id") or period.get("period") or ""
    if isinstance(period, int):
        return period if period > 9999 else period * 100 + 12
    s = str(period or "").strip().replace("-", "").replace("/", "")
    if len(s) == 6 and s.isdigit():
        return int(s)
    if len(s) == 4 and s.isdigit():
        return int(s) * 100 + 12
    best = 0
    for t in ("ses_uf2", "ses_pgbl_uf", "ses_prev_uf", "ses_cap_uf"):
        if f"bronze.{t}" in tables:
            v = cur.execute(f"SELECT MAX(TRIM(CAST(damesano AS VARCHAR))) FROM bronze.{t}").fetchone()[0]
            if v and str(v).isdigit():
                best = max(best, int(v))
    if not best:
        raise ValueError("Nenhum período disponível nas tabelas SES por UF")
    return best


def window_bounds(ref: int, window: str) -> tuple[int, int]:
    """(início, fim) em anomes da janela que termina em `ref`."""
    if window == "month":
        return ref, ref
    if window == "12m":
        return _shift(ref, -11), ref
    return (ref // 100) * 100 + 1, ref


def _uf2_component_sql() -> str:
    ramo = "LPAD(TRIM(CAST(ramos AS VARCHAR)), 4, '0')"
    return (
        f"CASE WHEN {ramo} IN ({_sql_list(ACCUMULATION_RAMOS)}) THEN 'vgbl' "
        f"WHEN LEFT({ramo}, 2) IN ({_sql_list(PESSOAS_LOB_GROUPS)}) THEN 'pessoas' "
        "ELSE 'danos' END"
    )


def _uf_values(
    cur: Any,
    tables: set[str],
    components: tuple[str, ...],
    cur_win: tuple[int, int],
    prior_win: tuple[int, int],
) -> dict[tuple[str, str, str], float]:
    """{(uf, 'cur'|'prior', componente): valor} lidos das tabelas SES por UF."""
    am = "TRIM(CAST(damesano AS VARCHAR))"
    c0, c1 = str(cur_win[0]), str(cur_win[1])
    p0, p1 = str(prior_win[0]), str(prior_win[1])
    bucket = f"CASE WHEN {am} BETWEEN '{c0}' AND '{c1}' THEN 'cur' ELSE 'prior' END"
    where = f"({am} BETWEEN '{c0}' AND '{c1}') OR ({am} BETWEEN '{p0}' AND '{p1}')"
    parts: list[str] = []
    uf2 = [c for c in components if SOURCES[c][0] == "ses_uf2"]
    if uf2 and "bronze.ses_uf2" in tables:
        parts.append(
            f"SELECT UPPER(TRIM(uf)) AS uf, {bucket} AS b, {_uf2_component_sql()} AS comp, "
            f"SUM({_num('premio_dir')}) AS v FROM bronze.ses_uf2 WHERE {where} GROUP BY ALL"
        )
    for comp in components:
        table, col = SOURCES[comp]
        if table == "ses_uf2" or f"bronze.{table}" not in tables:
            continue
        parts.append(
            f"SELECT UPPER(TRIM(uf)) AS uf, {bucket} AS b, '{comp}' AS comp, "
            f"SUM({_num(col)}) AS v FROM bronze.{table} WHERE {where} GROUP BY ALL"
        )
    out: dict[tuple[str, str, str], float] = {}
    for sql in parts:
        for uf, b, comp, v in cur.execute(sql).fetchall():
            if comp not in components:
                continue
            key = (str(uf or ""), str(b), str(comp))
            out[key] = out.get(key, 0.0) + _f(v)
    return out


# --------------------------------------------------------------------------------------
# Conferência interna
# --------------------------------------------------------------------------------------
def _scalar(cur: Any, sql: str) -> float | None:
    try:
        row = cur.execute(sql).fetchone()
    except Exception:  # noqa: BLE001 - optional source
        return None
    return None if row is None or row[0] is None else _f(row[0])


def _rec_line(
    component: str,
    reference: str,
    uf_total: float,
    national: float | None,
    tol_pct: float,
    note_pt: str,
    note_en: str,
    concept_gap: bool = False,
) -> dict[str, Any]:
    """concept_gap: a referência usa outro conceito, então a diferença é esperada."""
    diff = None if national is None else uf_total - national
    dpct = None if national is None else _diff_pct(uf_total, national)
    if national is None:
        status = "sem_fonte"
    elif dpct is None:
        status = "ok" if abs(diff or 0.0) < 0.5 else "divergente"
    else:
        status = "ok" if abs(dpct) <= tol_pct else ("conceito" if concept_gap else "divergente")
    return {
        "component": component,
        "reference": reference,
        "uf_total": _r(uf_total),
        "national_total": _r(national),
        "diff": _r(diff),
        "diff_pct": dpct,
        "tolerance_pct": tol_pct,
        "status": status,
        "note": note_pt,
        "note_en": note_en,
        "concept_gap": concept_gap,
    }


def _reconciliation(
    cur: Any,
    tables: set[str],
    components: tuple[str, ...],
    uf_totals: dict[str, float],
    win: tuple[int, int],
) -> list[dict[str, Any]]:
    s, e = str(win[0]), str(win[1])
    am = "TRIM(CAST(damesano AS VARCHAR))"
    w = f"{am} BETWEEN '{s}' AND '{e}'"
    acc = _sql_list(ACCUMULATION_RAMOS)
    pes = _sql_list(PESSOAS_LOB_GROUPS)
    ramo = "LPAD(TRIM(CAST(coramo AS VARCHAR)), 4, '0')"
    lines: list[dict[str, Any]] = []
    has_seg = "bronze.ses_seguros" in tables
    has_pen = "gold.gold_pension_monthly" in tables

    def seg_sum(expr: str, cond: str) -> float | None:
        if not has_seg:
            return None
        return _scalar(cur, f"SELECT SUM({expr}) FROM bronze.ses_seguros WHERE {w} AND {cond}")

    def pen_sum(product: str) -> float | None:
        if not has_pen:
            return None
        return _scalar(
            cur,
            f"SELECT SUM(contributions) FROM gold.gold_pension_monthly "
            f"WHERE anomes BETWEEN {win[0]} AND {win[1]} AND product = '{product}'",
        )

    danos_cond = f"{ramo} NOT IN ({acc}) AND LEFT({ramo}, 2) NOT IN ({pes})"
    pessoas_cond = f"{ramo} NOT IN ({acc}) AND LEFT({ramo}, 2) IN ({pes})"
    pd, pe2, pcap = _num("premio_direto"), _num("premio_emitido2"), _num("premio_emitido_cap")

    if "danos" in components:
        u = uf_totals.get("danos", 0.0)
        lines.append(
            _rec_line(
                "danos",
                "ses_seguros.premio_direto",
                u,
                seg_sum(pd, danos_cond),
                0.01,
                "Mesmo conceito (prêmio direto). Deve fechar.",
                "Same concept (direct premium). Should close.",
            )
        )
        lines.append(
            _rec_line(
                "danos",
                "ses_seguros.premio_emitido2",
                u,
                seg_sum(pe2, danos_cond),
                0.5,
                "Prêmio emitido bruto do painel. A UF usa prêmio direto, sem cosseguro aceito e "
                "sem os ajustes do prêmio emitido (RVNE, restituições).",
                "Gross written premium used elsewhere. The state table uses direct premium, "
                "without accepted coinsurance and the written premium adjustments.",
                True,
            )
        )
    if "pessoas" in components:
        u = uf_totals.get("pessoas", 0.0)
        lines.append(
            _rec_line(
                "pessoas",
                "ses_seguros.premio_direto + premio_emitido_cap",
                u,
                seg_sum(f"{pd} + {pcap}", pessoas_cond),
                0.01,
                "Na UF o prêmio direto de pessoas já traz o prêmio em regime de capitalização "
                "(vida individual, dotais). Deve fechar.",
                "In the state table the life direct premium already includes premiums under "
                "the capitalization regime. Should close.",
            )
        )
        lines.append(
            _rec_line(
                "pessoas",
                "ses_seguros.premio_emitido2 + premio_emitido_cap",
                u,
                seg_sum(f"{pe2} + {pcap}", pessoas_cond),
                1.0,
                "Prêmio emitido bruto do painel (premio_emitido2 mais capitalização). A diferença "
                "é o cosseguro aceito e os ajustes do prêmio emitido.",
                "Gross written premium used elsewhere. The gap is accepted coinsurance and the "
                "written premium adjustments.",
                True,
            )
        )
    if "vgbl" in components:
        u = uf_totals.get("vgbl", 0.0)
        lines.append(
            _rec_line(
                "vgbl",
                "gold_pension_monthly VGBL",
                u,
                pen_sum("VGBL"),
                0.1,
                "Contribuições de VGBL (ses_contrib_benef) contra os ramos 0992, 0994 e 1392 "
                "da tabela por UF.",
                "VGBL contributions (ses_contrib_benef) against lines 0992, 0994 and 1392 of "
                "the state table.",
            )
        )
    if "pgbl" in components:
        lines.append(
            _rec_line(
                "pgbl",
                "gold_pension_monthly PGBL",
                uf_totals.get("pgbl", 0.0),
                pen_sum("PGBL"),
                0.5,
                "Quadros diferentes (PGBL por UF e contribuições por produto). Pequenas "
                "diferenças de envio por companhia.",
                "Different SES forms (PGBL by state and contributions by product). Small "
                "filing differences per company.",
            )
        )
    if "tradicional" in components:
        lines.append(
            _rec_line(
                "tradicional",
                "gold_pension_monthly TRAD",
                uf_totals.get("tradicional", 0.0),
                pen_sum("TRAD"),
                0.5,
                "Quadros diferentes (previdência por UF e contribuições por produto). A "
                "diferença vem de poucas companhias: em 2026 uma EAPC informa por UF cerca de "
                "10% abaixo do quadro por produto todo mês, e há meses sem linha por UF.",
                "Different SES forms (pension by state and contributions by product). The gap "
                "comes from a few companies: in 2026 one pension entity files about 10% less by "
                "state than by product every month, and some months have no state row.",
            )
        )
    if "capitalizacao" in components and "bronze.ses_dados_cap" in tables:
        lines.append(
            _rec_line(
                "capitalizacao",
                "ses_dados_cap.receitascap",
                uf_totals.get("capitalizacao", 0.0),
                _scalar(cur, f"SELECT SUM({_num('receitascap')}) FROM bronze.ses_dados_cap WHERE {w}"),
                0.1,
                "Receitas de capitalização por modalidade. Deve fechar.",
                "Capitalization revenues by product type. Should close.",
            )
        )
    prev_cap = {"pgbl", "tradicional", "capitalizacao"}
    if prev_cap.issubset(components) and "bronze.ses_prev_cap_uf" in tables:
        lines.append(
            _rec_line(
                "pgbl+tradicional+capitalizacao",
                "ses_prev_cap_uf.valor",
                sum(uf_totals.get(c, 0.0) for c in prev_cap),
                _scalar(cur, f"SELECT SUM({_num('valor')}) FROM bronze.ses_prev_cap_uf WHERE {w}"),
                0.1,
                "Tabela consolidada da SUSEP (previdência e capitalização por UF). Deve fechar.",
                "SUSEP consolidated table (pension and capitalization by state). Should close.",
            )
        )
    return lines


# --------------------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------------------
def get_regions(
    con: Any, period: Any = "", segment: str = "mercado", window: str = "ytd"
) -> dict[str, Any]:
    """Volume por UF e por macrorregião de um segmento numa janela que termina em `period`."""
    seg = (segment or "mercado").strip().lower()
    if seg not in SEGMENTS:
        raise ValueError(f"Segmento desconhecido: {segment}. Use um de {sorted(SEGMENTS)}")
    win = (window or "ytd").strip().lower()
    if win not in WINDOWS:
        raise ValueError(f"Janela desconhecida: {window}. Use ytd, month ou 12m")
    cur, owned = _cursor(con)
    try:
        tables = _existing_tables(cur)
        ref = _parse_period(cur, period, tables)
        cur_win = window_bounds(ref, win)
        prior_win = (_shift(cur_win[0], -12), _shift(cur_win[1], -12))
        components: tuple[str, ...] = SEGMENTS[seg]["components"]
        vals = _uf_values(cur, tables, components, cur_win, prior_win)

        uf_rows: list[dict[str, Any]] = []
        unknown: dict[str, float] = {}
        comp_tot = {c: 0.0 for c in components}
        comp_tot_prior = {c: 0.0 for c in components}
        for (uf, b, comp), v in vals.items():
            if uf not in UFS and b == "cur":
                unknown[uf or "?"] = unknown.get(uf or "?", 0.0) + v
        for uf, (name, region) in UFS.items():
            comps = {c: vals.get((uf, "cur", c), 0.0) for c in components}
            comps_prior = {c: vals.get((uf, "prior", c), 0.0) for c in components}
            for c in components:
                comp_tot[c] += comps[c]
                comp_tot_prior[c] += comps_prior[c]
            uf_rows.append(
                {
                    "uf": uf,
                    "name": name,
                    "region": region,
                    "region_en": REGION_EN[region],
                    "value": sum(comps.values()),
                    "prior": sum(comps_prior.values()),
                    "components": comps,
                }
            )
        total = sum(r["value"] for r in uf_rows)
        total_prior = sum(r["prior"] for r in uf_rows)

        reg_acc: dict[str, dict[str, Any]] = {
            r: {"value": 0.0, "prior": 0.0, "ufs": []} for r in REGIONS
        }
        for r in uf_rows:
            acc = reg_acc[r["region"]]
            acc["value"] += r["value"]
            acc["prior"] += r["prior"]
            acc["ufs"].append(r["uf"])

        for r in uf_rows:
            r["share_pct"] = _pct(r["value"], total)
            r["yoy_pct"] = _yoy(r["value"], r["prior"])
            r["value"] = _r(r["value"])
            r["prior"] = _r(r["prior"])
            r["components"] = {c: _r(v) for c, v in r["components"].items()}
        uf_rows.sort(key=lambda r: (-(r["value"] or 0.0), r["uf"]))
        for i, r in enumerate(uf_rows, start=1):
            r["rank"] = i

        regions = [
            {
                "region": name,
                "region_en": REGION_EN[name],
                "value": _r(acc["value"]),
                "prior": _r(acc["prior"]),
                "share_pct": _pct(acc["value"], total),
                "yoy_pct": _yoy(acc["value"], acc["prior"]),
                "uf_count": len(acc["ufs"]),
                "ufs": sorted(acc["ufs"]),
            }
            for name, acc in reg_acc.items()
        ]
        regions.sort(key=lambda r: -(r["value"] or 0.0))

        by_component = [
            {
                "component": c,
                "label": COMPONENT_LABEL[c][0],
                "label_en": COMPONENT_LABEL[c][1],
                "source": f"bronze.{SOURCES[c][0]}.{SOURCES[c][1]}",
                "value": _r(comp_tot[c]),
                "prior": _r(comp_tot_prior[c]),
                "share_pct": _pct(comp_tot[c], total),
                "yoy_pct": _yoy(comp_tot[c], comp_tot_prior[c]),
            }
            for c in components
        ]
        missing = sorted(
            {f"bronze.{SOURCES[c][0]}" for c in components} - tables
        )
        reconciliation = _reconciliation(cur, tables, components, comp_tot, cur_win)
    finally:
        if owned:
            try:
                cur.close()
            except Exception:  # noqa: BLE001
                pass

    meta = SEGMENTS[seg]
    ref_id = f"{ref // 100:04d}-{ref % 100:02d}"
    return {
        "view": "regions",
        "segment": seg,
        "segment_label": meta["label"][0],
        "segment_label_en": meta["label"][1],
        "measure": meta["measure"][0],
        "measure_en": meta["measure"][1],
        "components": list(components),
        "window": win,
        "window_label": WINDOW_LABEL[win][0],
        "window_label_en": WINDOW_LABEL[win][1],
        "period": ref_id,
        "range": {"start_anomes": cur_win[0], "end_anomes": cur_win[1]},
        "prior_range": {"start_anomes": prior_win[0], "end_anomes": prior_win[1]},
        "total": _r(total),
        "total_prior": _r(total_prior),
        "yoy_pct": _yoy(total, total_prior),
        "ufs": uf_rows,
        "regions": regions,
        "by_component": by_component,
        "unmapped_uf": {k: _r(v) for k, v in sorted(unknown.items())},
        "missing_sources": missing,
        "reconciliation": reconciliation,
        "segments_available": list(SEGMENTS),
        "windows_available": list(WINDOWS),
    }
