"""
duplicate_rules.py — Detecta duplicados de fila completa y por clave de negocio.
También detecta columnas con tasa de nulos elevada (HIGH_NULL_COLUMN).
"""

import uuid
import logging
from typing import List

import pandas as pd

import config
from core.models import QualityIssue, IssueType, Severity

logger = logging.getLogger(__name__)


def detect_duplicates(
    df: pd.DataFrame,
    business_keys: List[str] = None,
    rules: dict = None,
) -> List[QualityIssue]:
    """
    Detecta:
      1. Filas 100% duplicadas.
      2. Duplicados por clave de negocio (si se especifican).
    """
    rules = rules or {}
    issues: List[QualityIssue] = []
    n = len(df)
    if n == 0:
        return issues

    # ─── Duplicados completos ──────────────────────────────────────────────
    dup_mask = df.duplicated(keep="first")
    dup_count = int(dup_mask.sum())
    if dup_count > 0:
        pct = dup_count / n
        issues.append(QualityIssue(
            issue_id=str(uuid.uuid4()),
            issue_type=IssueType.DUPLICATE,
            severity=Severity.HIGH if pct > 0.05 else Severity.MEDIUM,
            column=None,
            affected_count=dup_count,
            total_count=n,
            pct_affected=round(pct * 100, 2),
            description=f"Se encontraron {dup_count} filas completamente duplicadas ({pct*100:.1f}%).",
            example=df[dup_mask].iloc[0].to_dict() if dup_count > 0 else None,
            suggested_action="Eliminar filas duplicadas",
            action_details={"rule": "drop_full_duplicates"},
        ))

    # ─── Duplicados por clave de negocio ───────────────────────────────────
    biz_keys = business_keys or rules.get("business_keys", [])
    valid_keys = [k for k in biz_keys if k in df.columns]
    if valid_keys:
        biz_dup_mask = df.duplicated(subset=valid_keys, keep="first")
        biz_dup_count = int(biz_dup_mask.sum())
        if biz_dup_count > 0:
            pct = biz_dup_count / n
            example = df[biz_dup_mask].iloc[0][valid_keys].to_dict() if biz_dup_count > 0 else None
            issues.append(QualityIssue(
                issue_id=str(uuid.uuid4()),
                issue_type=IssueType.DUPLICATE,
                severity=Severity.HIGH,
                column=None,
                affected_count=biz_dup_count,
                total_count=n,
                pct_affected=round(pct * 100, 2),
                description=(
                    f"{biz_dup_count} filas tienen la misma clave de negocio "
                    f"({', '.join(valid_keys)}) duplicada ({pct*100:.1f}%)."
                ),
                example=example,
                suggested_action="Revisar duplicados por clave de negocio",
                action_details={
                    "rule": "drop_business_key_duplicates",
                    "keys": valid_keys,
                },
            ))

    return issues


def detect_high_null_columns(
    df: pd.DataFrame,
    rules: dict = None,
) -> List[QualityIssue]:
    """
    Genera un issue por cada columna cuya tasa de nulos supera HIGH_NULL_THRESHOLD.
    """
    rules = rules or {}
    threshold = rules.get("high_null_threshold", config.HIGH_NULL_THRESHOLD)
    issues: List[QualityIssue] = []
    n = len(df)
    if n == 0:
        return issues

    for col in df.columns:
        null_pct = df[col].isna().sum() / n
        if null_pct >= threshold:
            issues.append(QualityIssue(
                issue_id=str(uuid.uuid4()),
                issue_type=IssueType.HIGH_NULL_COLUMN,
                severity=Severity.MEDIUM,
                column=col,
                affected_count=int(df[col].isna().sum()),
                total_count=n,
                pct_affected=round(null_pct * 100, 2),
                description=(
                    f"La columna '{col}' tiene {null_pct*100:.1f}% de valores nulos. "
                    f"Considera excluirla del reporte o investigar su origen."
                ),
                example=None,
                suggested_action="Excluir columna o investigar fuente de datos",
                action_details={"rule": "drop_high_null_column", "column": col},
            ))

    return issues
