"""
schema_detector.py — Inferencia automática de tipos de columna y área temática.
Opera sobre cualquier DataFrame sin asumir nombres de columnas fijos.
"""

import re
import logging
from typing import Dict, List, Optional, Tuple
from collections import Counter

import pandas as pd
import numpy as np

import config
from core.models import ColumnSchema, ColumnType, AreaType

logger = logging.getLogger(__name__)

# Patrones para inferencia de tipos
_DATE_PATTERNS = [
    r"^\d{4}-\d{2}-\d{2}",              # ISO: 2024-01-15
    r"^\d{2}/\d{2}/\d{4}",              # DD/MM/YYYY
    r"^\d{2}-\d{2}-\d{4}",              # DD-MM-YYYY
    r"^\d{4}/\d{2}/\d{2}",              # YYYY/MM/DD
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", # ISO datetime
]
_DATE_RE = re.compile("|".join(_DATE_PATTERNS))

_AMOUNT_PATTERNS = re.compile(r"^[\$\s]*-?[\d,]+\.?\d*\s*$")
_ID_NAME_HINTS   = re.compile(
    r"(^id_|_id$|^id$|^folio|^clave|^codigo|^número|^numero|^num_|_num$|^cve_)",
    re.IGNORECASE,
)
_DATE_NAME_HINTS = re.compile(
    r"(fecha|date|dt$|_at$|hora|timestamp|tiempo)",
    re.IGNORECASE,
)
_AMOUNT_NAME_HINTS = re.compile(
    r"(monto|importe|precio|costo|tarifa|total|saldo|cobro|pago|descuento|"
    r"abono|cargo|factura|adeudo)",
    re.IGNORECASE,
)
_AGE_NAME_HINTS = re.compile(r"(edad|age$)", re.IGNORECASE)
_BOOL_VALUES    = {"true", "false", "1", "0", "si", "sí", "no", "yes", "activo", "inactivo"}


def detect_schema(df: pd.DataFrame) -> List[ColumnSchema]:
    """
    Infiere el schema de cada columna del DataFrame.
    Retorna lista de ColumnSchema ordenada como las columnas.
    """
    schemas: List[ColumnSchema] = []
    n = len(df)

    for col in df.columns:
        series = df[col]
        null_pct = float(series.isna().sum()) / n if n > 0 else 0.0
        non_null = series.dropna()
        unique_count = int(series.nunique())
        sample = [v for v in series.head(5).tolist() if v is not None and str(v).strip() != ""]
        top_vals = [v for v, _ in Counter(
            [str(v) for v in non_null.tolist()]
        ).most_common(5)]

        inferred = _infer_column_type(col, series, non_null)

        # min / max solo para tipos ordenables
        min_val = max_val = None
        if inferred in (ColumnType.NUMERIC, ColumnType.AMOUNT, ColumnType.DATE):
            try:
                if inferred == ColumnType.DATE:
                    parsed = pd.to_datetime(non_null, errors="coerce").dropna()
                    if not parsed.empty:
                        min_val = str(parsed.min().date())
                        max_val = str(parsed.max().date())
                else:
                    num = pd.to_numeric(non_null, errors="coerce").dropna()
                    if not num.empty:
                        min_val = float(num.min())
                        max_val = float(num.max())
            except Exception:
                pass

        schemas.append(ColumnSchema(
            name=col,
            inferred_type=inferred,
            is_nullable=True,
            is_business_key=False,
            null_pct=null_pct,
            unique_count=unique_count,
            sample_values=sample[:5],
            min_value=min_val,
            max_value=max_val,
            top_values=top_vals,
        ))

    return schemas


def infer_area(df: pd.DataFrame) -> str:
    """
    Determina el área temática dominante del dataset basándose en
    las palabras clave en los nombres de columna.
    """
    cols_lower = " ".join(df.columns.tolist()).lower()
    scores: Dict[str, int] = {}

    for area, keywords in config.AREA_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in cols_lower)
        scores[area] = score

    if not scores or max(scores.values()) == 0:
        return AreaType.AUTO

    return max(scores, key=lambda k: scores[k])


def detect_schema_drift(
    current_cols: List[str],
    registered_schema: Dict[str, Dict],
) -> List[Dict]:
    """
    Compara columnas actuales contra el schema registrado.
    Retorna lista de dict con tipo de drift: 'new_column' | 'missing_column'.
    """
    registered_cols = set(registered_schema.keys())
    current_set     = set(current_cols)

    drift = []
    for col in current_set - registered_cols:
        drift.append({"type": "new_column", "column": col, "detail": "No estaba en el JSON madre registrado."})
    for col in registered_cols - current_set:
        drift.append({"type": "missing_column", "column": col, "detail": "Estaba en el JSON madre pero no aparece en este JSON."})

    return drift


def apply_registered_types(
    schemas: List[ColumnSchema],
    registered_schema: Dict[str, Dict]
) -> List[ColumnSchema]:
    """
    Sobrescribe los tipos inferidos y la propiedad is_business_key
    con lo que está guardado en el schema maestro registrado.
    """
    for cs in schemas:
        reg = registered_schema.get(cs.name)
        if reg:
            cs.inferred_type = reg.get("inferred_type", cs.inferred_type)
            cs.is_business_key = reg.get("is_business_key", cs.is_business_key)
    return schemas


# ─── Inferencia interna de tipo ───────────────────────────────────────────────

def _infer_column_type(col: str, series: pd.Series, non_null: pd.Series) -> str:
    col_lower = col.lower()

    # 1. Pistas en el nombre de la columna (mayor peso)
    if _AGE_NAME_HINTS.search(col_lower):
        return ColumnType.NUMERIC
    if _DATE_NAME_HINTS.search(col_lower):
        return ColumnType.DATE
    if _AMOUNT_NAME_HINTS.search(col_lower):
        return ColumnType.AMOUNT
    if _ID_NAME_HINTS.search(col_lower):
        return ColumnType.ID

    if non_null.empty:
        return ColumnType.UNKNOWN

    # 2. Tipo nativo de pandas
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return ColumnType.BOOLEAN
    if pd.api.types.is_integer_dtype(dtype) or pd.api.types.is_float_dtype(dtype):
        return ColumnType.NUMERIC
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return ColumnType.DATE

    # 3. Análisis de valores (para object/string)
    sample_str = non_null.astype(str).head(50)

    # ¿Es booleano?
    unique_lower = {v.strip().lower() for v in sample_str}
    if unique_lower.issubset(_BOOL_VALUES):
        return ColumnType.BOOLEAN

    # ¿Es fecha?
    date_matches = sample_str.apply(lambda v: bool(_DATE_RE.match(v.strip())))
    if date_matches.mean() > 0.7:
        return ColumnType.DATE

    # ¿Es monto?
    amount_matches = sample_str.apply(lambda v: bool(_AMOUNT_PATTERNS.match(v.strip())))
    if amount_matches.mean() > 0.7:
        return ColumnType.AMOUNT

    # ¿Es numérico (strings de números)?
    try:
        pd.to_numeric(sample_str.str.replace(",", "").str.strip(), errors="raise")
        return ColumnType.NUMERIC
    except Exception:
        pass

    # ¿Baja cardinalidad → categórico?
    unique_count = int(non_null.nunique())
    if unique_count <= config.MAX_CATEGORY_CARDINALITY:
        return ColumnType.CATEGORY

    return ColumnType.TEXT
