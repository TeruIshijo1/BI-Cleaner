"""
m1_profiler.py — Módulo 1: orquesta todas las reglas de calidad
y genera el QualityReport completo (Discovery Mode).
"""

import uuid
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

import pandas as pd

import config
from core.models import QualityIssue, QualityReport, IssueType, Severity, ColumnType
from core.schema_detector import detect_schema, infer_area, detect_schema_drift, apply_registered_types
from rules.null_rules       import detect_nulls
from rules.type_rules       import detect_type_inconsistencies
from rules.category_rules   import detect_category_inconsistencies
from rules.range_rules      import detect_out_of_range
from rules.duplicate_rules  import detect_duplicates, detect_high_null_columns

logger = logging.getLogger(__name__)


def profile(
    df: pd.DataFrame,
    *,
    view_id: str = "unknown",
    source: str = "",
    business_keys: List[str] = None,
    registered_schema: Optional[Dict] = None,
    rules: Dict = None,
) -> QualityReport:
    """
    Ejecuta el pipeline completo de perfilado sobre el DataFrame.

    Parámetros:
        df               : Dataset a analizar.
        view_id          : Identificador de la vista (nombre del endpoint/archivo).
        source           : Ruta o URL de origen (para el reporte).
        business_keys    : Columnas que forman la clave de negocio para dedup.
        registered_schema: Si existe, activa Validated Mode (compara schema).
        rules            : Overrides de reglas de la vista (desde ViewSchema.quality_rules).

    Retorna:
        QualityReport con todos los issues detectados y el quality score.
    """
    rules      = rules or {}
    run_id     = str(uuid.uuid4())
    run_at     = datetime.now(timezone.utc).isoformat()
    n          = len(df)
    mode       = "validated" if registered_schema else "discovery"

    logger.info("Iniciando perfilado [%s] — view=%s, filas=%d", mode, view_id, n)

    # ── 1. Inferir schema de columnas ──────────────────────────────────────
    column_schemas = detect_schema(df)
    area           = infer_area(df)

    # ── 2. Schema drift & Validated Types (solo en validated mode) ─────────
    drift: List[Dict] = []
    if registered_schema:
        drift = detect_schema_drift(df.columns.tolist(), registered_schema)
        column_schemas = apply_registered_types(column_schemas, registered_schema)

    # ── 3. Aplicar todas las reglas ────────────────────────────────────────
    all_issues: List[QualityIssue] = []

    all_issues.extend(detect_nulls(df, rules))
    all_issues.extend(detect_type_inconsistencies(df, column_schemas))
    all_issues.extend(detect_category_inconsistencies(df, column_schemas, rules))
    all_issues.extend(detect_out_of_range(df, column_schemas, rules))
    all_issues.extend(detect_duplicates(df, business_keys or [], rules))
    all_issues.extend(detect_high_null_columns(df, rules))

    # Agregar drift como issues informativos
    for d in drift:
        sev = Severity.HIGH if d["type"] == "missing_column" else Severity.MEDIUM
        all_issues.append(QualityIssue(
            issue_id=str(uuid.uuid4()),
            issue_type=IssueType.SCHEMA_DRIFT,
            severity=sev,
            column=d["column"],
            affected_count=0,
            total_count=n,
            pct_affected=0.0,
            description=d["detail"],
            example=None,
            suggested_action="Revisar y actualizar el schema registrado" if d["type"] == "new_column"
                             else "Verificar si la columna fue eliminada de la vista SQL",
            action_details={"rule": "schema_drift", "drift_type": d["type"], "column": d["column"]},
        ))

    # ── 4. Calcular quality score ──────────────────────────────────────────
    quality_score = _compute_score(all_issues, drift, n)

    logger.info(
        "Perfilado completado: %d issues, score=%.1f",
        len(all_issues), quality_score
    )

    return QualityReport(
        run_id=run_id,
        view_id=view_id,
        run_at=run_at,
        mode=mode,
        source=source,
        total_rows=n,
        total_columns=len(df.columns),
        issues=all_issues,
        quality_score=quality_score,
        schema_drift=drift,
        column_schemas=column_schemas,
        area=area,
    )


def _compute_score(
    issues: List[QualityIssue],
    drift: List[Dict],
    n: int,
) -> float:
    """
    Calcula un score 0–100 aplicando penalizaciones ponderadas.
    """
    penalties = config.QUALITY_SCORE_PENALTIES
    deduction = 0.0

    for issue in issues:
        pct = issue.pct_affected  # ya en %

        if issue.issue_type == IssueType.NULL_PLACEHOLDER:
            deduction += pct * penalties.get("null_placeholder", 1.5) * 0.01

        elif issue.issue_type == IssueType.DUPLICATE:
            deduction += pct * penalties.get("duplicate", 5.0) * 0.01

        elif issue.issue_type == IssueType.TYPE_INCONSISTENCY:
            deduction += pct * penalties.get("type_inconsistency", 2.0) * 0.01

        elif issue.issue_type == IssueType.CATEGORY_INCONSISTENCY:
            deduction += pct * penalties.get("category_inconsistency", 3.0) * 0.01

        elif issue.issue_type == IssueType.OUT_OF_RANGE:
            deduction += pct * penalties.get("outlier", 1.0) * 0.01

        elif issue.issue_type == IssueType.HIGH_NULL_COLUMN:
            deduction += penalties.get("high_null_column", 3.0) * 0.01

        elif issue.issue_type == IssueType.SCHEMA_DRIFT:
            if issue.action_details.get("drift_type") == "missing_column":
                deduction += penalties.get("schema_drift_missing", 10.0) * 0.01
            else:
                deduction += penalties.get("schema_drift_new", 5.0) * 0.01

    score = max(0.0, min(100.0, (1.0 - deduction) * 100))
    return round(score, 1)
