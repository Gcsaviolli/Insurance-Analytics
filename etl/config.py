"""Central configuration for the Insurance Analytics ETL pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data"
DATA_RAW_DIR = DATA_DIR / "raw"
RAW_ZIP_PATH = DATA_RAW_DIR / "BaseCompleta.zip"
RAW_EXTRACT_DIR = DATA_RAW_DIR / "extracted"
DOWNLOAD_MANIFEST_PATH = DATA_RAW_DIR / "download_manifest.json"

WAREHOUSE_DIR = DATA_DIR / "warehouse"
DUCKDB_PATH = WAREHOUSE_DIR / "insurance_analytics.duckdb"
PARQUET_DIR = WAREHOUSE_DIR / "parquet"

DOCS_SUSEP_DIR = PROJECT_ROOT / "docs_susep"
EXPORTS_DIR = PROJECT_ROOT / "exports"
CONFIG_DIR = PROJECT_ROOT / "config"

CATALOG_CSV_PATH = DOCS_SUSEP_DIR / "catalogo_contas_ses.csv"
CATALOG_MD_PATH = DOCS_SUSEP_DIR / "catalogo_contas_ses.md"

# Verified official SUSEP SES BaseCompleta.zip URL (redirects 302 to download/estatisticas/BaseCompleta.zip)
SUSEP_BASE_COMPLETA_URL = "https://www2.susep.gov.br/redarq.asp?arq=BaseCompleta%2ezip"
SUSEP_BASE_COMPLETA_DIRECT_URL = (
    "https://www2.susep.gov.br/download/estatisticas/BaseCompleta.zip"
)


@dataclass(frozen=True)
class MarketMetadata:
    """LatAm-extensible regulatory and currency metadata."""

    country_code: str = "BR"
    regulator: str = "SUSEP"
    currency: str = "BRL"
    reporting_standard: str = "BR_SUSEP"


DEFAULT_MARKET = MarketMetadata()
