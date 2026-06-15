"""
range_rules.py — Detecta outliers y valores fuera de rango para:
  - Edades (0–120)
  - Montos negativos donde no deberían existir
  - Fechas antes de apertura del hospital o en el futuro
  - Outliers estadísticos (IQR) en columnas numéricas
"""

import uuid
import logging
from datetime import date, datetime
from typing import List

import pandas as pd
import numpy as np

import config
from core.models import QualityIssue, IssueType, Severity, ColumnType

logger = logging.getLogger(__name__)

_AGE_HINT = {"edad", "age", "anos", "años"}
_OPENING   = pd.Timestamp(config.HOSPITAL_OPENING_DATE)
_TODAY     = pd.Timestamp(date.today())


def detect_out_of_range(
    df: pd.DataFrame,
    column_schemas: list,
    rules: dict = None,
) -> List[QualityIssue]:
    rules = rules or {}
    issues: List[QualityIssue] = []
    n = len(df)
    if n < config.MIN_ROWS_FOR_OUTLIER or n == 0:
        return issues

    negative_allowed = set(rules.get(
        "amount_negative_allowed",
        config.AMOUNT_NEGATIVE_ALLOWED_COLUMNS
    ))

    for cs in column_schemas:
        col = cs.name
        if col not in df.columns:
            continue

        # ─── Edad ─────────────────────────────────────────────────────────
        if any(h in col.lower() for h in _AGE_HINT) and cs.inferred_type in (ColumnType.NUMERIC, ColumnType.UNKNOWN):
            num = pd.to_numeric(df[col], errors="coerce")
            bad = num[(num < config.AGE_MIN) | (num > config.AGE_MAX)]
            if not bad.empty:
                issues.append(_make_issue(
                    col=col, affected=len(bad), total=n,
                    desc=f"'{col}' tiene {len(bad)} edades fuera del rango válido ({config.AGE_MIN}–{config.AGE_MAX} años).",
                    example=bad.iloc[0],
                    action="Marcar para revisión manual",
                    action_details={"rule": "flag_invalid_age", "column": col,
                                    "min": config.AGE_MIN, "max": config.AGE_MAX},
                    severity=Severity.HIGH,
                ))

        # ─── Montos negativos ──────────────────────────────────────────────
        if cs.inferred_type == ColumnType.AMOUNT:
            col_lower = col.lower()
            if not any(allowed in col_lower for allowed in negative_allowed):
                cleaned = df[col].astype(str).str.replace(r"[\$,\s]", "", regex=True)
                num = pd.to_numeric(cleaned, errors="coerce")
                bad = num[num < 0]
                if not bad.empty:
                    issues.append(_make_issue(
                        col=col, affected=len(bad), total=n,
                        desc=f"'{col}' tiene {len(bad)} montos negativos inesperados.",
                        example=bad.iloc[0],
                        action="Marcar para revisión manual",
                        action_details={"rule": "flag_negative_amount", "column": col},
                        severity=Severity.MEDIUM,
                    ))

        # ─── Fechas fuera de rango ─────────────────────────────────────────
        if cs.inferred_type == ColumnType.DATE:
            parsed = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
            too_old  = parsed[parsed < _OPENING]
            future   = parsed[parsed > _TODAY]
            if not too_old.empty:
                issues.append(_make_issue(
                    col=col, affected=len(too_old), total=n,
                    desc=f"'{col}' tiene {len(too_old)} fechas anteriores a la apertura del hospital ({config.HOSPITAL_OPENING_DATE}).",
                    example=str(too_old.iloc[0].date()) if not too_old.empty else None,
                    action="Marcar para revisión manual",
                    action_details={"rule": "flag_date_too_old", "column": col,
                                    "min_date": config.HOSPITAL_OPENING_DATE},
                    severity=Severity.MEDIUM,
                ))
            if not future.empty:
                issues.append(_make_issue(
                    col=col, affected=len(future), total=n,
                    desc=f"'{col}' tiene {len(future)} fechas en el futuro (posteriores a hoy).",
                    example=str(future.iloc[0].date()) if not future.empty else None,
                    action="Marcar para revisión manual",
                    action_details={"rule": "flag_future_date", "column": col},
                    severity=Severity.MEDIUM,
                ))

        # ─── Outliers estadísticos (IQR) para numéricos ────────────────────
        if cs.inferred_type == ColumnType.NUMERIC and cs.inferred_type not in (ColumnType.DATE,):
            try:
                col_lower = col.lower()
                if any(h in col_lower for h in _AGE_HINT):
                    continue  # ya cubierto arriba
                num = pd.to_numeric(df[col], errors="coerce").dropna()
                if len(num) < config.MIN_ROWS_FOR_OUTLIER:
                    continue
                q1, q3 = num.quantile(0.25), num.quantile(0.75)
                iqr = q3 - q1
                if iqr == 0:
                    continue
                lower_fence = q1 - 3.0 * iqr
                upper_fence = q3 + 3.0 * iqr
                outliers = num[(num < lower_fence) | (num > upper_fence)]
                if not outliers.empty and len(outliers) / n <= 0.05:  # máx 5% para no spam
                    issues.append(_make_issue(
                        col=col, affected=len(outliers), total=n,
                        desc=(
                            f"'{col}' tiene {len(outliers)} outliers estadísticos "
                            f"(fuera de [{lower_fence:.2f}, {upper_fence:.2f}] — IQR×3)."
                        ),
                        example=float(outliers.iloc[0]),
                        action="Revisar manualmente (posibles errores de captura)",
                        action_details={"rule": "flag_outlier", "column": col,
                                        "lower": lower_fence, "upper": upper_fence},
                        severity=Severity.LOW,
                    ))
            except Exception:
                pass

    return issues


def _make_issue(*, col, affected, total, desc, example, action, action_details, severity):
    return QualityIssue(
        issue_id=str(uuid.uuid4()),
        issue_type=IssueType.OUT_OF_RANGE,
        severity=severity,
        column=col,
        affected_count=affected,
        total_count=total,
        pct_affected=round(affected / total * 100, 2),
        description=desc,
        example=example,
        suggested_action=action,
        action_details=action_details,
    )
