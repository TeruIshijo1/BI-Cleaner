"""
type_rules.py — Detecta inconsistencias de tipo de dato:
  - Fechas almacenadas como texto
  - Montos con símbolos ($, comas) que impiden tratarlos como número
  - IDs con mezcla de tipos (string numérico + string no numérico)
"""

import uuid
import re
import logging
from typing import List

import pandas as pd
import numpy as np

from core.models import QualityIssue, IssueType, Severity, ColumnType

logger = logging.getLogger(__name__)

_DOLLAR_RE  = re.compile(r"[\$,\s]")
_DATE_LIKE  = re.compile(r"\d{2,4}[-/]\d{2}[-/]\d{2,4}")


def detect_type_inconsistencies(
    df: pd.DataFrame,
    column_schemas: list,   # List[ColumnSchema]
) -> List[QualityIssue]:
    """
    Revisa las columnas inferidas como AMOUNT o DATE para detectar
    valores que no se pueden convertir correctamente.
    """
    issues: List[QualityIssue] = []
    n = len(df)
    if n == 0:
        return issues

    schema_map = {cs.name: cs for cs in column_schemas}

    for cs in column_schemas:
        col = cs.name
        if col not in df.columns:
            continue
        series = df[col].dropna()
        if series.empty:
            continue

        # ─── AMOUNT: detectar strings con $ o comas ────────────────────────
        if cs.inferred_type == ColumnType.AMOUNT and df[col].dtype == object:
            bad_mask = df[col].astype(str).str.contains(r"[\$,]", na=False)
            affected = int(bad_mask.sum())
            if affected > 0:
                pct = affected / n
                issues.append(QualityIssue(
                    issue_id=str(uuid.uuid4()),
                    issue_type=IssueType.TYPE_INCONSISTENCY,
                    severity=Severity.MEDIUM,
                    column=col,
                    affected_count=affected,
                    total_count=n,
                    pct_affected=round(pct * 100, 2),
                    description=(
                        f"'{col}' es un monto pero {affected} valores contienen "
                        f"caracteres no numéricos ($, comas) que impiden el cálculo."
                    ),
                    example=df.loc[bad_mask, col].iloc[0] if affected else None,
                    suggested_action="Limpiar símbolo $ y comas, convertir a float",
                    action_details={"rule": "clean_amount", "column": col},
                ))

        # ─── DATE: detectar fechas almacenadas como texto ──────────────────
        if cs.inferred_type == ColumnType.DATE and df[col].dtype == object:
            parsed = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
            bad_mask = parsed.isna() & df[col].notna()
            # Excluir placeholders ya conocidos
            bad_mask = bad_mask & df[col].astype(str).str.strip().ne("")
            affected = int(bad_mask.sum())
            if affected > 0:
                pct = affected / n
                issues.append(QualityIssue(
                    issue_id=str(uuid.uuid4()),
                    issue_type=IssueType.TYPE_INCONSISTENCY,
                    severity=Severity.MEDIUM,
                    column=col,
                    affected_count=affected,
                    total_count=n,
                    pct_affected=round(pct * 100, 2),
                    description=(
                        f"'{col}' parece ser una fecha pero {affected} valores "
                        f"no pudieron parsearse como fecha válida."
                    ),
                    example=df.loc[bad_mask, col].iloc[0] if affected else None,
                    suggested_action="Parsear a datetime, marcar inválidos como NaT",
                    action_details={"rule": "parse_date", "column": col},
                ))

        # ─── ID: detectar mezcla de tipos (numérico vs texto) ─────────────
        if cs.inferred_type == ColumnType.ID and df[col].dtype == object:
            str_series = df[col].dropna().astype(str).str.strip()
            is_numeric = str_series.str.match(r"^\d+$")
            if is_numeric.any() and (~is_numeric).any():
                affected = int((~is_numeric).sum())
                pct = affected / n
                issues.append(QualityIssue(
                    issue_id=str(uuid.uuid4()),
                    issue_type=IssueType.TYPE_INCONSISTENCY,
                    severity=Severity.LOW,
                    column=col,
                    affected_count=affected,
                    total_count=n,
                    pct_affected=round(pct * 100, 2),
                    description=(
                        f"'{col}' es un ID pero mezcla valores numéricos y texto. "
                        f"{affected} valores no son puramente numéricos."
                    ),
                    example=str_series[~is_numeric].iloc[0] if affected else None,
                    suggested_action="Normalizar a string (str sin espacios)",
                    action_details={"rule": "normalize_id", "column": col},
                ))

    return issues
