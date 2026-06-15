"""
catalog_manager.py — Gestión de catálogos maestros (médicos, especialidades, etc.).
Los catálogos se almacenan como JSON en registry/catalogs/ y se usan como
tablas de lookup para validar registros huérfanos.
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set

import pandas as pd

import config

logger = logging.getLogger(__name__)


def save_catalog(catalog_id: str, json_bytes: bytes) -> Path:
    """Guarda un catálogo maestro en registry/catalogs/<catalog_id>.json."""
    dest = config.CATALOGS_DIR / f"{catalog_id}.json"
    dest.write_bytes(json_bytes)
    logger.info("Catálogo guardado: %s", catalog_id)
    return dest


def list_catalogs() -> List[Dict]:
    """Lista todos los catálogos disponibles con metadata básica."""
    result = []
    for f in sorted(config.CATALOGS_DIR.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, list):
                rows = len(data)
                cols = list(data[0].keys()) if data else []
            elif isinstance(data, dict):
                # dict con clave raíz
                for val in data.values():
                    if isinstance(val, list) and val and isinstance(val[0], dict):
                        rows = len(val)
                        cols = list(val[0].keys())
                        break
                else:
                    rows, cols = 1, list(data.keys())
            else:
                rows, cols = 0, []

            result.append({
                "catalog_id": f.stem,
                "filename": f.name,
                "rows": rows,
                "columns": cols,
                "size_kb": round(f.stat().st_size / 1024, 1),
            })
        except Exception as e:
            result.append({"catalog_id": f.stem, "filename": f.name, "error": str(e)})
    return result


def load_catalog_as_df(catalog_id: str) -> Optional[pd.DataFrame]:
    """Carga un catálogo y lo retorna como DataFrame."""
    path = config.CATALOGS_DIR / f"{catalog_id}.json"
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return pd.DataFrame(raw)
    if isinstance(raw, dict):
        for val in raw.values():
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return pd.DataFrame(val)
        return pd.DataFrame([raw])
    return None


def get_valid_values(catalog_id: str, key_column: str) -> Set[str]:
    """Retorna el conjunto de valores válidos de una columna clave de un catálogo."""
    df = load_catalog_as_df(catalog_id)
    if df is None or key_column not in df.columns:
        return set()
    return set(df[key_column].dropna().astype(str).unique())


def delete_catalog(catalog_id: str) -> None:
    path = config.CATALOGS_DIR / f"{catalog_id}.json"
    if path.exists():
        path.unlink()
    logger.info("Catálogo eliminado: %s", catalog_id)
