"""
category_rules.py — Detecta inconsistencias categóricas mediante fuzzy matching.
Ejemplo: "Cardiología" vs "CARDIOLOGIA" vs "Cardio" → misma entidad.
"""

import uuid
import logging
from typing import Dict, List, Set, Tuple

import pandas as pd

import config
from core.models import QualityIssue, IssueType, Severity, ColumnType

logger = logging.getLogger(__name__)

try:
    from thefuzz import fuzz, process as fuzz_process
    _FUZZY_AVAILABLE = True
except ImportError:
    _FUZZY_AVAILABLE = False
    logger.warning("thefuzz no disponible. Detección categórica usará solo normalización simple.")


def detect_category_inconsistencies(
    df: pd.DataFrame,
    column_schemas: list,
    rules: dict = None,
) -> List[QualityIssue]:
    """
    Busca variantes de escritura en columnas categóricas.
    Solo analiza columnas con tipo CATEGORY y cardinalidad baja.
    """
    rules = rules or {}
    threshold = rules.get("fuzzy_threshold", config.FUZZY_CATEGORY_THRESHOLD)
    issues: List[QualityIssue] = []
    n = len(df)
    if n == 0:
        return issues

    cat_cols = [
        cs.name for cs in column_schemas
        if cs.inferred_type == ColumnType.CATEGORY and cs.name in df.columns
    ]

    for col in cat_cols:
        series = df[col].dropna().astype(str).str.strip()
        if series.empty:
            continue

        unique_vals = series.unique().tolist()
        if len(unique_vals) < 2:
            continue

        # Paso 1: Normalizar y agrupar variantes case/acento
        groups = _group_by_normalization(unique_vals)

        # Paso 2: Si fuzzy disponible, refinar los grupos restantes
        if _FUZZY_AVAILABLE and len(unique_vals) <= 200:
            groups = _refine_with_fuzzy(groups, threshold)

        # Construir lista de variantes detectadas
        variant_groups = [(canon, variants) for canon, variants in groups.items() if len(variants) > 1]
        if not variant_groups:
            continue

        # Contar filas afectadas (todas las que no son el valor canónico)
        affected_mask = pd.Series(False, index=df.index)
        mapping: Dict[str, str] = {}
        for canon, variants in variant_groups:
            for v in variants:
                if v != canon:
                    mapping[v] = canon
            non_canon = [v for v in variants if v != canon]
            if non_canon:
                affected_mask |= df[col].astype(str).str.strip().isin(non_canon)

        affected = int(affected_mask.sum())
        if affected == 0:
            continue

        pct = affected / n
        example_groups = [
            f"'{canon}' ← {variants}" for canon, variants in variant_groups[:3]
        ]

        issues.append(QualityIssue(
            issue_id=str(uuid.uuid4()),
            issue_type=IssueType.CATEGORY_INCONSISTENCY,
            severity=Severity.MEDIUM,
            column=col,
            affected_count=affected,
            total_count=n,
            pct_affected=round(pct * 100, 2),
            description=(
                f"'{col}' tiene variantes de escritura que representan el mismo valor. "
                f"Grupos detectados: {'; '.join(example_groups)}"
            ),
            example=example_groups[0] if example_groups else None,
            suggested_action="Normalizar al valor canónico (mayúsculas/acentos)",
            action_details={
                "rule": "normalize_category",
                "column": col,
                "mapping": mapping,
            },
        ))

    return issues


def _normalize_str(s: str) -> str:
    """Normalización simple: minúsculas, sin acentos."""
    s = s.lower().strip()
    for a, b in [("á","a"),("é","e"),("í","i"),("ó","o"),("ú","u"),("ü","u"),("ñ","n")]:
        s = s.replace(a, b)
    return s


def _group_by_normalization(values: List[str]) -> Dict[str, List[str]]:
    """Agrupa valores por su forma normalizada. El primer valor encontrado es canónico."""
    groups: Dict[str, List[str]] = {}
    norm_to_canon: Dict[str, str] = {}
    for v in values:
        norm = _normalize_str(v)
        if norm not in norm_to_canon:
            norm_to_canon[norm] = v
            groups[v] = [v]
        else:
            canon = norm_to_canon[norm]
            groups[canon].append(v)
    return groups


def _refine_with_fuzzy(groups: Dict[str, List[str]], threshold: int) -> Dict[str, List[str]]:
    """Fusiona grupos cuyo valor canónico tiene similitud ≥ threshold."""
    canons = list(groups.keys())
    merged: Set[str] = set()
    new_groups: Dict[str, List[str]] = {}

    for i, c1 in enumerate(canons):
        if c1 in merged:
            continue
        new_groups[c1] = list(groups[c1])
        for c2 in canons[i+1:]:
            if c2 in merged:
                continue
            score = fuzz.ratio(_normalize_str(c1), _normalize_str(c2))
            if score >= threshold:
                new_groups[c1].extend(groups[c2])
                merged.add(c2)

    return new_groups
