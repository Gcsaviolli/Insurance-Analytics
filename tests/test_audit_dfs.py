import csv
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VALID_STATUSES = {"BATIDO", "DIFERENCA_EXPLICADA", "DIVERGENTE", "NAO_COMPARAVEL"}
VALID_SCOPES = {"global", "metric", "entity", "lob"}


def test_dfs_extracted_csv_schema_and_sources():
    path = REPO_ROOT / "audit" / "dfs_extracted.csv"
    assert path.exists(), "audit/dfs_extracted.csv must exist"
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    expected_cols = {
        "coenti",
        "entity_name",
        "database_anomes",
        "line_item",
        "value_brl",
        "page_ref",
        "source_file",
        "extraction_notes",
    }
    assert len(rows) >= 50, "Expected at least 50 extracted DF rows"
    assert set(rows[0].keys()) == expected_cols
    for r in rows:
        assert r["coenti"].strip()
        assert r["database_anomes"] in {"202512", "202606", "202412"}
        float(r["value_brl"])
        src = REPO_ROOT / r["source_file"]
        assert src.exists(), f"Missing source PDF: {r['source_file']}"


def test_reconciliacao_dfs_csv_and_json_consistency():
    csv_path = REPO_ROOT / "audit" / "reconciliacao_dfs.csv"
    json_path = REPO_ROOT / "exports" / "audit_dfs_reconciliation.json"
    assert csv_path.exists(), "audit/reconciliacao_dfs.csv must exist"
    assert json_path.exists(), "exports/audit_dfs_reconciliation.json must exist"

    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    expected_cols = {
        "coenti",
        "entity_name",
        "database_anomes",
        "warehouse_source",
        "line_item",
        "df_value",
        "warehouse_value",
        "diff_abs",
        "diff_pct",
        "status",
        "explanation",
    }
    assert len(rows) >= 60
    assert set(rows[0].keys()) == expected_cols

    counts = {s: 0 for s in VALID_STATUSES}
    for r in rows:
        status = r["status"]
        assert status in VALID_STATUSES, f"Invalid status: {status}"
        counts[status] += 1
        float(r["df_value"])
        float(r["warehouse_value"])
        float(r["diff_abs"])
        float(r["diff_pct"])
        if status != "BATIDO":
            assert r["explanation"].strip(), (
                f"Non-BATIDO row missing explanation: {r['coenti']} {r['line_item']}"
            )
        assert "\u2014" not in r["explanation"]
        assert ";" not in r["explanation"]

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["status_counts"] == counts
    assert payload["applicable_months"] == [6, 12]
    assert payload.get("non_audit_months_policy", "").strip()
    assert "\u2014" not in payload["non_audit_months_policy"]
    assert ";" not in payload["non_audit_months_policy"]
    assert "latam intelligence" not in json_path.read_text(encoding="utf-8").lower()
    assert len(payload["reconciliation_rows"]) == len(rows)
    assert len(payload["ses_vs_df_bridge"]) >= 5
    assert payload["sample_summary"]["entities_with_official_dfs_downloaded"] >= 5


def test_explanatory_notes_markdown_and_json():
    md_path = REPO_ROOT / "docs_susep" / "NOTAS_EXPLICATIVAS.md"
    json_path = REPO_ROOT / "exports" / "notas_explicativas.json"
    assert md_path.exists(), "docs_susep/NOTAS_EXPLICATIVAS.md must exist"
    assert json_path.exists(), "exports/notas_explicativas.json must exist"

    md_text = md_path.read_text(encoding="utf-8")
    assert len(md_text) > 1000
    assert "\u2014" not in md_text, "NOTAS_EXPLICATIVAS.md must not contain em-dashes"
    assert ";" not in md_text, "NOTAS_EXPLICATIVAS.md must not contain semicolons"
    assert "latam intelligence" not in md_text.lower()

    notes = json.loads(json_path.read_text(encoding="utf-8"))
    assert isinstance(notes, list) and len(notes) >= 18
    required_keys = {"id", "title", "scope", "target", "body", "source"}
    ids = set()
    by_id = {}
    for note in notes:
        assert set(note.keys()) == required_keys
        assert note["id"] not in ids
        ids.add(note["id"])
        by_id[note["id"]] = note
        assert note["scope"] in VALID_SCOPES
        assert note["title"].strip() and note["body"].strip() and note["source"].strip()
        assert "\u2014" not in note["title"] and "\u2014" not in note["body"]
        assert ";" not in note["title"] and ";" not in note["body"]
        assert "latam intelligence" not in (note["title"] + " " + note["body"]).lower()

    for required_id in (
        "global_monthly_vs_df_validations",
        "metric_dre_ladder_vs_contribution_margin",
        "metric_gross_vs_net_reinsurance",
        "metric_entity_roi_and_reinsurance_bridge",
    ):
        assert required_id in by_id, f"Missing required note: {required_id}"

    reins_note = by_id["metric_gross_vs_net_reinsurance"]
    assert reins_note["scope"] == "metric"
    assert reins_note["target"] == "reinsurance_basis"
    for token in ("12009", "12032", "12045", "12181", "12216", "12231", "12031", "12478"):
        assert token in reins_note["body"], f"Missing FIP code {token} in reinsurance note"

    roi_note = by_id["metric_entity_roi_and_reinsurance_bridge"]
    assert roi_note["scope"] == "metric"
    assert "avg_equity" in roi_note["body"]
    assert "gross_contribution_margin" in roi_note["body"]
    assert "net_contribution_margin" in roi_note["body"]


def test_ranking_vs_published_dfs_covers_at_least_20_insurers():
    json_path = REPO_ROOT / "exports" / "audit_dfs_ranking.json"
    csv_path = REPO_ROOT / "audit" / "conferencia_dfs_ranking.csv"
    assert json_path.exists() and csv_path.exists()
    payload = json.loads(json_path.read_text(encoding="utf-8"))

    assert payload["entities_checked"] >= 20, (
        "Pelo menos 20 empresas do ranking conferidas com a DF"
    )
    assert payload["status_counts"]["DIVERGENTE"] == 0
    assert payload["source_portal"].startswith("https://www2.susep.gov.br/")

    checked = [e for e in payload["entities"] if e["status"] == "CONFERIDA"]
    assert len(checked) == payload["entities_checked"]
    for e in checked:
        assert e["source_url"].startswith("https://www2.susep.gov.br/download/comoc/")
        assert len(e.get("sha256", "")) == 64

    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(payload["rows"])
    premium = [
        r
        for r in rows
        if r["line_item"] == "premios_emitidos" and r["coenti"] in {e["coenti"] for e in checked}
    ]
    assert premium and all(r["status"] == "BATIDO" for r in premium), (
        "Prêmio emitido do ranking deve bater com a DF"
    )
    for r in rows:
        assert "—" not in r["explanation"] and ";" not in r["explanation"]
