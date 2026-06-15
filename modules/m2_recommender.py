"""
m2_recommender.py — Módulo 2: Recomendaciones de campos SQL adicionales.

Para cada área temática define un "template ideal" de columnas.
Compara las columnas presentes en el dataset contra el template
y genera recomendaciones priorizadas para enriquecer las vistas SQL.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


# ─── Dataclass de recomendación ───────────────────────────────────────────────

@dataclass
class Recommendation:
    field: str                   # nombre del campo sugerido
    probable_table: str          # tabla/vista probable en VRTCL
    business_question: str       # pregunta de negocio que responde
    kpi: str                     # KPI que habilita
    priority: str                # "Alta" | "Media" | "Baja"
    area: str                    # área temática
    present: bool = False        # True si el campo YA existe en el dataset
    notes: str = ""              # notas adicionales

    def to_dict(self) -> Dict:
        return {
            "field": self.field,
            "probable_table": self.probable_table,
            "business_question": self.business_question,
            "kpi": self.kpi,
            "priority": self.priority,
            "area": self.area,
            "present": self.present,
            "notes": self.notes,
        }


# ─── Templates ideales por área ────────────────────────────────────────────────
# Cada entrada es una lista de Recommendation con present=False (gap por defecto).
# El recomendador ajustará present=True si el campo ya existe.

_TEMPLATES: Dict[str, List[Recommendation]] = {

    "medical": [
        Recommendation("timestamp_registro",        "Consultas / Citas",     "¿A qué hora se registró el paciente?",                         "Tiempo de check-in promedio",              "Alta",  "medical"),
        Recommendation("timestamp_inicio_consulta", "Consultas / Citas",     "¿Cuánto tiempo esperó el paciente antes de ser atendido?",      "Tiempo de espera promedio por especialidad","Alta",  "medical"),
        Recommendation("timestamp_fin_consulta",    "Consultas / Citas",     "¿Cuánto duró la consulta?",                                    "Duración media de consulta",               "Alta",  "medical"),
        Recommendation("timestamp_alta",            "Consultas / Citas",     "¿A qué hora se dio de alta al paciente?",                      "Tiempo total en instalaciones",            "Media", "medical"),
        Recommendation("tipo_consulta",             "Consultas / Citas",     "¿Es primera vez, subsecuente o urgencia?",                     "Mix de demanda por tipo",                  "Alta",  "medical"),
        Recommendation("estatus_cita",              "Consultas / Citas",     "¿La cita fue atendida, cancelada o no-show?",                  "Tasa de inasistencia (no-show rate)",      "Alta",  "medical"),
        Recommendation("diagnostico_cie10",         "Consultas / Diagnósticos","¿Cuáles son los diagnósticos más frecuentes?",               "Mix de casos CIE-10, top diagnósticos",    "Alta",  "medical"),
        Recommendation("id_medico_tratante",        "Médicos",               "¿Qué médico atendió al paciente?",                            "Productividad médica individual",          "Alta",  "medical"),
        Recommendation("id_especialidad",           "Especialidades",        "¿Qué especialidad atendió más consultas?",                    "Demanda por especialidad",                 "Alta",  "medical"),
        Recommendation("nombre_especialidad",       "Especialidades",        "¿Cuáles son las especialidades con mayor demanda?",           "Ranking de especialidades",                "Media", "medical"),
        Recommendation("edad_paciente",             "Pacientes",             "¿Cuál es el perfil de edad de los pacientes atendidos?",      "Segmentación demográfica por edad",        "Media", "medical"),
        Recommendation("sexo_paciente",             "Pacientes",             "¿Cuál es la distribución por sexo?",                         "Segmentación por sexo",                    "Media", "medical"),
        Recommendation("municipio_paciente",        "Pacientes",             "¿De dónde vienen los pacientes?",                            "Área de influencia geográfica",            "Baja",  "medical"),
        Recommendation("id_aseguradora",            "Aseguradoras / Pagadores","¿Qué aseguradoras cubren a los pacientes?",                "Mix de pagadores",                         "Media", "medical"),
        Recommendation("motivo_cancelacion",        "Consultas / Citas",     "¿Por qué se cancelan las citas?",                            "Análisis de causas de cancelación",        "Baja",  "medical"),
    ],

    "financial": [
        Recommendation("monto_facturado",           "Facturación",           "¿Cuánto se facturó en el período?",                          "Ingresos facturados totales / por día",    "Alta",  "financial"),
        Recommendation("monto_cobrado",             "Cobros / Pagos",        "¿Cuánto se cobró efectivamente?",                            "Ingresos cobrados vs facturados",          "Alta",  "financial"),
        Recommendation("saldo_pendiente",           "Cuentas por Cobrar",    "¿Cuánto está pendiente de cobro?",                           "Cartera vencida / cuentas por cobrar",     "Alta",  "financial"),
        Recommendation("forma_pago",                "Cobros / Pagos",        "¿Cómo pagaron los pacientes?",                               "Mix de pagadores: efectivo/tarjeta/seguro","Alta",  "financial"),
        Recommendation("id_aseguradora",            "Aseguradoras",          "¿Qué aseguradoras generan más ingresos?",                    "Ingresos por aseguradora",                 "Alta",  "financial"),
        Recommendation("costo_servicio",            "Servicios / Tarifas",   "¿Cuál es el costo real del servicio prestado?",              "Margen de contribución por servicio",      "Alta",  "financial"),
        Recommendation("tarifa_cobrada",            "Tarifas",               "¿Cuánto se cobró por el servicio?",                          "Precio promedio de venta",                 "Alta",  "financial"),
        Recommendation("descuento_aplicado",        "Facturación",           "¿Qué descuentos se otorgaron y por qué?",                    "Fuga de ingresos por descuentos",          "Alta",  "financial"),
        Recommendation("motivo_descuento",          "Facturación",           "¿Cuál es la razón del descuento?",                           "Análisis de política de descuentos",       "Media", "financial"),
        Recommendation("fecha_pago",                "Cobros / Pagos",        "¿Cuándo se realizó el pago?",                                "Días promedio de cobro (DSO)",             "Alta",  "financial"),
        Recommendation("fecha_vencimiento",         "Cuentas por Cobrar",    "¿Cuándo vence la cuenta?",                                   "Antigüedad de cartera",                    "Media", "financial"),
        Recommendation("numero_factura",            "Facturación",           "¿Cuál es el folio fiscal de la transacción?",                "Trazabilidad fiscal",                      "Alta",  "financial"),
        Recommendation("tipo_comprobante",          "Facturación",           "¿Es factura, nota de cargo, nota de crédito?",               "Mix de comprobantes emitidos",             "Media", "financial"),
        Recommendation("id_servicio",               "Servicios",             "¿Qué servicio generó el cargo?",                            "Ingresos por tipo de servicio",            "Alta",  "financial"),
        Recommendation("regimen_fiscal",            "Facturación / SAT",     "¿Bajo qué régimen fiscal se emitió?",                        "Cumplimiento fiscal y SAT",                "Baja",  "financial"),
    ],

    "laboratory": [
        Recommendation("tipo_estudio",              "Estudios / Catálogo",   "¿Qué tipo de estudio se solicitó?",                          "Volumen por tipo de estudio",              "Alta",  "laboratory"),
        Recommendation("fecha_solicitud",           "Órdenes Lab",           "¿Cuándo se solicitó el estudio?",                            "Backlog de solicitudes pendientes",        "Alta",  "laboratory"),
        Recommendation("fecha_toma_muestra",        "Órdenes Lab",           "¿Cuándo se tomó la muestra?",                                "Tiempo solicitud → toma de muestra",       "Alta",  "laboratory"),
        Recommendation("fecha_entrega_resultado",   "Resultados",            "¿Cuándo estuvo listo el resultado?",                         "TAT (Turn-Around Time) de laboratorio",   "Alta",  "laboratory"),
        Recommendation("resultado_en_rango",        "Resultados",            "¿El resultado está dentro del rango normal?",                "Tasa de resultados anormales (alertas)",   "Alta",  "laboratory"),
        Recommendation("repeticion_estudio",        "Resultados / Calidad",  "¿Es una repetición de un estudio previo?",                   "Tasa de repetición / error de pre-analítica","Media","laboratory"),
        Recommendation("motivo_repeticion",         "Resultados / Calidad",  "¿Por qué se repitió el estudio?",                           "Análisis de causas raíz de repeticiones",  "Media", "laboratory"),
        Recommendation("id_laboratorista",          "Personal Lab",          "¿Quién procesó la muestra?",                                 "Productividad y carga de trabajo",         "Baja",  "laboratory"),
        Recommendation("id_equipo_analisis",        "Equipos Lab",           "¿Qué equipo analizó la muestra?",                           "Utilización de equipos de laboratorio",    "Baja",  "laboratory"),
        Recommendation("id_medico_solicitante",     "Médicos",               "¿Qué médico solicitó el estudio?",                          "Médicos que más solicitan estudios",       "Media", "laboratory"),
        Recommendation("estado_resultado",          "Resultados",            "¿El resultado está pendiente, parcial o completo?",          "Estudios pendientes en tiempo real",       "Alta",  "laboratory"),
        Recommendation("costo_estudio",             "Tarifas",               "¿Cuánto costó el estudio?",                                 "Ingresos de laboratorio por tipo",         "Media", "laboratory"),
    ],

    "imaging": [
        Recommendation("modalidad",                 "Estudios Imagen",       "¿Qué tipo de estudio de imagen se realizó?",                 "Volumen por modalidad (RX, TAC, US, RM)",  "Alta",  "imaging"),
        Recommendation("id_equipo",                 "Equipos Imagen",        "¿Qué equipo realizó el estudio?",                           "Utilización y disponibilidad de equipos",  "Alta",  "imaging"),
        Recommendation("fecha_estudio",             "Estudios Imagen",       "¿Cuándo se realizó el estudio?",                            "Volumen diario / semanal de estudios",     "Alta",  "imaging"),
        Recommendation("fecha_reporte",             "Reportes Imagen",       "¿Cuándo entregó el radiólogo el reporte?",                  "TAT de interpretación radiológica",        "Alta",  "imaging"),
        Recommendation("id_radiologo",              "Personal Imagen",       "¿Quién interpretó el estudio?",                             "Productividad del radiólogo",              "Alta",  "imaging"),
        Recommendation("hallazgos_relevantes",      "Reportes Imagen",       "¿El estudio tiene hallazgos clínicos relevantes?",           "Tasa de estudios con hallazgos positivos", "Media", "imaging"),
        Recommendation("tipo_urgencia_estudio",     "Estudios Imagen",       "¿Es un estudio urgente o programado?",                      "Mezcla urgente vs programado",             "Media", "imaging"),
        Recommendation("id_medico_solicitante",     "Médicos",               "¿Qué médico solicitó el estudio de imagen?",                "Médicos que más generan estudios imagen",  "Baja",  "imaging"),
        Recommendation("costo_estudio",             "Tarifas",               "¿Cuánto costó el estudio de imagen?",                       "Ingresos de imagenología por modalidad",   "Media", "imaging"),
        Recommendation("contraste_utilizado",       "Estudios Imagen",       "¿Se usó medio de contraste?",                               "Consumo y costo de contraste",             "Baja",  "imaging"),
    ],

    "process": [
        Recommendation("timestamp_admision",        "Admisión",              "¿Cuándo inició el proceso en admisión?",                     "Tiempo total del proceso end-to-end",      "Alta",  "process"),
        Recommendation("timestamp_inicio_consulta", "Consultas",             "¿Cuándo inició la consulta médica?",                         "Tiempo de espera en sala",                 "Alta",  "process"),
        Recommendation("timestamp_fin_consulta",    "Consultas",             "¿Cuándo terminó la consulta?",                               "Duración media de consulta",               "Alta",  "process"),
        Recommendation("timestamp_orden_lab",       "Órdenes Lab",           "¿Cuándo se generó la orden de laboratorio?",                 "Tiempo consulta → orden lab",              "Alta",  "process"),
        Recommendation("timestamp_resultado_lab",   "Resultados Lab",        "¿Cuándo estuvo disponible el resultado?",                    "TAT de laboratorio en contexto del proceso","Alta", "process"),
        Recommendation("timestamp_alta",            "Alta / Egresos",        "¿Cuándo se dio de alta al paciente?",                        "Tiempo total en instalaciones (LOS)",      "Alta",  "process"),
        Recommendation("tiempo_espera_min",         "KPIs Proceso",          "¿Cuánto esperó el paciente? (calculado)",                    "Tiempo de espera promedio por turno",      "Alta",  "process"),
        Recommendation("tiempo_consulta_min",       "KPIs Proceso",          "¿Cuánto duró la consulta? (calculado)",                      "Duración media de consulta por especialidad","Alta","process"),
        Recommendation("estatus_proceso",           "Consultas / Procesos",  "¿En qué etapa del proceso está el paciente ahora?",          "Dashboard de pacientes en tiempo real",    "Alta",  "process"),
        Recommendation("hora_cita_agendada",        "Citas / Agenda",        "¿A qué hora estaba agendada la cita?",                       "Puntualidad: cita agendada vs hora real",  "Media", "process"),
        Recommendation("cuello_botella",            "Análisis Proceso",      "¿En qué etapa se acumula más tiempo de espera?",            "Identificación de cuellos de botella",     "Media", "process"),
    ],
}


# ─── Función principal ────────────────────────────────────────────────────────

def generate_recommendations(
    columns: List[str],
    area: str,
) -> List[Recommendation]:
    """
    Compara las columnas del dataset con el template ideal del área.
    Retorna la lista completa de recomendaciones, marcando `present=True`
    en los campos que ya existen en el dataset.

    Si el área es 'auto' o no tiene template, combina los templates de
    todas las áreas y usa sólo las recomendaciones de Alta prioridad.
    """
    cols_lower = {c.lower().strip() for c in columns}

    if area in _TEMPLATES:
        template = _TEMPLATES[area]
    else:
        # Auto: tomar Alta prioridad de todos los templates
        template = [r for recs in _TEMPLATES.values() for r in recs if r.priority == "Alta"]

    result = []
    for rec in template:
        # Verificar si el campo ya existe (comparación fuzzy simple)
        is_present = _col_present(rec.field, cols_lower)
        import copy
        r = copy.copy(rec)
        r.present = is_present
        result.append(r)

    # Ordenar: gaps primero, luego por prioridad
    priority_order = {"Alta": 0, "Media": 1, "Baja": 2}
    result.sort(key=lambda r: (r.present, priority_order.get(r.priority, 9)))
    return result


def get_summary(recommendations: List[Recommendation]) -> Dict:
    """Estadísticas rápidas del reporte de recomendaciones."""
    gaps  = [r for r in recommendations if not r.present]
    pres  = [r for r in recommendations if r.present]
    return {
        "total":         len(recommendations),
        "gaps":          len(gaps),
        "present":       len(pres),
        "gaps_alta":     sum(1 for r in gaps if r.priority == "Alta"),
        "gaps_media":    sum(1 for r in gaps if r.priority == "Media"),
        "gaps_baja":     sum(1 for r in gaps if r.priority == "Baja"),
        "coverage_pct":  round(len(pres) / len(recommendations) * 100, 1) if recommendations else 0,
    }


def _col_present(field: str, cols_lower: set) -> bool:
    """Verifica si el campo (o una variante razonable) existe en el dataset."""
    field_l = field.lower()
    if field_l in cols_lower:
        return True
    # Buscar por partes del nombre (ej. "timestamp_inicio" → "hora_inicio")
    parts = field_l.split("_")
    for col in cols_lower:
        col_parts = col.split("_")
        # Si comparten ≥ 2 palabras relevantes (no genéricas)
        shared = set(parts) & set(col_parts) - {"id", "fecha", "nombre", "tipo", "estado"}
        if len(shared) >= 2:
            return True
    return False
