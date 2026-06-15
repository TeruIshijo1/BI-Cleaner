"""
models.py — Dataclasses centrales de hospital_bi_cleaner.
Toda la capa de reglas, módulos y exporters opera sobre estos tipos.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ─── Constantes de estado / tipo ──────────────────────────────────────────────

class IssueType:
    NULL_PLACEHOLDER       = "null_placeholder"
    DUPLICATE              = "duplicate"
    TYPE_INCONSISTENCY     = "type_inconsistency"
    CATEGORY_INCONSISTENCY = "category_inconsistency"
    OUT_OF_RANGE           = "out_of_range"
    ORPHAN_RECORD          = "orphan_record"
    HIGH_NULL_COLUMN       = "high_null_column"
    SCHEMA_DRIFT           = "schema_drift"


class Severity:
    HIGH   = "high"
    MEDIUM = "medium"
    LOW    = "low"


class IssueStatus:
    PENDING  = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ColumnType:
    DATE     = "date"
    AMOUNT   = "amount"
    ID       = "id"
    CATEGORY = "category"
    TEXT     = "text"
    NUMERIC  = "numeric"
    BOOLEAN  = "boolean"
    UNKNOWN  = "unknown"


class AreaType:
    MEDICAL   = "medical"
    FINANCIAL = "financial"
    LABORATORY = "laboratory"
    IMAGING   = "imaging"
    PROCESS   = "process"
    AUTO      = "auto"


# ─── Schema de columna individual ─────────────────────────────────────────────

@dataclass
class ColumnSchema:
    name: str
    inferred_type: str          # ColumnType.*
    is_nullable: bool = True
    is_business_key: bool = False
    null_pct: float = 0.0
    unique_count: int = 0
    sample_values: List[Any] = field(default_factory=list)
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None
    top_values: List[Any] = field(default_factory=list)  # top 5 frecuentes

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "inferred_type": self.inferred_type,
            "is_nullable": self.is_nullable,
            "is_business_key": self.is_business_key,
            "null_pct": round(self.null_pct, 4),
            "unique_count": self.unique_count,
            "sample_values": [str(v) for v in self.sample_values],
            "min_value": str(self.min_value) if self.min_value is not None else None,
            "max_value": str(self.max_value) if self.max_value is not None else None,
            "top_values": [str(v) for v in self.top_values],
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "ColumnSchema":
        return cls(
            name=d["name"],
            inferred_type=d.get("inferred_type", ColumnType.UNKNOWN),
            is_nullable=d.get("is_nullable", True),
            is_business_key=d.get("is_business_key", False),
            null_pct=d.get("null_pct", 0.0),
            unique_count=d.get("unique_count", 0),
            sample_values=d.get("sample_values", []),
            min_value=d.get("min_value"),
            max_value=d.get("max_value"),
            top_values=d.get("top_values", []),
        )


# ─── Issue de calidad individual ──────────────────────────────────────────────

@dataclass
class QualityIssue:
    issue_id: str
    issue_type: str             # IssueType.*
    severity: str               # Severity.*
    column: Optional[str]       # None = issue de fila completa (duplicado, drift)
    affected_count: int
    total_count: int
    pct_affected: float
    description: str            # texto legible para la UI
    example: Any                # ejemplo representativo del problema
    suggested_action: str       # texto corto: "Eliminar", "Imputar con mediana", etc.
    action_details: Dict[str, Any]  # params para el cleaner
    status: str = IssueStatus.PENDING

    def to_dict(self) -> Dict:
        return {
            "issue_id": self.issue_id,
            "issue_type": self.issue_type,
            "severity": self.severity,
            "column": self.column,
            "affected_count": self.affected_count,
            "total_count": self.total_count,
            "pct_affected": round(self.pct_affected, 2),
            "description": self.description,
            "example": str(self.example) if self.example is not None else None,
            "suggested_action": self.suggested_action,
            "action_details": self.action_details,
            "status": self.status,
        }


# ─── Reporte de calidad completo ──────────────────────────────────────────────

@dataclass
class QualityReport:
    run_id: str
    view_id: str
    run_at: str
    mode: str                           # "discovery" | "validated"
    source: str                         # ruta archivo o URL
    total_rows: int
    total_columns: int
    issues: List[QualityIssue]
    quality_score: float                # 0–100
    schema_drift: List[Dict]            # lista de drift items (si validated mode)
    column_schemas: List[ColumnSchema] = field(default_factory=list)
    area: str = AreaType.AUTO

    @property
    def issues_by_severity(self) -> Dict[str, List[QualityIssue]]:
        result: Dict[str, List[QualityIssue]] = {"high": [], "medium": [], "low": []}
        for issue in self.issues:
            result.setdefault(issue.severity, []).append(issue)
        return result

    @property
    def pending_issues(self) -> List[QualityIssue]:
        return [i for i in self.issues if i.status == IssueStatus.PENDING]

    @property
    def approved_issues(self) -> List[QualityIssue]:
        return [i for i in self.issues if i.status == IssueStatus.APPROVED]

    def to_dict(self) -> Dict:
        return {
            "run_id": self.run_id,
            "view_id": self.view_id,
            "run_at": self.run_at,
            "mode": self.mode,
            "source": self.source,
            "total_rows": self.total_rows,
            "total_columns": self.total_columns,
            "quality_score": round(self.quality_score, 1),
            "area": self.area,
            "issues": [i.to_dict() for i in self.issues],
            "schema_drift": self.schema_drift,
            "column_schemas": [c.to_dict() for c in self.column_schemas],
        }


# ─── Definición de vista registrada ───────────────────────────────────────────

@dataclass
class ViewSchema:
    view_id: str
    display_name: str
    area: str
    endpoint_url: Optional[str] = None
    mother_json_path: Optional[str] = None
    columns_schema: Dict[str, Dict] = field(default_factory=dict)  # col → ColumnSchema dict
    business_keys: List[str] = field(default_factory=list)
    catalog_refs: Dict[str, str] = field(default_factory=dict)     # col → catalog_id
    quality_rules: Dict[str, Any] = field(default_factory=dict)    # overrides de config
    created_at: str = ""
    updated_at: str = ""
