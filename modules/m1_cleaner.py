"""
m1_cleaner.py — Módulo 1: aplica las limpiezas aprobadas por el usuario.
Solo modifica el DataFrame según los issues con status='approved'.
"""

import logging
import re
from typing import Dict, List

import pandas as pd
import numpy as np

from core.models import QualityIssue, IssueStatus
import config

logger = logging.getLogger(__name__)


def apply_approved(
    df: pd.DataFrame,
    issues: List[QualityIssue],
) -> pd.DataFrame:
    """
    Aplica todas las limpiezas cuyo status == 'approved'.
    Retorna un nuevo DataFrame (no modifica el original).
    """
    result = df.copy()
    approved = [i for i in issues if i.status == IssueStatus.APPROVED]

    for issue in approved:
        rule = issue.action_details.get("rule", "")
        try:
            result = _dispatch(result, rule, issue.action_details)
            logger.info("Limpieza aplicada: %s → col=%s", rule, issue.column)
        except Exception as e:
            logger.error("Error aplicando %s en col %s: %s", rule, issue.column, e)

    return result


def _dispatch(df: pd.DataFrame, rule: str, details: Dict) -> pd.DataFrame:
    """Enruta cada regla a su función de limpieza."""
    handlers = {
        "normalize_null":              _normalize_null,
        "clean_amount":                _clean_amount,
        "parse_date":                  _parse_date,
        "normalize_id":                _normalize_id,
        "normalize_category":          _normalize_category,
        "flag_invalid_age":            _flag_generic,
        "flag_negative_amount":        _flag_generic,
        "flag_date_too_old":           _flag_generic,
        "flag_future_date":            _flag_generic,
        "flag_outlier":                _flag_generic,
        "drop_full_duplicates":        _drop_full_duplicates,
        "drop_business_key_duplicates":_drop_biz_duplicates,
        "drop_high_null_column":       _drop_column,
        "schema_drift":                _noop,          # solo informativo
    }
    fn = handlers.get(rule, _noop)
    return fn(df, details)


# ─── Handlers individuales ────────────────────────────────────────────────────

def _normalize_null(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    """Reemplaza placeholders semánticos por NaN en una columna."""
    col = details["column"]
    placeholders = set(details.get("placeholders", config.NULL_PLACEHOLDER_VALUES))
    if col not in df.columns:
        return df
    df[col] = df[col].apply(
        lambda v: np.nan if (isinstance(v, str) and v.strip() in placeholders) else v
    )
    return df


def _clean_amount(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    """Elimina $ y comas de una columna de monto y convierte a float."""
    col = details["column"]
    if col not in df.columns:
        return df
    df[col] = (
        df[col].astype(str)
                .str.replace(r"[\$,\s]", "", regex=True)
                .apply(pd.to_numeric, errors="coerce")
    )
    return df


def _parse_date(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    """Parsea una columna de texto a datetime. Valores inválidos → NaT."""
    col = details["column"]
    if col not in df.columns:
        return df
    df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
    return df


def _normalize_id(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    """Normaliza IDs a string sin espacios."""
    col = details["column"]
    if col not in df.columns:
        return df
    df[col] = df[col].astype(str).str.strip()
    return df


def _normalize_category(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    """Reemplaza variantes de escritura por el valor canónico."""
    col     = details["column"]
    mapping = details.get("mapping", {})
    if col not in df.columns or not mapping:
        return df
    df[col] = df[col].astype(str).str.strip().replace(mapping)
    return df


def _flag_generic(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    """
    Agrega una columna _flag_<col> con True donde el valor es inválido,
    en lugar de eliminarlo (para revisión manual posterior).
    """
    col = details.get("column")
    if not col or col not in df.columns:
        return df
    flag_col = f"_flag_{col}"
    rule = details.get("rule", "")

    if rule == "flag_invalid_age":
        num = pd.to_numeric(df[col], errors="coerce")
        df[flag_col] = (num < config.AGE_MIN) | (num > config.AGE_MAX)

    elif rule == "flag_negative_amount":
        cleaned = df[col].astype(str).str.replace(r"[\$,\s]", "", regex=True)
        num = pd.to_numeric(cleaned, errors="coerce")
        df[flag_col] = num < 0

    elif rule in ("flag_date_too_old", "flag_future_date"):
        from datetime import date
        parsed = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
        opening = pd.Timestamp(config.HOSPITAL_OPENING_DATE)
        today   = pd.Timestamp(date.today())
        if rule == "flag_date_too_old":
            df[flag_col] = parsed < opening
        else:
            df[flag_col] = parsed > today

    elif rule == "flag_outlier":
        num = pd.to_numeric(df[col], errors="coerce")
        lower = details.get("lower", float("-inf"))
        upper = details.get("upper", float("inf"))
        df[flag_col] = (num < lower) | (num > upper)

    else:
        df[flag_col] = False

    return df


def _drop_full_duplicates(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    return df.drop_duplicates(keep="first").reset_index(drop=True)


def _drop_biz_duplicates(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    keys = [k for k in details.get("keys", []) if k in df.columns]
    if not keys:
        return df
    return df.drop_duplicates(subset=keys, keep="first").reset_index(drop=True)


def _drop_column(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    col = details.get("column")
    if col and col in df.columns:
        df = df.drop(columns=[col])
    return df


def _noop(df: pd.DataFrame, details: Dict) -> pd.DataFrame:
    return df
