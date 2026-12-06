"""Camada final de validação contra a SUSEP (Painel de Inteligência e Boletim)."""

from __future__ import annotations

import pytest

from dashboard import susep_gate
from etl.config import DUCKDB_PATH

MONTHS = [f"2025-{m:02d}" for m in range(1, 13)] + [f"2026-{m:02d}" for m in range(1, 10)]


def test_reference_covers_every_month_of_2025_and_2026() -> None:
    refs = susep_gate.reference_periods()
    for seg in ("seguros", "previdencia", "mercado"):
        missing = [m for m in MONTHS if m not in refs[seg]]
        assert not missing, f"{seg}: faltam {missing}"
    assert refs["resseguro"], "Boletim SUSEP de resseguro sem nenhuma competência"


def test_block_counts_definition_differences_as_neutral() -> None:
    rows = [
        {"status": "ok"},
        {"status": "definicao_diferente"},
        {"status": "fora_da_base"},
    ]
    b = susep_gate._block("previdencia", "2026-09", rows)
    assert (b["checked"], b["ok"], b["neutral"], b["all_ok"]) == (1, 1, 2, True)
    bad = susep_gate._block("seguros", "2026-09", [{"status": "ok"}, {"status": "divergente"}])
    assert bad["all_ok"] is False


def test_format_gate_lists_divergences() -> None:
    result = {
        "blocks": [
            susep_gate._block(
                "seguros",
                "2026-01",
                [{"status": "divergente", "group": "Prêmio", "item": "Danos", "diff_pct": 1.2}],
            )
        ],
        "ok": 0,
        "checked": 1,
        "months_with_reference": ["2026-01"],
        "months_without_reference": [],
    }
    text = susep_gate.format_gate(result)
    assert "[DIV] 2026-01 Seguros" in text and "Prêmio / Danos" in text


@pytest.mark.skipif(not DUCKDB_PATH.exists(), reason="base DuckDB real não está nesta máquina")
def test_real_warehouse_matches_susep_every_month() -> None:
    from dashboard.server import ReadOnlyWarehouse

    wh = ReadOnlyWarehouse(db_path=DUCKDB_PATH)
    try:
        result = susep_gate.run_susep_gate(wh)
    finally:
        wh.close()
    failing = [
        (b["period_id"], b["segment"]) for b in result["blocks"] if not b["all_ok"]
    ]
    assert not failing, susep_gate.format_gate(result)
    assert result["checked"] > 400
