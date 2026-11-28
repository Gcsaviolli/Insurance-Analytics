"""Multi-layer economic group resolution engine with full audit trail.

Layers (in precedence order from base to highest priority):
1. Official SUSEP layer (`Ses_grupos_economicos` + `Ses_cias`), splitting generic
   buckets (`01225` Independentes, `99999` Outros) into entity-level groups.
2. External automatic enrichment layer (BrasilAPI CNPJ / QSA lookup) with polite
   rate limiting, retries, timeouts, graceful offline fallback, and persistent
   JSON cache (`data/warehouse/cnpj_qsa_cache.json`).
3. Versioned manual overrides (`config/group_overrides.yaml`) with effective
   dates (`effective_from`, `effective_to`), `reason`, and `evidence`.
"""

from __future__ import annotations

import csv
import json
import logging
import re
import time
import unicodedata
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb
import httpx
import yaml

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OVERRIDES_PATH = PROJECT_ROOT / "config" / "group_overrides.yaml"
DEFAULT_CACHE_PATH = PROJECT_ROOT / "data" / "warehouse" / "cnpj_qsa_cache.json"
DEFAULT_AUDIT_CSV_PATH = PROJECT_ROOT / "exports" / "economic_groups_audit.csv"
DEFAULT_LISTA_EMPRESAS_PATH = PROJECT_ROOT / "docs_susep" / "LISTAEMPRESAS.csv"

BRASILAPI_CNPJ_URL = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"

DEFAULT_GENERIC_CODES = {"01225", "1225", "99999", "00000", ""}
DEFAULT_GENERIC_NAMES = {
    "INDEPENDENTES",
    "INDEPENDENTE",
    "OUTROS",
    "OUTROS GRUPOS",
    "SEM GRUPO",
    "NAO INFORMADO",
    "NAO CLASSIFICADO",
    "",
}

AUDIT_COLUMNS = [
    "coenti",
    "entity_name",
    "cnpj",
    "official_cogrupo",
    "official_nogrupo",
    "resolved_group_id",
    "resolved_group_name",
    "source_rule",
    "reason",
    "evidence",
    "effective_from",
    "effective_to",
    "updated_at",
]


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"none", "nan", "null"}:
        return ""
    return re.sub(r"\s+", " ", text)


def _normalize_ascii_upper(value: Any) -> str:
    text = _normalize_text(value)
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return ascii_only.upper()


def _normalize_coenti(value: Any) -> str:
    digits = re.sub(r"\D", "", _normalize_text(value))
    if not digits:
        return ""
    return digits.zfill(5)


def _normalize_cogrupo(value: Any) -> str:
    text = _normalize_text(value)
    if not text:
        return ""
    digits = re.sub(r"\D", "", text)
    if digits:
        return digits.zfill(5)
    return text.upper()


def _normalize_cnpj(value: Any) -> str:
    digits = re.sub(r"\D", "", _normalize_text(value))
    if not digits:
        return ""
    if len(digits) <= 14:
        return digits.zfill(14)
    return digits[:14]


def _slugify(value: str, max_len: int = 32) -> str:
    cleaned = _normalize_ascii_upper(value)
    slug = re.sub(r"[^A-Z0-9]+", "_", cleaned).strip("_")
    return slug[:max_len] or "UNKNOWN"


