"""Public version of the dashboard: a static site that runs without the Python server.

The full version (``insurance-analytics serve``) answers every question live from the
DuckDB warehouse. A public page, such as GitHub Pages, has no server behind it. This
module queries the read-only warehouse in parallel and saves every answer the public page
needs as a small gzip-compressed JSON file. The page then reads those files instead of /api.

What the public version keeps and what stays only in the full local version:
    * competences: all available months of 2026, all 12 months of 2025, and the last
      5 annual Decembers before 2025 (plus prior-year months for Summary comparisons)
    * gross and net basis, Danos (P&C) and Pessoas (Life) aggregates across all 3 windows,
      every macro line of business in YTD, curated and SUSEP groups
    * every company card across all 3 windows in 2025 and 2026 (YTD on earlier Decembers),
      including head-to-head between any two companies
    * left out of public build: validations, audits, explanatory notes, and the granular
      140-line (coramo) filter.

Usage:
    insurance-analytics site                 # build into site_publico/
    insurance-analytics site --dezembros 3   # fewer Decembers before 2025
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
import gzip
import json
import re
import shutil
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from etl.config import DUCKDB_PATH, PROJECT_ROOT

STATIC_DIR = PROJECT_ROOT / "dashboard" / "static"
LOCAL_SETTINGS_PATH = PROJECT_ROOT / "config" / "local.json"

# Text that must never reach a public page (see project rules).
PRIVACY_PATTERNS: dict[str, re.Pattern[str]] = {
    "e-mail": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(?:com|br|org|net|io)\b"),
    "caminho do computador": re.compile(r"[A-Za-z]:[\\/]+(?:Users|Dev|DoryRuntime)", re.IGNORECASE),
    "pasta OneDrive": re.compile(r"OneDrive", re.IGNORECASE),
    "nome de usuário local": re.compile(r"\bgabri\b", re.IGNORECASE),  # GitHub handle is public on purpose
}


def default_site_dir() -> Path:
    """`config/local.json` may set {"site_dir": "..."}; default is site_publico/."""
    try:
        data = json.loads(LOCAL_SETTINGS_PATH.read_text(encoding="utf-8"))
        custom = data.get("site_dir")
        if custom:
            return Path(custom)
    except (OSError, ValueError, AttributeError):
        pass
    return PROJECT_ROOT / "site_publico"


def _local_setting(key: str) -> str:
    try:
        data = json.loads(LOCAL_SETTINGS_PATH.read_text(encoding="utf-8"))
        return str(data.get(key) or "")
    except (OSError, ValueError, AttributeError):
        return ""


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(value))


def static_key(path: str) -> str:
    """File name for an /api request. Must match `keyFor` in dashboard/static/static-api.js."""
    parsed = urllib.parse.urlsplit(path)
    endpoint = re.sub(r"^/api/", "", parsed.path).rstrip("/")
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    has_period = any(k == "period" and v for k, v in pairs)
    kept = [(k, v) for k, v in pairs if v != "" and not (k == "year" and has_period)]
    kept.sort(key=lambda kv: kv[0])
    name = "__".join(f"{_safe(k)}-{_safe(v)}" for k, v in kept) if kept else "index"
    return f"{_safe(endpoint)}/{name}.json.gz"


def choose_periods(reference_periods: list[dict[str, Any]], decembers: int = 5) -> list[str]:
    """All months of 2026 and 2025, plus the last `decembers` annual Decembers before 2025, newest first."""
    ids = sorted({str(p["period_id"]) for p in reference_periods if p.get("period_id")}, reverse=True)
    chosen: list[str] = []

    def add(pid: str | None) -> None:
        if pid and pid not in chosen:
            chosen.append(pid)

    for pid in ids:
        if pid.startswith("2026-") or pid.startswith("2025-"):
            add(pid)
    prior_decs = [pid for pid in ids if pid.endswith("-12") and pid < "2025-01"]
    for pid in prior_decs[: max(0, decembers)]:
        add(pid)
    return sorted(chosen, reverse=True)


def prior_period(pid: str) -> str:
    return f"{int(pid[:4]) - 1}{pid[4:]}"


def find_private_text(text: str) -> list[str]:
    return [label for label, pat in PRIVACY_PATTERNS.items() if pat.search(text)]


@dataclass
class BuildReport:
    output_dir: Path
    periods: list[str]
    files: int = 0
    raw_bytes: int = 0
    gz_bytes: int = 0
    missing: list[str] = field(default_factory=list)
    seconds: float = 0.0


MAX_BUILD_WORKERS = 12
AGGREGATE_LOB_GROUPS = ("DANOS", "PESSOAS")
# Janelas além do acumulado no ano (o acumulado é o padrão e não entra no nome do arquivo)
EXTRA_WINDOWS = ("month", "12m")
REGION_SEGMENTS = ("mercado", "danos", "pessoas", "vgbl", "previdencia", "capitalizacao")


class _Fetcher:
    """Queries ReadOnlyWarehouse directly in-process across a worker pool and writes .json.gz files."""

    def __init__(self, data_dir: Path, db_path: Path, max_workers: int = MAX_BUILD_WORKERS) -> None:
        import sys

        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))
        from dashboard.market import get_market
        from dashboard.regions import get_regions
        from dashboard.segments import get_pension, get_reinsurance
        from dashboard.server import (
            ReadOnlyWarehouse,
            _normalize_basis,
            _normalize_coenti,
            sanitize_for_json,
        )
        from dashboard.windows import normalize_window

        self.data_dir = data_dir
        for sub in ("meta", "overview", "pension", "reinsurance", "market", "regions", "entity"):
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)
        self.warehouse = ReadOnlyWarehouse(db_path=db_path)
        self._get_market = get_market
        self._get_regions = get_regions
        self._get_pension = get_pension
        self._get_reinsurance = get_reinsurance
        self._normalize_basis = _normalize_basis
        self._normalize_coenti = _normalize_coenti
        self._normalize_window = normalize_window
        self._sanitize = sanitize_for_json
        self._lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=max_workers)
        self.files = 0
        self.raw_bytes = 0
        self.gz_bytes = 0
        self.problems: list[str] = []

    def close(self) -> None:
        self.pool.shutdown(wait=True)
        self.warehouse.close()

    def get_json(self, path: str) -> Any:
        parsed = urllib.parse.urlparse(path)
        ep = parsed.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)

        def _param(name: str, default: str = "") -> str:
            vals = qs.get(name)
            return vals[0].strip() if vals else default

        def _opt_int(name: str) -> int | None:
            raw = _param(name, "")
            return int(raw) if raw else None

        if ep == "/api/meta":
            payload = self.warehouse.get_meta()
        elif ep == "/api/overview":
            payload = self.warehouse.get_overview(
                period=_param("period", ""),
                year=_opt_int("year"),
                group_mode=_param("group_mode", "curated"),
                lob_group=_param("lob_group", ""),
                coramo=_param("coramo", ""),
                basis=self._normalize_basis(_param("basis", "gross")),
                window=self._normalize_window(_param("window", "ytd")),
            )
        elif ep in ("/api/pension", "/api/reinsurance"):
            gm = "as_reported" if _param("group_mode", "curated") == "as_reported" else "curated"
            win = self._normalize_window(_param("window", "ytd"))
            fn = self._get_pension if ep == "/api/pension" else self._get_reinsurance
            payload = fn(
                self.warehouse,
                period=_param("period", ""),
                year=_opt_int("year"),
                group_mode=gm,
                window=win,
            )
        elif ep == "/api/market":
            gm = "as_reported" if _param("group_mode", "curated") == "as_reported" else "curated"
            win = self._normalize_window(_param("window", "ytd"))
            payload = self._get_market(
                self.warehouse,
                period=_param("period", ""),
                year=_opt_int("year"),
                group_mode=gm,
                window=win,
            )
        elif ep == "/api/regions":
            seg = _param("segment", "mercado") or "mercado"
            win = self._normalize_window(_param("window", "ytd"))
            payload = self._get_regions(
                self.warehouse,
                period=_param("period", ""),
                segment=seg,
                window=win,
            )
        elif ep == "/api/entity":
            norm_key = self._normalize_coenti(_param("coenti", ""))
            norm_cmp = self._normalize_coenti(_param("compare_coenti", ""))
            payload = self.warehouse.get_entity(
                coenti=norm_key,
                compare_coenti=norm_cmp,
                period=_param("period", ""),
                year=_opt_int("year"),
                basis=self._normalize_basis(_param("basis", "gross")),
                window=self._normalize_window(_param("window", "ytd")),
            )
            if payload is None:
                raise LookupError(f"Entity not found: {norm_key!r}")
        else:
            raise ValueError(f"Unsupported public endpoint: {ep}")
        return self._sanitize(payload)

    def save(self, path: str, payload: Any | None = None) -> Any:
        if payload is None:
            payload = self.get_json(path)
        else:
            payload = self._sanitize(payload)
        raw_text = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        found = find_private_text(raw_text)
        raw = raw_text.encode("utf-8")
        packed = gzip.compress(raw, compresslevel=6, mtime=0)
        target = self.data_dir / static_key(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(packed)
        with self._lock:
            if found:
                self.problems.append(f"{path}: {', '.join(found)}")
            self.files += 1
            self.raw_bytes += len(raw)
            self.gz_bytes += len(packed)
        return payload

    def submit_save(self, path: str, label: str, missing: list[str]) -> Future[Any]:
        def _job() -> Any:
            try:
                return self.save(path)
            except LookupError:
                # Companhia que aparece no ranking de outra janela (por exemplo, nos últimos
                # 12 meses) mas não tem movimento nesta: não há o que salvar, e o ranking
                # desta janela também não a mostra.
                return None
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    missing.append(f"{label}: {exc}")
                return None

        return self.pool.submit(_job)


def _overview_path(period: str, basis: str, group_mode: str, lob_group: str = "", window: str = "") -> str:
    q = {"period": period, "year": period[:4], "basis": basis, "group_mode": group_mode}
    if lob_group:
        q["lob_group"] = lob_group
    if window and window != "ytd":
        q["window"] = window
    return "/api/overview?" + urllib.parse.urlencode(q)


def _write_index(static_src: Path, site_dir: Path, periods: list[str], generated_at: str) -> None:
    html = (static_src / "index.html").read_text(encoding="utf-8")
    # GitHub Pages serves the site under /<repository>/, so paths must be relative.
    html = html.replace('"/static/', '"static/')
    config = json.dumps(
        {
            "base": "data/",
            "periods": periods,
            "generated_at": generated_at,
            # Optional link to the code, set in config/local.json as {"repo_url": "https://..."}
            "repo_url": _local_setting("repo_url"),
        }
    )
    inject = f"    <script>window.IA_STATIC = {config};</script>\n"
    html = html.replace("</head>", inject + "  </head>", 1)
    (site_dir / "index.html").write_text(html, encoding="utf-8")


def _copy_pages(site_dir: Path, periods: list[str], generated_at: str) -> list[str]:
    """Copy dashboard/static and write index.html. Returns privacy problems found in them."""
    static_out = site_dir / "static"
    if static_out.exists():
        shutil.rmtree(static_out)
    shutil.copytree(STATIC_DIR, static_out, ignore=shutil.ignore_patterns("index.html"))
    _write_index(STATIC_DIR, site_dir, periods, generated_at)
    (site_dir / ".nojekyll").write_text("", encoding="utf-8")  # GitHub Pages: serve files as they are
    page_text = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in [site_dir / "index.html", *static_out.rglob("*")]
        if p.is_file() and p.suffix in {".html", ".js", ".css"}
    )
    return [f"arquivos da página: {label}" for label in find_private_text(page_text)]


def refresh_pages(site_dir: Path | None = None) -> Path:
    """Update only the page files (layout, buttons, styles), keeping the saved numbers."""
    site = Path(site_dir) if site_dir else default_site_dir()
    build = json.loads((site / "build.json").read_text(encoding="utf-8"))
    problems = _copy_pages(site, list(build["periods"]), str(build["generated_at"]))
    if problems:
        raise RuntimeError("Texto pessoal encontrado:\n  " + "\n  ".join(problems))
    return site


def build_public_site(
    output_dir: Path | None = None,
    db_path: Path = DUCKDB_PATH,
    decembers: int = 5,
    periods: Iterable[str] | None = None,
    include_entities: bool = True,
    log: Callable[[str], None] = print,
) -> BuildReport:
    """Build the static public site and return a summary. Raises if private text is found."""
    t0 = time.time()
    site_dir = Path(output_dir) if output_dir else default_site_dir()
    data_dir = site_dir / "data"
    if data_dir.exists():
        shutil.rmtree(data_dir)  # generated content only, rebuilt from scratch every time
    data_dir.mkdir(parents=True, exist_ok=True)

    fetch = _Fetcher(data_dir, Path(db_path))
    try:
        meta = fetch.get_json("/api/meta")
        refs: list[dict[str, Any]] = meta.get("reference_periods") or []
        known = {str(p["period_id"]) for p in refs}
        public = sorted(
            (p for p in (list(periods) if periods else choose_periods(refs, decembers)) if p in known),
            reverse=True,
        )
        if not public:
            raise ValueError("Nenhuma competência válida para a versão pública.")
        priors = [prior_period(p) for p in public if prior_period(p) in known and prior_period(p) not in public]
        macros = [str(m.get("code") or m.get("lob_group_code") or "") for m in meta.get("macro_lobs") or []]
        macros = [m for m in macros if m and m not in AGGREGATE_LOB_GROUPS]
        ytd_lobs = ["", *AGGREGATE_LOB_GROUPS, *macros]
        extra_win_lobs = ["", *AGGREGATE_LOB_GROUPS]
        log(f"[site] competências públicas ({len(public)}): {', '.join(public)}")
        log(f"[site] comparações do ano anterior: {', '.join(priors) or 'nenhuma'}")

        # meta: only the public competences appear in the selector
        meta_public = dict(meta)
        meta_public["reference_periods"] = [p for p in refs if str(p["period_id"]) in public]
        meta_public["default_period"] = public[0]
        meta_public["public_build"] = {"periods": public, "priors": priors}
        fetch.save("/api/meta", meta_public)

        missing: list[str] = []

        def submit_overviews(pid: str) -> tuple[list[Future[Any]], list[Future[Any]]]:
            """Submit all overview cuts (YTD + month/12m Danos/Pessoas) and return (root_futs, all_futs)."""
            root_futs: list[Future[Any]] = []
            all_futs: list[Future[Any]] = []
            entity_wins = ("", *EXTRA_WINDOWS) if pid[:4] in ("2025", "2026") else ("",)
            for basis in ("gross", "net"):
                for mode in ("curated", "as_reported"):
                    for lob in ytd_lobs:
                        fut = fetch.submit_save(
                            _overview_path(pid, basis, mode, lob),
                            f"overview {pid} {basis} {mode} {lob or 'total'}",
                            missing,
                        )
                        all_futs.append(fut)
                        if basis == "gross" and mode == "curated" and not lob:
                            root_futs.append(fut)
            for win in EXTRA_WINDOWS:
                for basis in ("gross", "net"):
                    for mode in ("curated", "as_reported"):
                        for lob in extra_win_lobs:
                            fut = fetch.submit_save(
                                _overview_path(pid, basis, mode, lob, win),
                                f"overview {pid} {basis} {mode} {lob or 'total'} {win}",
                                missing,
                            )
                            all_futs.append(fut)
                            if win in entity_wins and basis == "gross" and mode == "curated" and not lob:
                                root_futs.append(fut)
            return root_futs, all_futs

        for n, pid in enumerate(public, start=1):
            t_p = time.time()
            root_futs, period_futs = submit_overviews(pid)

            # Segmentos Previdência, Resseguro e Mercado Geral, por agrupamento e janela
            for seg_ep in ("pension", "reinsurance", "market"):
                for mode in ("curated", "as_reported"):
                    for win in ("", *EXTRA_WINDOWS):
                        suffix = f"&window={win}" if win else ""
                        period_futs.append(
                            fetch.submit_save(
                                f"/api/{seg_ep}?group_mode={mode}&period={pid}{suffix}",
                                f"{seg_ep} {pid} {mode} {win or 'ytd'}",
                                missing,
                            )
                        )

            # Regiões por UF: um arquivo por segmento e janela
            for region in REGION_SEGMENTS:
                for win in ("", *EXTRA_WINDOWS):
                    suffix = f"&window={win}" if win else ""
                    period_futs.append(
                        fetch.submit_save(
                            f"/api/regions?period={pid}&segment={region}{suffix}",
                            f"regions {pid} {region} {win or 'ytd'}",
                            missing,
                        )
                    )

            coentis: list[str] = []
            seen_coentis: set[str] = set()
            for rf in root_futs:
                ov = rf.result()
                if isinstance(ov, dict):
                    for e in ov.get("ranking_entities") or []:
                        c = str(e.get("coenti") or "")
                        if c and c not in seen_coentis:
                            seen_coentis.add(c)
                            coentis.append(c)

            if include_entities:
                # Companhias: todas as 3 janelas em 2025 e 2026, acumulado no ano nos dezembros anteriores
                windows = ("", *EXTRA_WINDOWS) if pid[:4] in ("2025", "2026") else ("",)
                for basis in ("gross", "net"):
                    for coenti in coentis:
                        for win in windows:
                            path = f"/api/entity?coenti={coenti}&year={pid[:4]}&period={pid}&basis={basis}"
                            if win:
                                path += f"&window={win}"
                            period_futs.append(
                                fetch.submit_save(
                                    path,
                                    f"entity {pid} {basis} {coenti} {win or 'ytd'}",
                                    missing,
                                )
                            )

            for fut in period_futs:
                fut.result()
            log(f"[site] {n}/{len(public)} {pid}: {len(coentis)} companhias, {time.time() - t_p:.1f}s")

        for pid in priors:  # only for the "same month last year" columns of Summary
            _, prior_futs = submit_overviews(pid)
            for fut in prior_futs:
                fut.result()
    finally:
        fetch.close()

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    fetch.problems.extend(_copy_pages(site_dir, public, generated_at))

    if fetch.problems:
        listing = "\n  ".join(fetch.problems[:20])
        raise RuntimeError(
            "Texto pessoal encontrado. Nada deve ser publicado até corrigir:\n  " + listing
        )

    report = BuildReport(
        output_dir=site_dir,
        periods=public,
        files=fetch.files,
        raw_bytes=fetch.raw_bytes,
        gz_bytes=fetch.gz_bytes,
        missing=missing,
        seconds=time.time() - t0,
    )
    (site_dir / "build.json").write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "periods": public,
                "priors": priors,
                "files": report.files,
                "data_mb": round(report.gz_bytes / 1e6, 1),
                "missing": missing,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return report


def publish_site(site_dir: Path | None = None, remote: str = "origin", branch: str = "gh-pages",
                 log: Callable[[str], None] = print) -> None:
    """Send site_publico/ to the `gh-pages` branch of the project's GitHub repository.

    The branch is replaced on every run (one commit only), so the repository does not grow
    by 80 MB each month. The code on `main` is not touched.
    """
    import subprocess

    site = Path(site_dir) if site_dir else default_site_dir()
    if not (site / "index.html").exists() or not (site / "data" / "meta" / "index.json.gz").exists():
        raise FileNotFoundError(f"Site não encontrado em {site}. Rode antes: insurance-analytics site")

    def git(*args: str, cwd: Path) -> str:
        out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
        if out.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} falhou: {out.stderr.strip() or out.stdout.strip()}")
        return out.stdout.strip()

    url = git("remote", "get-url", remote, cwd=PROJECT_ROOT)
    name = git("config", "user.name", cwd=PROJECT_ROOT)
    email = git("config", "user.email", cwd=PROJECT_ROOT)
    stamp = json.loads((site / "build.json").read_text(encoding="utf-8")).get("generated_at", "")

    git_dir = site / ".git"
    if git_dir.exists():
        _remove_tree(git_dir)
    git("init", "-q", "-b", branch, cwd=site)
    git("config", "user.name", name, cwd=site)
    git("config", "user.email", email, cwd=site)
    git("config", "core.autocrlf", "false", cwd=site)
    git("add", "-A", cwd=site)
    git("commit", "-q", "-m", f"Painel público atualizado em {stamp}", cwd=site)
    log(f"[site] enviando para {url} ({branch})...")
    git("push", "--force", url, f"{branch}:{branch}", cwd=site)
    _remove_tree(git_dir)
    log("[site] enviado. O GitHub Pages leva 1 a 2 minutos para atualizar.")


def _remove_tree(path: Path) -> None:
    """Delete a folder created by this module. Git marks its objects read-only on Windows."""
    import os
    import stat

    def unlock(func: Callable[..., Any], target: str, _exc: Any) -> None:
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if path.exists():
        shutil.rmtree(path, onexc=unlock)
