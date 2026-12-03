"""Tests for the public (static) version of the dashboard."""

from __future__ import annotations

from etl.static_site import choose_periods, find_private_text, prior_period, static_key


def test_static_key_matches_frontend_rule() -> None:
    # Same rule as keyFor() in dashboard/static/static-api.js
    assert static_key("/api/meta") == "meta/index.json.gz"
    assert (
        static_key("/api/overview?period=2025-12&year=2025&basis=gross&group_mode=curated&lob_group=09")
        == "overview/basis-gross__group_mode-curated__lob_group-09__period-2025-12.json.gz"
    )
    # empty values are dropped and parameter order does not matter
    assert static_key("/api/entity?basis=net&period=2026-09&coenti=05886&year=2026&lob_group=") == static_key(
        "/api/entity?coenti=05886&period=2026-09&basis=net"
    )
    # without a period, the year is part of the name
    assert static_key("/api/validations?year=2025") == "validations/year-2025.json.gz"


def test_choose_periods_latest_june_and_decembers() -> None:
    refs = [{"period_id": p} for p in ["2026-09", "2026-08", "2026-06", "2025-12", "2025-06", "2024-12", "2023-12"]]
    assert choose_periods(refs, decembers=2) == ["2026-09", "2026-06", "2025-12", "2024-12"]
    assert prior_period("2026-09") == "2025-09"


def test_privacy_scan_catches_personal_text() -> None:
    assert find_private_text("Contato: alguem@exemplo.com") == ["e-mail"]
    assert "caminho do computador" in find_private_text(r"C:\Users\fulano\pasta")
    assert find_private_text("ZURICH MINAS BRASIL SEGUROS S.A. · prêmio R$ 1,2 bi") == []
