"""
null_rules.py — Detecta nulos reales, vacíos y placeholders semánticos.
"""

import uuid
import logging
from typing import List

import pandas as pd

import config
from core.models import QualityIssue, IssueType, Severity

logger = logging.getLogger(__name__)


def detect_nulls(df: pd.DataFrame, rules: dict = None) -> List[QualityIssue]:
    """
    Detecta columnas con nulos reales (NaN/None) y placeholders semánticos.
    Genera un issue por columna afectada.
    """
    rules = rules or {}
    placeholders = set(config.NULL_PLACEHOLDER_VALUES)
    # Soporte para placeholders custom de la vista
    placeholders.update(rules.get("extra_placeholders", []))

    issues: List[QualityIssue] = []
    n = len(df)
    if n == 0:
        return issues

    for col in df.columns:
        series = df[col]

        # 1. Nulos reales
        null_mask = series.isna()
        null_count = int(null_mask.sum())

        # 2. Placeholders semánticos (en columnas tipo texto)
        placeholder_mask = pd.Series(False, index=df.index)
        if series.dtype == object:
            placeholder_mask = series.astype(str).str.strip().isin(placeholders)

        combined_mask = null_mask | placeholder_mask
        affected = int(combined_mask.sum())
        if affected == 0:
            continue

        pct = affected / n
        severity = (
            Severity.HIGH   if pct > 0.30 else
            Severity.MEDIUM if pct > 0.10 else
            Severity.LOW
        )

        # Ejemplo: primer valor problemático
        example_idx = combined_mask[combined_mask].index
        example_val = df.loc[example_idx[0], col] if len(example_idx) > 0 else None

        issues.append(QualityIssue(
            issue_id=str(uuid.uuid4()),
            issue_type=IssueType.NULL_PLACEHOLDER,
            severity=severity,
            column=col,
            affected_count=affected,
            total_count=n,
            pct_affected=round(pct * 100, 2),
            description=(
                f"La columna '{col}' tiene {affected} valores nulos o placeholders "
                f"({pct*100:.1f}% de las filas)."
            ),
            example=example_val,
            suggested_action="Marcar como nulo estándar (NaN)",
            action_details={
                "rule": "normalize_null",
                "column": col,
                "placeholders": list(placeholders),
            },
        ))

    return issues
