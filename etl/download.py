"""Download and extraction utilities for SUSEP SES BaseCompleta.zip."""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from etl.config import (
    DOWNLOAD_MANIFEST_PATH,
    RAW_EXTRACT_DIR,
    RAW_ZIP_PATH,
    SUSEP_BASE_COMPLETA_URL,
)

CHUNK_SIZE = 1024 * 1024  # 1 MiB


@dataclass
class DownloadManifest:
    """Audit metadata for a downloaded or fallback BaseCompleta.zip archive."""

    source_url: str
    final_url: str
    target_path: str
    downloaded_at_utc: str
    size_bytes: int
    sha256: str
    etag: str | None = None
    last_modified: str | None = None
    local_fallback_used: bool = False


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using streaming reads."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _write_manifest(manifest: DownloadManifest, manifest_path: Path) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(asdict(manifest), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def download_base_completa(
    url: str = SUSEP_BASE_COMPLETA_URL,
    target_path: Path = RAW_ZIP_PATH,
    manifest_path: Path = DOWNLOAD_MANIFEST_PATH,
    local_fallback: Path | None = None,
    force: bool = False,
    timeout_seconds: float = 300.0,
) -> DownloadManifest:
    """Download latest SUSEP BaseCompleta.zip with streaming, SHA-256, and manifest.

    If ``local_fallback`` is explicitly provided, it is used instead of (or on
    failure of) a network request when ``target_path`` needs to be populated.
    """
    target_path = Path(target_path)
    manifest_path = Path(manifest_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists() and target_path.stat().st_size > 0 and not force:
        if manifest_path.exists():
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            return DownloadManifest(**data)
        sha256 = compute_sha256(target_path)
        manifest = DownloadManifest(
            source_url=url,
            final_url=url,
            target_path=str(target_path),
            downloaded_at_utc=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            size_bytes=target_path.stat().st_size,
            sha256=sha256,
            local_fallback_used=False,
        )
        _write_manifest(manifest, manifest_path)
        return manifest

    if local_fallback is not None:
        fallback_path = Path(local_fallback)
        if not fallback_path.exists():
            raise FileNotFoundError(f"Local fallback archive not found: {fallback_path}")
        if fallback_path.resolve() != target_path.resolve():
            shutil.copy2(fallback_path, target_path)
        sha256 = compute_sha256(target_path)
        manifest = DownloadManifest(
            source_url=f"file://{fallback_path.resolve().as_posix()}",
            final_url=f"file://{fallback_path.resolve().as_posix()}",
            target_path=str(target_path),
            downloaded_at_utc=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            size_bytes=target_path.stat().st_size,
            sha256=sha256,
            local_fallback_used=True,
        )
        _write_manifest(manifest, manifest_path)
        return manifest

    part_path = target_path.with_suffix(target_path.suffix + ".part")
    digest = hashlib.sha256()
    total_written = 0

    headers = {
        "User-Agent": "InsuranceAnalytics-ETL/0.1 (+https://www2.susep.gov.br)",
    }

    with (
        httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(connect=30.0, read=timeout_seconds, write=60.0, pool=30.0),
            headers=headers,
        ) as client,
        client.stream("GET", url) as response,
    ):
        response.raise_for_status()
        content_length_raw = response.headers.get("content-length")
        content_length = (
            int(content_length_raw)
            if content_length_raw and content_length_raw.isdigit()
            else None
        )
        next_report_bytes = 50 * 1024 * 1024

        with part_path.open("wb") as out_fh:
            for chunk in response.iter_bytes(chunk_size=CHUNK_SIZE):
                if not chunk:
                    continue
                out_fh.write(chunk)
                digest.update(chunk)
                total_written += len(chunk)
                if total_written >= next_report_bytes:
                    if content_length:
                        pct = (total_written / content_length) * 100.0
                        print(
                            f"[download] {total_written / (1024 * 1024):.1f} MiB / "
                            f"{content_length / (1024 * 1024):.1f} MiB ({pct:.1f}%)",
                            flush=True,
                        )
                    else:
                        print(
                            f"[download] {total_written / (1024 * 1024):.1f} MiB downloaded",
                            flush=True,
                        )
                    next_report_bytes += 50 * 1024 * 1024

        etag = response.headers.get("etag")
        last_modified = response.headers.get("last-modified")
        final_url = str(response.url)

    part_path.replace(target_path)
    manifest = DownloadManifest(
        source_url=url,
        final_url=final_url,
        target_path=str(target_path),
        downloaded_at_utc=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        size_bytes=total_written,
        sha256=digest.hexdigest().upper(),
        etag=etag,
        last_modified=last_modified,
        local_fallback_used=False,
    )
    _write_manifest(manifest, manifest_path)
    print(
        f"[download] Completed: {target_path.name} ({total_written / (1024 * 1024):.2f} MiB, "
        f"SHA-256={manifest.sha256[:16]}...)",
        flush=True,
    )
    return manifest


def extract_base_completa(
    zip_path: Path = RAW_ZIP_PATH,
    extract_dir: Path = RAW_EXTRACT_DIR,
    force: bool = False,
) -> list[Path]:
    """Safely extract all CSV/data files from BaseCompleta.zip."""
    zip_path = Path(zip_path)
    extract_dir = Path(extract_dir)
    if not zip_path.exists():
        raise FileNotFoundError(f"Archive not found: {zip_path}")

    extract_dir.mkdir(parents=True, exist_ok=True)
    extracted_files: list[Path] = []
    extract_root = extract_dir.resolve()

    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            member_name = Path(member.filename).name
            if not member_name:
                continue
            dest = (extract_root / member_name).resolve()
            if extract_root not in dest.parents:
                raise ValueError(f"Unsafe zip member path detected: {member.filename}")
            if force or not dest.exists() or dest.stat().st_size != member.file_size:
                with zf.open(member, "r") as src, dest.open("wb") as dst:
                    shutil.copyfileobj(src, dst, length=CHUNK_SIZE)
            extracted_files.append(dest)

    extracted_files.sort(key=lambda p: p.name.lower())
    return extracted_files
