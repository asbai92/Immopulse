"""Official INSEE LOG T10 tenant-occupied primary-residence counts.

The full INSEE dossier-complet Parquet is cached on the persistent /data volume.
Only the LOG_T10 tenant-count measure and commune rows are loaded into memory.
"""
import os
import tempfile
import time
from pathlib import Path

import duckdb
import requests

INSEE_DOSSIER_PARQUET_URL = "https://www.insee.fr/fr/statistiques/fichier/5359146/dossier_complet.parquet"
TENANT_MEASURE = "DWELLINGS_OCS_DW_MAIN_TSH_200"
CACHE_TTL_SECONDS = 30 * 24 * 60 * 60
DOWNLOAD_TIMEOUT = (30, 1800)


def _valid_parquet(path: Path) -> bool:
    try:
        if path.stat().st_size < 8:
            return False
        with path.open("rb") as stream:
            head = stream.read(4)
            stream.seek(-4, os.SEEK_END)
            tail = stream.read(4)
        return head == b"PAR1" and tail == b"PAR1"
    except OSError:
        return False


def _cached_parquet(cache_path=None, session=None):
    path = Path(cache_path or os.getenv("INSEE_PARQUET_CACHE_PATH", "/data/insee_dossier_complet.parquet"))
    path.parent.mkdir(parents=True, exist_ok=True)
    if _valid_parquet(path) and time.time() - path.stat().st_mtime < CACHE_TTL_SECONDS:
        return path

    http = session or requests.Session()
    response = http.get(INSEE_DOSSIER_PARQUET_URL, stream=True, timeout=DOWNLOAD_TIMEOUT)
    response.raise_for_status()
    fd, temporary = tempfile.mkstemp(prefix="insee-dossier-", suffix=".parquet", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as output:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    output.write(chunk)
        temp_path = Path(temporary)
        if not _valid_parquet(temp_path):
            raise RuntimeError("Le fichier téléchargé depuis l'INSEE n'est pas un Parquet complet.")
        os.replace(temp_path, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    finally:
        response.close()
    return path


def normalize_insee_log_t10(rows):
    """Map (GEO, GEO_LABEL, TIME_PERIOD, OBS_VALUE, OBS_STATUS, CONF_STATUS) rows."""
    periods_by_code = {}
    for geo, label, period, raw_value, obs_status, conf_status in rows:
        code = str(geo or "").strip()
        if code.startswith("COM-"):
            code = code[4:]
        if len(code) != 5 or not (code[:2].isdigit() or code[:2] in {"2A", "2B"}):
            continue
        year = str(period or "").strip()
        if year not in {"2012", "2017", "2023"}:
            continue
        if conf_status not in (None, ""):
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if value < 0:
            continue
        periods_by_code.setdefault(code, {"name": str(label).strip() if label else code})[year] = value

    result = {}
    for code, values in periods_by_code.items():
        v12, v17, v23 = (values.get(year) for year in ("2012", "2017", "2023"))
        if v23 is None:
            continue
        result[code] = {
            "tenant_households_2012": v12,
            "tenant_households_2017": v17,
            "tenant_households_2023": v23,
            "tenant_household_growth": ((v23 / v17) - 1) * 100 if v17 and v17 > 0 else None,
            "tenant_household_growth_10y": ((v23 / v12) - 1) * 100 if v12 and v12 > 0 else None,
        }
    return result


def fetch_insee_log_t10(cache_path=None, session=None):
    """Download/cache the official base and extract all commune tenant counts."""
    path = _cached_parquet(cache_path=cache_path, session=session)
    connection = duckdb.connect(database=":memory:")
    try:
        connection.execute("SET memory_limit='5GB'")
        connection.execute("SET enable_progress_bar=false")
        query = """
            SELECT GEO, GEO_LABEL, TIME_PERIOD, OBS_VALUE, OBS_STATUS, CONF_STATUS
            FROM read_parquet(?)
            WHERE GEO_OBJECT = 'COM'
              AND ID_TAB = 'LOG_T10'
              AND TAB_MEASURE = ?
              AND TIME_PERIOD IN ('2012', '2017', '2023')
        """
        rows = connection.execute(query, [str(path), TENANT_MEASURE]).fetchall()
    finally:
        connection.close()
    return normalize_insee_log_t10(rows)