def _parse_iso_date(value: str | date | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = _normalize_text(value)
    if not text:
        return None
    if re.fullmatch(r"\d{6}", text):
        return date(int(text[:4]), int(text[4:6]), 1)
    if re.fullmatch(r"\d{8}", text):
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _is_effective(
    ref_date: date,
    effective_from: str | None,
    effective_to: str | None,
) -> bool:
    start = _parse_iso_date(effective_from)
    end = _parse_iso_date(effective_to)
    if start is not None and ref_date < start:
        return False
    return not (end is not None and ref_date > end)


def _find_table(conn: duckdb.DuckDBPyConnection, candidates: list[str]) -> str | None:
    rows = conn.execute(
        """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_schema NOT IN ('information_schema', 'pg_catalog')
        """
    ).fetchall()
    lower_candidates = [c.lower() for c in candidates]
    # Exact table_name match first
    for cand in lower_candidates:
        for schema, name in rows:
            if name.lower() == cand:
                return f'"{schema}"."{name}"' if schema != "main" else f'"{name}"'
    # Suffix match (e.g. raw_ses_cias, bronze_ses_cias)
    for cand in lower_candidates:
        for schema, name in rows:
            if name.lower().endswith(cand):
                return f'"{schema}"."{name}"' if schema != "main" else f'"{name}"'
    return None


def _get_table_columns(conn: duckdb.DuckDBPyConnection, table_ref: str) -> dict[str, str]:
    desc = conn.execute(f"DESCRIBE {table_ref}").fetchall()
    return {row[0].lower(): row[0] for row in desc}


def _pick_column(col_map: dict[str, str], candidates: list[str]) -> str | None:
    for cand in candidates:
        if cand.lower() in col_map:
            return col_map[cand.lower()]
    return None


def load_overrides_config(overrides_path: Path) -> tuple[set[str], set[str], list[dict[str, Any]]]:
    """Load generic bucket definitions and versioned manual overrides from YAML."""
    if not overrides_path.exists():
        return set(DEFAULT_GENERIC_CODES), set(DEFAULT_GENERIC_NAMES), []

    raw = yaml.safe_load(overrides_path.read_text(encoding="utf-8")) or {}
    generic_cfg = raw.get("generic_buckets") or {}

    generic_codes = set(DEFAULT_GENERIC_CODES)
    for code in generic_cfg.get("codes") or []:
        norm = _normalize_cogrupo(code)
        generic_codes.add(norm)
        generic_codes.add(_normalize_text(code))

    generic_names = set(DEFAULT_GENERIC_NAMES)
    for name in generic_cfg.get("names") or []:
        generic_names.add(_normalize_ascii_upper(name))

    overrides = raw.get("overrides") or []
    return generic_codes, generic_names, overrides


def load_lista_empresas_cnpj(lista_path: Path) -> dict[str, tuple[str, str]]:
    """Load official SUSEP LISTAEMPRESAS.csv mapping coenti -> (name, cnpj)."""
    mapping: dict[str, tuple[str, str]] = {}
    if not lista_path.exists():
        return mapping

    for encoding in ("utf-8-sig", "latin-1"):
        try:
            with lista_path.open("r", encoding=encoding, newline="") as fh:
                lines = [ln for ln in fh if ln.strip()]
            reader = csv.DictReader(lines, delimiter=";")
            for row in reader:
                coenti = _normalize_coenti(
                    row.get("CodigoFIP") or row.get("coenti") or row.get("COENTI")
                )
                if not coenti:
                    continue
                name = _normalize_text(
                    row.get("NomeEntidade") or row.get("noenti") or row.get("NOENTI")
                )
                cnpj = _normalize_cnpj(row.get("CNPJ") or row.get("cnpj"))
                mapping[coenti] = (name, cnpj)
            break
        except UnicodeDecodeError:
            continue
    return mapping


def _load_qsa_cache(cache_path: Path) -> dict[str, Any]:
    if not cache_path.exists():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to read QSA cache at %s: %s", cache_path, exc)
        return {}


def _save_qsa_cache(cache_path: Path, cache: dict[str, Any]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def fetch_cnpj_brasilapi(
    cnpj: str,
    timeout_seconds: float = 8.0,
    max_retries: int = 2,
    client: httpx.Client | None = None,
) -> dict[str, Any] | None:
    """Fetch CNPJ payload from BrasilAPI with retries and graceful offline fallback."""
    url = BRASILAPI_CNPJ_URL.format(cnpj=cnpj)
    owns_client = client is None
    http_client = client or httpx.Client(
        timeout=timeout_seconds,
        headers={"User-Agent": "InsuranceAnalytics-ETL/0.1 (+https://github.com)"},
    )
    try:
        for attempt in range(max_retries + 1):
            try:
                resp = http_client.get(url)
                if resp.status_code == 200:
                    payload = resp.json()
                    return payload if isinstance(payload, dict) else None
                if resp.status_code == 404:
                    return {"_status": 404, "qsa": []}
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < max_retries:
                    time.sleep(0.6 * (attempt + 1))
                    continue
                return None
            except (httpx.HTTPError, ValueError) as exc:
                if attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                logger.warning("BrasilAPI lookup failed for CNPJ %s: %s", cnpj, exc)
                return None
    finally:
        if owns_client:
            http_client.close()
    return None


def extract_qsa_controller(payload: dict[str, Any]) -> tuple[str, str, str] | None:
    """Extract corporate controlling shareholder from BrasilAPI CNPJ payload.

    Returns (group_id, controller_name, evidence_detail) or None.
    """
    qsa = payload.get("qsa")
    if not isinstance(qsa, list) or not qsa:
        return None

    corporate_keywords = (
        "HOLDING",
        "PARTICIPAC",
        "SEGURO",
        "BANCO",
        "FINANCEIR",
        "INVESTIMENT",
        "S.A",
        "S/A",
        "LTDA",
        "GROUP",
        "GRUPO",
        "CORP",
        "CAPITAL",
    )
    best_candidate: tuple[int, str, str, str] | None = None

    for member in qsa:
        if not isinstance(member, dict):
            continue
        socio_name = _normalize_text(member.get("nome_socio"))
        if not socio_name:
            continue
        doc = re.sub(r"\D", "", _normalize_text(member.get("cnpj_cpf_do_socio")))
        qual = _normalize_ascii_upper(member.get("qualificacao_socio"))
        ident = member.get("identificador_de_socio")

        is_pj = ident == 1 or len(doc) == 14
        upper_name = _normalize_ascii_upper(socio_name)
        has_corp_kw = any(kw in upper_name for kw in corporate_keywords)
        is_controller_role = any(
            kw in qual for kw in ("CONTROLADOR", "ACIONISTA", "SOCIO", "MATRIZ")
        )

        if not (is_pj or (has_corp_kw and is_controller_role)):
            continue

        score = 0
        if is_pj:
            score += 3
        if "CONTROLADOR" in qual:
            score += 4
        elif "ACIONISTA" in qual or "SOCIO" in qual:
            score += 2
        if has_corp_kw:
            score += 1

        if best_candidate is None or score > best_candidate[0]:
            best_candidate = (score, socio_name, doc, qual)

    if best_candidate is None:
        return None

    _, ctrl_name, ctrl_doc, ctrl_qual = best_candidate
    if len(ctrl_doc) == 14:
        group_id = f"QSA_{ctrl_doc[:8]}"
        doc_label = ctrl_doc
    else:
        group_id = f"QSA_{_slugify(ctrl_name, max_len=24)}"
        doc_label = ctrl_doc or "N/D"

    evidence = f"Controlador QSA: {ctrl_name} (doc={doc_label}, qualificacao={ctrl_qual or 'N/D'})"
    return group_id, _normalize_ascii_upper(ctrl_name), evidence


def _detect_latest_reference_date(conn: duckdb.DuckDBPyConnection) -> date:
    """Detect latest reference date from warehouse tables if available."""
    for table_candidates in (
        ["gold_balance_sheet", "ses_balanco", "raw_ses_balanco"],
        ["ses_grupos_economicos", "raw_ses_grupos_economicos"],
        ["gold_solvency", "ses_pl_margem", "raw_ses_pl_margem"],
    ):
        table_ref = _find_table(conn, table_candidates)
        if not table_ref:
            continue
        cols = _get_table_columns(conn, table_ref)
        date_col = _pick_column(cols, ["reference_month", "damesano", "data_ref", "dt_ref"])
        if not date_col:
            continue
        try:
            row = conn.execute(
                f'SELECT MAX("{date_col}") FROM {table_ref} WHERE "{date_col}" IS NOT NULL'
            ).fetchone()
            if row and row[0] is not None:
                parsed = _parse_iso_date(str(row[0]))
                if parsed is not None:
                    return parsed
        except duckdb.Error:
            continue
    return datetime.now(UTC).date()


def _extract_entities_from_duckdb(
    conn: duckdb.DuckDBPyConnection,
    lista_empresas: dict[str, tuple[str, str]],
) -> list[dict[str, str]]:
    """Extract canonical entity list + latest official SUSEP economic group mapping."""
    cias_table = _find_table(conn, ["ses_cias", "raw_ses_cias", "bronze_ses_cias"])
    grupos_table = _find_table(
        conn,
        ["ses_grupos_economicos", "raw_ses_grupos_economicos", "bronze_ses_grupos_economicos"],
    )

    entities: dict[str, dict[str, str]] = {}

    if cias_table:
        cols = _get_table_columns(conn, cias_table)
        coenti_col = _pick_column(cols, ["coenti", "cod_enti", "codigofip"])
        name_col = _pick_column(cols, ["noenti", "nome_entidade", "entity_name", "nome"])
        cnpj_col = _pick_column(cols, ["cnpj", "nucnpj", "num_cnpj"])
        cogrupo_col = _pick_column(cols, ["cogrupo", "cod_grupo"])
        nogrupo_col = _pick_column(cols, ["nogrupo", "nome_grupo"])

        if coenti_col:
            select_parts = [f'CAST("{coenti_col}" AS VARCHAR) AS coenti']
            select_parts.append(
                f'CAST("{name_col}" AS VARCHAR) AS entity_name'
                if name_col
                else "'' AS entity_name"
            )
            select_parts.append(
                f'CAST("{cnpj_col}" AS VARCHAR) AS cnpj' if cnpj_col else "'' AS cnpj"
            )
            select_parts.append(
                f'CAST("{cogrupo_col}" AS VARCHAR) AS official_cogrupo'
                if cogrupo_col
                else "'' AS official_cogrupo"
            )
            select_parts.append(
                f'CAST("{nogrupo_col}" AS VARCHAR) AS official_nogrupo'
                if nogrupo_col
                else "'' AS official_nogrupo"
            )
            query = f"SELECT {', '.join(select_parts)} FROM {cias_table}"
            for coenti_raw, name_raw, cnpj_raw, cogrupo_raw, nogrupo_raw in conn.execute(
                query
            ).fetchall():
                coenti = _normalize_coenti(coenti_raw)
                if not coenti:
                    continue
                entities[coenti] = {
                    "coenti": coenti,
                    "entity_name": _normalize_text(name_raw),
                    "cnpj": _normalize_cnpj(cnpj_raw),
                    "official_cogrupo": _normalize_cogrupo(cogrupo_raw),
                    "official_nogrupo": _normalize_text(nogrupo_raw),
                }

    if grupos_table:
        cols = _get_table_columns(conn, grupos_table)
        coenti_col = _pick_column(cols, ["coenti", "cod_enti", "codigofip"])
        cogrupo_col = _pick_column(cols, ["cogrupo", "cod_grupo"])
        nogrupo_col = _pick_column(cols, ["nogrupo", "nome_grupo"])
        noenti_col = _pick_column(cols, ["noenti", "nome_entidade", "entity_name"])
        date_col = _pick_column(cols, ["damesano", "reference_month", "dt_ref"])

        if coenti_col and cogrupo_col:
            order_clause = f'ORDER BY "{date_col}" DESC NULLS LAST' if date_col else ""
            select_parts = [
                f'CAST("{coenti_col}" AS VARCHAR) AS coenti',
                f'CAST("{cogrupo_col}" AS VARCHAR) AS cogrupo',
                f'CAST("{nogrupo_col}" AS VARCHAR) AS nogrupo'
                if nogrupo_col
                else "'' AS nogrupo",
                f'CAST("{noenti_col}" AS VARCHAR) AS noenti' if noenti_col else "'' AS noenti",
            ]
            query = f"SELECT {', '.join(select_parts)} FROM {grupos_table} {order_clause}"
            seen_latest: set[str] = set()
            for coenti_raw, cogrupo_raw, nogrupo_raw, noenti_raw in conn.execute(query).fetchall():
                coenti = _normalize_coenti(coenti_raw)
                if not coenti or coenti in seen_latest:
                    continue
                seen_latest.add(coenti)
                cogrupo = _normalize_cogrupo(cogrupo_raw)
                nogrupo = _normalize_text(nogrupo_raw)
                noenti = _normalize_text(noenti_raw)
                if coenti not in entities:
                    entities[coenti] = {
                        "coenti": coenti,
                        "entity_name": noenti,
                        "cnpj": "",
                        "official_cogrupo": cogrupo,
                        "official_nogrupo": nogrupo,
                    }
                else:
                    if cogrupo:
                        entities[coenti]["official_cogrupo"] = cogrupo
                    if nogrupo:
                        entities[coenti]["official_nogrupo"] = nogrupo
                    if not entities[coenti]["entity_name"] and noenti:
                        entities[coenti]["entity_name"] = noenti

    # Backfill missing CNPJ or entity names from official SUSEP LISTAEMPRESAS.csv
    for coenti, ent in entities.items():
        if coenti in lista_empresas:
            lista_name, lista_cnpj = lista_empresas[coenti]
            if not ent["cnpj"] and lista_cnpj:
                ent["cnpj"] = lista_cnpj
            if not ent["entity_name"] and lista_name:
                ent["entity_name"] = lista_name
        if not ent["entity_name"]:
            ent["entity_name"] = f"ENTIDADE {coenti}"

    return sorted(entities.values(), key=lambda item: item["coenti"])


def _identify_priority_coentis(conn: duckdb.DuckDBPyConnection) -> list[str]:
    """Identify active/top entities by latest assets or premiums to prioritize API lookups."""
    for table_candidates, metric_candidates in (
        (["gold_balance_sheet", "ses_balanco"], ["total_assets", "valor", "ativo_total"]),
        (["gold_insurance_operations", "ses_seguros"], ["direct_premiums", "premio_direto"]),
    ):
        table_ref = _find_table(conn, table_candidates)
        if not table_ref:
            continue
        cols = _get_table_columns(conn, table_ref)
        coenti_col = _pick_column(cols, ["coenti", "cod_enti"])
        date_col = _pick_column(cols, ["reference_month", "damesano"])
        metric_col = _pick_column(cols, metric_candidates)
        if not (coenti_col and date_col and metric_col):
            continue
        try:
            rows = conn.execute(
                f"""
                WITH latest AS (SELECT MAX("{date_col}") AS max_dt FROM {table_ref})
                SELECT CAST("{coenti_col}" AS VARCHAR) AS coenti,
                       SUM(ABS(TRY_CAST("{metric_col}" AS DOUBLE))) AS score
                FROM {table_ref}, latest
                WHERE "{date_col}" = latest.max_dt
                GROUP BY 1
                ORDER BY score DESC NULLS LAST
                """
            ).fetchall()
            return [_normalize_coenti(r[0]) for r in rows if _normalize_coenti(r[0])]
        except duckdb.Error:
            continue
    return []


def run_groups_pipeline(
    db_path: str | Path,
    overrides_path: str | Path | None = None,
    cache_path: str | Path | None = None,
    audit_csv_path: str | Path | None = None,
    lista_empresas_path: str | Path | None = None,
    reference_date: str | None = None,
    enrich_cnpj: bool = True,
    max_api_lookups: int = 25,
    rate_limit_seconds: float = 0.35,
    timeout_seconds: float = 8.0,
    cnpj_fetcher: Callable[[str], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Execute the 3-layer economic groups engine, persist to DuckDB, and export audit CSV."""
    db_file = Path(db_path)
    overrides_file = Path(overrides_path) if overrides_path else DEFAULT_OVERRIDES_PATH
    cache_file = Path(cache_path) if cache_path else DEFAULT_CACHE_PATH
    audit_csv_file = Path(audit_csv_path) if audit_csv_path else DEFAULT_AUDIT_CSV_PATH
    lista_file = Path(lista_empresas_path) if lista_empresas_path else DEFAULT_LISTA_EMPRESAS_PATH

    generic_codes, generic_names, overrides = load_overrides_config(overrides_file)
    lista_empresas = load_lista_empresas_cnpj(lista_file)
    qsa_cache = _load_qsa_cache(cache_file)

    conn = duckdb.connect(str(db_file))
    try:
        ref_date = _parse_iso_date(reference_date) or _detect_latest_reference_date(conn)
        entities = _extract_entities_from_duckdb(conn, lista_empresas)
        priority_coentis = _identify_priority_coentis(conn)
        priority_rank = {coenti: idx for idx, coenti in enumerate(priority_coentis)}

        # Index active overrides by coenti and by cnpj
        override_by_coenti: dict[str, dict[str, Any]] = {}
        override_by_cnpj: dict[str, dict[str, Any]] = {}
        for ov in overrides:
            if not _is_effective(ref_date, ov.get("effective_from"), ov.get("effective_to")):
                continue
            ov_coenti = _normalize_coenti(ov.get("coenti"))
            ov_cnpj = _normalize_cnpj(ov.get("cnpj"))
            if ov_coenti:
                override_by_coenti[ov_coenti] = ov
            if ov_cnpj:
                override_by_cnpj[ov_cnpj] = ov

        # Determine which independent/unmapped entities with CNPJ should be enriched via BrasilAPI
        candidates_for_lookup: list[dict[str, str]] = []
        for ent in entities:
            cogrupo = ent["official_cogrupo"]
            nogrupo_norm = _normalize_ascii_upper(ent["official_nogrupo"])
            is_generic = (cogrupo in generic_codes) or (nogrupo_norm in generic_names)
            has_override = (
                ent["coenti"] in override_by_coenti
                or (ent["cnpj"] and ent["cnpj"] in override_by_cnpj)
            )
            if is_generic and not has_override and ent["cnpj"]:
                candidates_for_lookup.append(ent)

        candidates_for_lookup.sort(
            key=lambda e: (priority_rank.get(e["coenti"], 999999), e["coenti"])
        )

        api_calls_made = 0
        cache_dirty = False
        if enrich_cnpj and candidates_for_lookup:
            with httpx.Client(
                timeout=timeout_seconds,
                headers={"User-Agent": "InsuranceAnalytics-ETL/0.1 (+https://github.com)"},
            ) as http_client:
                for ent in candidates_for_lookup:
                    cnpj = ent["cnpj"]
                    if cnpj in qsa_cache:
                        continue
                    if api_calls_made >= max_api_lookups:
                        break
                    if api_calls_made > 0 and rate_limit_seconds > 0:
                        time.sleep(rate_limit_seconds)
                    if cnpj_fetcher is not None:
                        payload = cnpj_fetcher(cnpj)
                    else:
                        payload = fetch_cnpj_brasilapi(
                            cnpj,
                            timeout_seconds=timeout_seconds,
                            client=http_client,
                        )
                    api_calls_made += 1
                    if payload is not None:
                        qsa_cache[cnpj] = {
                            "fetched_at": datetime.now(UTC).isoformat(),
                            "razao_social": payload.get("razao_social"),
                            "qsa": payload.get("qsa", []),
                        }
                        cache_dirty = True

        if cache_dirty:
            _save_qsa_cache(cache_file, qsa_cache)

        updated_at = datetime.now(UTC).isoformat()
        resolved_rows: list[dict[str, Any]] = []
        counts_by_rule: dict[str, int] = {
            "susep_official": 0,
            "independent_split": 0,
            "cnpj_qsa_controller": 0,
            "manual_override": 0,
        }

        for ent in entities:
            coenti = ent["coenti"]
            entity_name = ent["entity_name"]
            cnpj = ent["cnpj"]
            official_cogrupo = ent["official_cogrupo"] or "99999"
            official_nogrupo = ent["official_nogrupo"] or "NAO INFORMADO"

            nogrupo_norm = _normalize_ascii_upper(official_nogrupo)
            is_generic = (official_cogrupo in generic_codes) or (nogrupo_norm in generic_names)

            # Layer 1: Official SUSEP or generic bucket split
            if is_generic:
                resolved_group_id = f"IND_{coenti}"
                resolved_group_name = entity_name
                source_rule = "independent_split"
                reason = (
                    f"Bucket generico SUSEP ({official_cogrupo} - {official_nogrupo}) "
                    "desmembrado em grupo individual por entidade."
                )
                evidence = f"SUSEP official_cogrupo={official_cogrupo}; coenti={coenti}"
                effective_from = None
                effective_to = None
            else:
                resolved_group_id = f"SUSEP_{official_cogrupo}"
                resolved_group_name = official_nogrupo
                source_rule = "susep_official"
                reason = "Mapeamento oficial de grupo economico publicado pela SUSEP/SES."
                evidence = (
                    f"Ses_grupos_economicos cogrupo={official_cogrupo} "
                    f"({official_nogrupo})"
                )
                effective_from = None
                effective_to = None

            # Layer 2: External CNPJ / QSA enrichment (for generic/independent entities)
            if is_generic and cnpj and cnpj in qsa_cache:
                controller = extract_qsa_controller(qsa_cache[cnpj])
                if controller is not None:
                    qsa_group_id, qsa_group_name, qsa_evidence = controller
                    resolved_group_id = qsa_group_id
                    resolved_group_name = qsa_group_name
                    source_rule = "cnpj_qsa_controller"
                    reason = (
                        "Grupo economico inferido automaticamente via QSA da Receita Federal "
                        "(BrasilAPI) a partir do controlador pessoa juridica."
                    )
                    evidence = f"CNPJ={cnpj}; {qsa_evidence}"

            # Layer 3: Versioned manual overrides (highest priority)
            ov = override_by_coenti.get(coenti) or (
                override_by_cnpj.get(cnpj) if cnpj else None
            )
            if ov is not None:
                resolved_group_id = _normalize_text(ov["resolved_group_id"])
                resolved_group_name = _normalize_text(ov["resolved_group_name"])
                source_rule = "manual_override"
                reason = _normalize_text(ov.get("reason")) or "Ajuste manual versionado."
                evidence = _normalize_text(ov.get("evidence")) or "config/group_overrides.yaml"
                effective_from = _normalize_text(ov.get("effective_from")) or None
                effective_to = _normalize_text(ov.get("effective_to")) or None

            counts_by_rule[source_rule] = counts_by_rule.get(source_rule, 0) + 1

            resolved_rows.append(
                {
                    "country_code": "BR",
                    "regulator": "SUSEP",
                    "coenti": coenti,
                    "entity_name": entity_name,
                    "cnpj": cnpj,
                    "official_cogrupo": official_cogrupo,
                    "official_nogrupo": official_nogrupo,
                    "as_reported_group_id": f"SUSEP_{official_cogrupo}",
                    "as_reported_group_name": official_nogrupo,
                    "resolved_group_id": resolved_group_id,
                    "resolved_group_name": resolved_group_name,
                    "source_rule": source_rule,
                    "reason": reason,
                    "evidence": evidence,
                    "effective_from": effective_from,
                    "effective_to": effective_to,
                    "updated_at": updated_at,
                }
            )

        # Persist dim_economic_groups and audit_economic_groups in DuckDB
        conn.execute("DROP TABLE IF EXISTS dim_economic_groups")
        conn.execute("DROP TABLE IF EXISTS audit_economic_groups")

        conn.execute(
            """
            CREATE TABLE dim_economic_groups (
                country_code VARCHAR,
                regulator VARCHAR,
                coenti VARCHAR,
                entity_name VARCHAR,
                cnpj VARCHAR,
                official_cogrupo VARCHAR,
                official_nogrupo VARCHAR,
                as_reported_group_id VARCHAR,
                as_reported_group_name VARCHAR,
                resolved_group_id VARCHAR,
                resolved_group_name VARCHAR,
                source_rule VARCHAR,
                reason VARCHAR,
                evidence VARCHAR,
                effective_from VARCHAR,
                effective_to VARCHAR,
                updated_at VARCHAR
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE audit_economic_groups (
                coenti VARCHAR,
                entity_name VARCHAR,
                cnpj VARCHAR,
                official_cogrupo VARCHAR,
                official_nogrupo VARCHAR,
                resolved_group_id VARCHAR,
                resolved_group_name VARCHAR,
                source_rule VARCHAR,
                reason VARCHAR,
                evidence VARCHAR,
                effective_from VARCHAR,
                effective_to VARCHAR,
                updated_at VARCHAR
            )
            """
        )

        if resolved_rows:
            conn.executemany(
                """
                INSERT INTO dim_economic_groups VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                [
                    (
                        r["country_code"],
                        r["regulator"],
                        r["coenti"],
                        r["entity_name"],
                        r["cnpj"],
                        r["official_cogrupo"],
                        r["official_nogrupo"],
                        r["as_reported_group_id"],
                        r["as_reported_group_name"],
                        r["resolved_group_id"],
                        r["resolved_group_name"],
                        r["source_rule"],
                        r["reason"],
                        r["evidence"],
                        r["effective_from"],
                        r["effective_to"],
                        r["updated_at"],
                    )
                    for r in resolved_rows
                ],
            )
            conn.executemany(
                """
                INSERT INTO audit_economic_groups VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                [tuple(r[col] for col in AUDIT_COLUMNS) for r in resolved_rows],
            )

        # Export CSV audit trail
        audit_csv_file.parent.mkdir(parents=True, exist_ok=True)
        with audit_csv_file.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=AUDIT_COLUMNS)
            writer.writeheader()
            for r in resolved_rows:
                writer.writerow({col: r[col] or "" for col in AUDIT_COLUMNS})

        distinct_as_reported = len({r["as_reported_group_id"] for r in resolved_rows})
        distinct_curated = len({r["resolved_group_id"] for r in resolved_rows})

        return {
            "reference_date": ref_date.isoformat(),
            "total_entities": len(resolved_rows),
            "distinct_groups_as_reported": distinct_as_reported,
            "distinct_groups_curated": distinct_curated,
            "counts_by_source_rule": counts_by_rule,
            "api_calls_made": api_calls_made,
            "qsa_cache_size": len(qsa_cache),
            "audit_csv_path": str(audit_csv_file),
        }
    finally:
        conn.close()
