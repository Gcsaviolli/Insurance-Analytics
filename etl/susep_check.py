"""Verifica se a SUSEP publicou uma competência nova no SES, sem baixar a base inteira.

A BaseCompleta.zip (~580 MB) traz um arquivo minúsculo, ``Ses_diversos.csv``, com a
linha ``Data_Final;AAAAMM``: o último mês disponível. Este módulo lê só esse arquivo
por requisições HTTP com ``Range`` (o diretório do zip fica no fim do arquivo) e
compara com a competência da base que já está no PC.

Uso: ``insurance-analytics check-susep`` (imprime JSON; código de saída 10 = mês novo).
"""

from __future__ import annotations

import json
import struct
import zipfile
import zlib
from pathlib import Path

import httpx

from etl.config import RAW_ZIP_PATH, SUSEP_BASE_COMPLETA_DIRECT_URL

DIVERSOS_NAME = "ses_diversos.csv"
EXIT_NEW_MONTH = 10
_TAIL_BYTES = 256 * 1024


def parse_data_final(raw: bytes) -> str | None:
    """Lê ``Data_Final;AAAAMM`` do conteúdo de Ses_diversos.csv."""
    text = raw.decode("latin-1")
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(";")]
        if len(parts) >= 2 and parts[0].lower() == "data_final":
            value = parts[1]
            return value if value.isdigit() and len(value) == 6 else None
    return None


def local_data_final(zip_path: Path = RAW_ZIP_PATH) -> str | None:
    """Competência da BaseCompleta.zip já baixada no PC (None se não houver)."""
    zip_path = Path(zip_path)
    if not zip_path.exists():
        return None
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.filename.lower() == DIVERSOS_NAME:
                return parse_data_final(zf.read(info))
    return None


def _find_in_central_directory(tail: bytes, tail_offset: int) -> tuple[int, int, int, int]:
    """Acha Ses_diversos.csv no diretório central. Devolve (offset local, tamanho
    comprimido, método, offset do diretório central)."""
    eocd = tail.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("Fim do zip (EOCD) não encontrado no trecho lido")
    cd_size, cd_offset = struct.unpack("<II", tail[eocd + 12 : eocd + 20])
    start = cd_offset - tail_offset
    if start < 0:
        raise ValueError("Diretório central maior que o trecho lido")
    cd = tail[start : start + cd_size]
    pos = 0
    while pos + 46 <= len(cd) and cd[pos : pos + 4] == b"PK\x01\x02":
        method = struct.unpack("<H", cd[pos + 10 : pos + 12])[0]
        comp_size = struct.unpack("<I", cd[pos + 20 : pos + 24])[0]
        name_len, extra_len, comment_len = struct.unpack("<HHH", cd[pos + 28 : pos + 34])
        local_off = struct.unpack("<I", cd[pos + 42 : pos + 46])[0]
        name = cd[pos + 46 : pos + 46 + name_len].decode("latin-1")
        if name.lower() == DIVERSOS_NAME:
            return local_off, comp_size, method, cd_offset
        pos += 46 + name_len + extra_len + comment_len
    raise ValueError("Ses_diversos.csv não está no diretório central")


def remote_data_final(url: str = SUSEP_BASE_COMPLETA_DIRECT_URL, timeout: float = 60.0) -> dict:
    """Lê a competência da BaseCompleta.zip no site da SUSEP sem baixá-la inteira."""
    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        head = client.head(url)
        head.raise_for_status()
        total = int(head.headers["content-length"])
        tail_start = max(0, total - _TAIL_BYTES)
        tail = client.get(url, headers={"Range": f"bytes={tail_start}-{total - 1}"})
        if tail.status_code != 206:
            raise RuntimeError(f"Servidor não aceitou Range (HTTP {tail.status_code})")
        local_off, comp_size, method, _ = _find_in_central_directory(tail.content, tail_start)
        chunk = client.get(
            url, headers={"Range": f"bytes={local_off}-{local_off + 30 + 1024 + comp_size}"}
        ).content
        if chunk[:4] != b"PK\x03\x04":
            raise ValueError("Cabeçalho local do zip inválido")
        name_len, extra_len = struct.unpack("<HH", chunk[26:30])
        data = chunk[30 + name_len + extra_len : 30 + name_len + extra_len + comp_size]
        raw = zlib.decompress(data, -15) if method == 8 else data
        return {
            "data_final": parse_data_final(raw),
            "last_modified": head.headers.get("last-modified"),
            "size_bytes": total,
        }


def check(zip_path: Path = RAW_ZIP_PATH, url: str = SUSEP_BASE_COMPLETA_DIRECT_URL) -> dict:
    """Compara a competência da SUSEP com a do PC."""
    remote = remote_data_final(url)
    local = local_data_final(zip_path)
    novo = bool(remote["data_final"]) and (local is None or remote["data_final"] > local)
    return {
        "competencia_susep": remote["data_final"],
        "competencia_local": local,
        "mes_novo": novo,
        "susep_last_modified": remote["last_modified"],
        "susep_size_bytes": remote["size_bytes"],
    }


def main_check(zip_path: str | None = None) -> int:
    result = check(Path(zip_path) if zip_path else RAW_ZIP_PATH)
    print(json.dumps(result, ensure_ascii=False))
    return EXIT_NEW_MONTH if result["mes_novo"] else 0
