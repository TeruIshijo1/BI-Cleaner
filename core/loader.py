"""
loader.py — Lee JSON desde archivo local o endpoint HTTP.
Normaliza la respuesta a un pandas DataFrame independientemente del origen.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import requests

import config

logger = logging.getLogger(__name__)


def load_from_file(filepath: str | Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Carga un JSON local y retorna (DataFrame, metadata).
    Acepta arrays de objetos o un dict con una clave raíz que contiene el array.
    """
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {filepath}")

    with open(filepath, encoding="utf-8") as f:
        raw = json.load(f)

    df, meta = _normalize(raw)
    meta["source"] = str(filepath)
    meta["source_type"] = "file"
    return df, meta


def load_from_endpoint(
    url: str,
    params: Optional[Dict] = None,
    headers: Optional[Dict] = None,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Llama al endpoint HTTP y retorna (DataFrame, metadata).
    """
    try:
        resp = requests.get(
            url,
            params=params or {},
            headers=headers or {"Accept": "application/json"},
            timeout=config.HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        raw = resp.json()
    except requests.exceptions.Timeout:
        raise TimeoutError(f"El endpoint tardó más de {config.HTTP_TIMEOUT}s en responder: {url}")
    except requests.exceptions.ConnectionError as e:
        raise ConnectionError(f"No se pudo conectar al endpoint: {url}\n{e}")
    except requests.exceptions.HTTPError as e:
        raise ValueError(f"Error HTTP {resp.status_code} en {url}: {e}")

    df, meta = _normalize(raw)
    meta["source"] = url
    meta["source_type"] = "endpoint"
    return df, meta


def _normalize(raw: Any) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Convierte el JSON crudo (lista, dict, dict con lista anidada) a DataFrame.
    Retorna también metadata básica sobre la estructura encontrada.
    """
    meta: Dict[str, Any] = {"root_key": None, "original_type": type(raw).__name__}

    # Caso 1: array directo de objetos [{ ... }, { ... }]
    if isinstance(raw, list):
        if len(raw) == 0:
            return pd.DataFrame(), meta
        if not isinstance(raw[0], dict):
            raise ValueError("El JSON es un array pero sus elementos no son objetos.")
        df = pd.json_normalize(raw)
        return df, meta

    # Caso 2: dict con una sola clave raíz que contiene el array
    if isinstance(raw, dict):
        # Buscar la primera clave cuyo valor sea una lista de dicts
        for key, val in raw.items():
            if isinstance(val, list) and len(val) > 0 and isinstance(val[0], dict):
                meta["root_key"] = key
                df = pd.json_normalize(val)
                return df, meta

        # Si no hay lista anidada, tratar el dict completo como una sola fila
        df = pd.DataFrame([raw])
        return df, meta

    raise ValueError(f"Estructura JSON no soportada: {type(raw).__name__}")
