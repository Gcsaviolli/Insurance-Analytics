"""Period basis ("janela") shared by every segment of the dashboard API.

The reference month picks the end of the window. The window picks how many months of
flows are summed up to it:

- ``ytd`` (Acumulado no ano, default): January to the reference month.
- ``month`` (Mês): the reference month only.
- ``12m`` (Últimos 12 meses): the twelve months ending at the reference month.

Rules used by every segment:
- Flows (premiums, claims, contributions, surrenders, cessions, DRE lines) are summed over
  the window. Stocks (provisions, equity, assets, participants) stay at the reference month.
- The comparison is the same window one year earlier.
- Ratios are recomputed from the windowed sums.
- Sources that are cumulative within the year (DRE, Quadro 23) are turned into a window by
  combining YTD values, see :func:`ytd_combination`.

Use :func:`window_spec` to get the ranges and labels for a resolved period, and
:func:`window_payload` to add the standard fields to an API answer.
"""

from __future__ import annotations

from typing import Any

WINDOWS: tuple[str, ...] = ("month", "ytd", "12m")
DEFAULT_WINDOW = "ytd"

MONTH_ABBR_PT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
MONTH_ABBR_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MONTH_NAME_PT = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)
MONTH_NAME_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

_ALIASES = {
    "": "ytd",
    "ytd": "ytd",
    "acumulado": "ytd",
    "month": "month",
    "mes": "month",
    "mês": "month",
    "m": "month",
    "12m": "12m",
    "ltm": "12m",
    "ttm": "12m",
    "12": "12m",
}


def normalize_window(raw: str | None) -> str:
    """Return one of ``month``, ``ytd`` or ``12m``. Raises ValueError for unknown values."""
    key = (raw or "").strip().lower()
    if key not in _ALIASES:
        raise ValueError(f"Invalid window: {raw!r} (use month, ytd or 12m)")
    return _ALIASES[key]


def shift_months(anomes: int, n: int) -> int:
    """``anomes`` (YYYYMM) moved ``n`` months back (negative ``n`` moves forward)."""
    y, m = divmod(int(anomes), 100)
    total = y * 12 + (m - 1) - n
    return (total // 12) * 100 + (total % 12) + 1


def anomes_to_period_id(anomes: int) -> str:
    return f"{int(anomes) // 100:04d}-{int(anomes) % 100:02d}"


def window_range(year: int, month: int, window: str) -> tuple[int, int]:
    """(start, end) anomes of the window ending at year/month."""
    end = int(year) * 100 + int(month)
    if window == "month":
        return end, end
    if window == "12m":
        return shift_months(end, 11), end
    return int(year) * 100 + 1, end


def window_months(month: int, window: str) -> int:
    if window == "month":
        return 1
    if window == "12m":
        return 12
    return int(month)


def window_label(year: int, month: int, window: str, lang: str = "pt") -> str:
    """Human label, for example "Acumulado no ano até set/2026" or "12 months through Sep 2026"."""
    i = int(month) - 1
    if lang == "en":
        short = f"{MONTH_ABBR_EN[i]} {year}"
        if window == "month":
            return f"{MONTH_NAME_EN[i]} {year}"
        if window == "12m":
            return f"12 months through {short}"
        return f"Year to date through {short}"
    short = f"{MONTH_ABBR_PT[i]}/{year}"
    if window == "month":
        return f"{MONTH_NAME_PT[i]} de {year}"
    if window == "12m":
        return f"12 meses até {short}"
    return f"Acumulado no ano até {short}"


def ytd_combination(year: int, month: int, window: str) -> list[tuple[str, float]]:
    """How to build a window from year-to-date figures: list of (period_id, sign).

    - ytd: YTD(ref).
    - month: YTD(ref) - YTD(previous month). January: YTD(ref).
    - 12m: YTD(ref) + YTD(December of the year before) - YTD(same month a year before).
      December: YTD(ref).
    """
    y, m = int(year), int(month)
    ref = f"{y:04d}-{m:02d}"
    if window == "month" and m > 1:
        return [(ref, 1.0), (f"{y:04d}-{m - 1:02d}", -1.0)]
    if window == "12m" and m < 12:
        return [(ref, 1.0), (f"{y - 1:04d}-12", 1.0), (f"{y - 1:04d}-{m:02d}", -1.0)]
    return [(ref, 1.0)]


def opening_period_id(year: int, month: int, window: str) -> str:
    """Period whose closing stock opens the window (average equity, reserve bridges)."""
    start, _ = window_range(year, month, window)
    return anomes_to_period_id(shift_months(start, 1))


def annualization_factor(month: int, window: str) -> float:
    return 12.0 / float(window_months(month, window))


def window_spec(period: dict[str, Any], window: str | None = None) -> dict[str, Any]:
    """Everything a segment needs for one resolved period (``period_id``, ``year``, ``ref_month``)."""
    win = normalize_window(window)
    year = int(period["year"])
    month = int(str(period["ref_month"]))
    start, end = window_range(year, month, win)
    pstart, pend = window_range(year - 1, month, win)
    return {
        "window": win,
        "year": year,
        "month": month,
        "period_id": f"{year:04d}-{month:02d}",
        "prior_period_id": f"{year - 1:04d}-{month:02d}",
        "start_anomes": start,
        "end_anomes": end,
        "prior_start_anomes": pstart,
        "prior_end_anomes": pend,
        "ref_anomes": end,
        "months": window_months(month, win),
        "annualization_factor": annualization_factor(month, win),
        # 12m ending in December is the calendar year, the same as YTD.
        "same_as_ytd": win == "ytd" or (win == "12m" and month == 12),
        "opening_anomes": shift_months(start, 1),
        "label": window_label(year, month, win, "pt"),
        "label_en": window_label(year, month, win, "en"),
        "prior_label": window_label(year - 1, month, win, "pt"),
        "prior_label_en": window_label(year - 1, month, win, "en"),
    }


def window_payload(spec: dict[str, Any]) -> dict[str, Any]:
    """Standard fields every windowed API answer carries."""
    return {
        "window": spec["window"],
        "window_label": spec["label"],
        "window_label_en": spec["label_en"],
        "window_prior_label": spec["prior_label"],
        "window_prior_label_en": spec["prior_label_en"],
        "window_range": {
            "start_anomes": spec["start_anomes"],
            "end_anomes": spec["end_anomes"],
            "prior_start_anomes": spec["prior_start_anomes"],
            "prior_end_anomes": spec["prior_end_anomes"],
            "months": spec["months"],
        },
    }
