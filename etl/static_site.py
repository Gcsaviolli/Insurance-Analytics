"""Public version of the dashboard: a static site that runs without the Python server.

The full version (``insurance-analytics serve``) answers every question live from the
DuckDB warehouse. A public page, such as GitHub Pages, has no server behind it. This
module asks the real server, once, for every answer the public page will need and saves
each one as a small compressed file. The page then reads those files instead of /api.

What the public version keeps and what it leaves out (to stay small):
    * competences: the latest month, the latest June and the last few Decembers
      (the same months of the year before are saved too, for the Report comparison);
    * gross and net basis, every macro line of business, curated and SUSEP groups;
    * every company card (and head-to-head between any two companies);
    * validations, groups audit, published statements audit and explanatory notes.
    * left out: the line-by-line (ramo) filter, which multiplies the files by 140.

Usage:
    insurance-analytics site                 # build into site_publico/
    insurance-analytics site --dezembros 3   # fewer Decembers, smaller site
"""

from __future__ import annotations

import gzip
import json
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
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


def choose_periods(reference_periods: list[dict[str, Any]], decembers: int = 6) -> list[str]:
    """Latest competence, latest June and the last `decembers` Decembers, newest first."""
    ids = [str(p["period_id"]) for p in reference_periods]
    chosen: list[str] = []

    def add(pid: str | None) -> None:
        if pid and pid not in chosen:
            chosen.append(pid)

    add(ids[0] if ids else None)
    add(next((i for i in ids if i.endswith("-06")), None))
    for pid in [i for i in ids if i.endswith("-12")][:decembers]:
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


class _Fetcher:
    """Starts the real server on a free port, in this process, and saves its answers."""

    def __init__(self, data_dir: Path, db_path: Path) -> None:
        import sys

        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))
        from dashboard.server import create_server

        self.data_dir = data_dir
        self.server = create_server(host="127.0.0.1", port=0, db_path=db_path)
        host, port = self.server.server_address[:2]
        self.base = f"http://{host}:{port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.files = 0
        self.raw_bytes = 0
        self.gz_bytes = 0
        self.problems: list[str] = []

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def get_json(self, path: str) -> Any:
        with urllib.request.urlopen(self.base + path, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def save(self, path: str, payload: Any | None = None) -> Any:
        if payload is None:
            payload = self.get_json(path)
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        found = find_private_text(raw.decode("utf-8"))
        if found:
            self.problems.append(f"{path}: {', '.join(found)}")
        packed = gzip.compress(raw, compresslevel=9, mtime=0)
        target = self.data_dir / static_key(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(packed)
        self.files += 1
        self.raw_bytes += len(raw)
        self.gz_bytes += len(packed)
        return payload


# Janelas além do acumulado no ano (o acumulado é o padrão e não entra no nome do arquivo)
EXTRA_WINDOWS = ("month", "12m")
REGION_SEGMENTS = ("mercado", "danos", "pessoas", "vgbl", "previdencia", "capitalizacao")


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
    decembers: int = 6,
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
        macros = [m for m in macros if m]
        log(f"[site] competências públicas: {', '.join(public)}")
        log(f"[site] comparações do ano anterior: {', '.join(priors) or 'nenhuma'}")

        # meta: only the public competences appear in the selector
        meta_public = dict(meta)
        meta_public["reference_periods"] = [p for p in refs if str(p["period_id"]) in public]
        meta_public["default_period"] = public[0]
        meta_public["public_build"] = {"periods": public, "priors": priors}
        fetch.save("/api/meta", meta_public)

        missing: list[str] = []

        def save_overviews(pid: str) -> list[str]:
            """Every overview cut of one competence: basis x group mode x macro-LoB."""
            coentis: list[str] = []
            for basis in ("gross", "net"):
                for mode in ("curated", "as_reported"):
                    for lob in ["", *macros]:
                        try:
                            ov = fetch.save(_overview_path(pid, basis, mode, lob))
                        except urllib.error.URLError as exc:  # a macro with no business that month
                            missing.append(f"overview {pid} {basis} {mode} {lob}: {exc}")
                            continue
                        if basis == "gross" and mode == "curated" and not lob:
                            coentis = [str(e["coenti"]) for e in ov.get("ranking_entities") or []]
            return coentis

        for n, pid in enumerate(public, start=1):
            t_p = time.time()
            coentis = save_overviews(pid)
            fetch.save(f"/api/validations?period={pid}&year={pid[:4]}")
            # Janelas Mês e Últimos 12 meses: Overview do mercado total (o recorte por macro-ramo
            # fica na versão completa, como o ramo a ramo)
            for win in EXTRA_WINDOWS:
                for basis in ("gross", "net"):
                    for mode in ("curated", "as_reported"):
                        try:
                            fetch.save(_overview_path(pid, basis, mode, "", win))
                        except urllib.error.URLError as exc:
                            missing.append(f"overview {pid} {basis} {mode} {win}: {exc}")
            # Segmentos Previdência, Resseguro e Mercado Geral, por agrupamento e janela
            for seg_ep in ("pension", "reinsurance", "market"):
                for mode in ("curated", "as_reported"):
                    for win in ("", *EXTRA_WINDOWS):
                        suffix = f"&window={win}" if win else ""
                        try:
                            fetch.save(f"/api/{seg_ep}?group_mode={mode}&period={pid}{suffix}")
                        except urllib.error.URLError as exc:
                            missing.append(f"{seg_ep} {pid} {mode} {win or 'ytd'}: {exc}")
            # Regiões por UF: um arquivo por segmento e janela
            for region in REGION_SEGMENTS:
                for win in ("", *EXTRA_WINDOWS):
                    suffix = f"&window={win}" if win else ""
                    try:
                        fetch.save(f"/api/regions?period={pid}&segment={region}{suffix}")
                    except urllib.error.URLError as exc:
                        missing.append(f"regions {pid} {region} {win or 'ytd'}: {exc}")
            if include_entities:
                # Companhias: acumulado no ano em todas as competências; Mês e 12 meses só na mais recente
                windows = ("", *EXTRA_WINDOWS) if n == 1 else ("",)
                for basis in ("gross", "net"):
                    for coenti in coentis:
                        for win in windows:
                            path = f"/api/entity?coenti={coenti}&year={pid[:4]}&period={pid}&basis={basis}"
                            if win:
                                path += f"&window={win}"
                            try:
                                fetch.save(path)
                            except urllib.error.URLError as exc:
                                missing.append(f"entity {pid} {basis} {coenti} {win or 'ytd'}: {exc}")
            log(f"[site] {n}/{len(public)} {pid}: {len(coentis)} companhias, {time.time() - t_p:.0f}s")

        for pid in priors:  # only for the "same month last year" columns of the Report
            save_overviews(pid)

        fetch.save("/api/groups_audit")
        fetch.save("/api/notes")
        fetch.save("/api/audit_dfs")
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
