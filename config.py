"""
config.py — Configuración global de hospital_bi_cleaner.
Ajusta los valores de este archivo para adaptar las reglas de calidad
a las necesidades del Hospital Escandón sin modificar el código de los módulos.
"""

import os
from pathlib import Path

# ─── Directorios ──────────────────────────────────────────────────────────────
BASE_DIR     = Path(__file__).resolve().parent
REGISTRY_DIR = BASE_DIR / "registry"
SCHEMAS_DIR  = REGISTRY_DIR / "schemas"
CATALOGS_DIR = REGISTRY_DIR / "catalogs"
EXPORTS_DIR  = BASE_DIR / "exports"
DB_PATH      = REGISTRY_DIR / "schemas.db"

# Crear directorios si no existen
for _d in [REGISTRY_DIR, SCHEMAS_DIR, CATALOGS_DIR, EXPORTS_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ─── Reglas de calidad globales ────────────────────────────────────────────────
# Fecha mínima aceptable en cualquier campo de fecha
HOSPITAL_OPENING_DATE = "1990-01-01"

# Rango válido de edad en años
AGE_MIN = 0
AGE_MAX = 120

# Columnas donde los montos negativos SON válidos (descuentos, ajustes, etc.)
AMOUNT_NEGATIVE_ALLOWED_COLUMNS = [
    "descuento", "ajuste", "devolucion", "bonificacion",
    "nota_credito", "reembolso"
]

# Valores que se consideran "null disfrazado"
NULL_PLACEHOLDER_VALUES = [
    "N/A", "n/a", "NA", "N.A.", "N.A",
    "-", "--", "---",
    "null", "NULL", "Null", "none", "NONE", "None",
    "N/D", "n/d", "ND", "nd",
    "0000-00-00", "00/00/0000", "00-00-0000",
    "ninguno", "NINGUNO", "Ninguno",
    "sin dato", "Sin dato", "SIN DATO",
    "s/d", "S/D", "S/d",
    "desconocido", "DESCONOCIDO",
    "no aplica", "No aplica", "NO APLICA", "N/APLICA",
    "", " ",
]

# Umbral fuzzy: similitud ≥ FUZZY_CATEGORY_THRESHOLD → posible variante de escritura
FUZZY_CATEGORY_THRESHOLD = 88  # 0–100

# Porcentaje de nulos a partir del cual se alerta la columna completa
HIGH_NULL_THRESHOLD = 0.70  # 70 %

# Cardinalidad máxima para considerar una columna como "categórica"
MAX_CATEGORY_CARDINALITY = 50

# Número mínimo de filas para aplicar detección de outliers
MIN_ROWS_FOR_OUTLIER = 10

# ─── Ponderación del Quality Score (penalizaciones) ───────────────────────────
QUALITY_SCORE_PENALTIES = {
    "null_mandatory":          2.0,   # por cada punto % de nulos en col obligatoria
    "null_placeholder":        1.5,   # por cada punto % de placeholders
    "duplicate":               5.0,   # por cada punto % de duplicados
    "outlier":                 1.0,   # por cada punto % de outliers
    "category_inconsistency":  3.0,   # por cada punto % de filas con variante
    "type_inconsistency":      2.0,   # por cada punto % de valores mal tipados
    "orphan_record":           2.5,   # por cada punto % de huérfanos
    "schema_drift_missing":   10.0,   # por columna faltante respecto al madre
    "schema_drift_new":        5.0,   # por columna nueva no registrada
    "high_null_column":        3.0,   # por columna con > HIGH_NULL_THRESHOLD nulos
}

# ─── HTTP ─────────────────────────────────────────────────────────────────────
HTTP_TIMEOUT = 30  # segundos

# ─── Flask ────────────────────────────────────────────────────────────────────
SECRET_KEY = os.environ.get("SECRET_KEY", "hospital-escandón-bi-cleaner-2024")
DEBUG      = os.environ.get("DEBUG", "true").lower() == "true"

# ─── Áreas temáticas y palabras clave para inferencia automática ──────────────
AREA_KEYWORDS = {
    "medical": [
        "paciente", "consulta", "cita", "medico", "médico", "especialidad",
        "diagnostico", "diagnóstico", "cie", "alta", "ingreso", "urgencia",
        "subsecuente", "tratante", "servicio", "expediente", "folio",
        "no_show", "cancelada", "atendida",
    ],
    "financial": [
        "monto", "factura", "cobro", "pago", "saldo", "tarifa", "costo",
        "descuento", "bonificacion", "aseguradora", "efectivo", "tarjeta",
        "adeudo", "cargo", "abono", "precio", "importe", "total",
    ],
    "laboratory": [
        "laboratorio", "estudio", "muestra", "resultado", "referencia",
        "tat", "solicitud", "analisis", "análisis", "prueba", "reactivo",
        "hematologia", "quimica", "urocultivo", "cultivo",
    ],
    "imaging": [
        "imagen", "imagenologia", "imagenología", "modalidad", "radiologia",
        "radiología", "ultrasonido", "tomografia", "tomografía", "resonancia",
        "rayos", "equipo", "radiólogo", "radiologo", "reporte", "interpretacion",
    ],
    "process": [
        "tiempo", "espera", "duracion", "duración", "timestamp", "hora_inicio",
        "hora_fin", "ciclo", "etapa", "admision", "admisión", "proceso",
    ],
}
