"""
recommendation_exporter.py — Exporta el reporte de recomendaciones SQL
en formato Markdown y JSON.
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import config
from modules.m2_recommender import Recommendation, get_summary


def export_recommendations_json(
    recommendations: List[Recommendation],
    view_id: str,
    area: str,
    run_id: str = None,
) -> Path:
    run_id  = run_id or str(uuid.uuid4())[:8]
    ts      = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fname   = f"{view_id}_recommendations_{ts}.json"
    out     = config.EXPORTS_DIR / fname

    payload = {
        "view_id": view_id,
        "area": area,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": get_summary(recommendations),
        "recommendations": [r.to_dict() for r in recommendations],
    }
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return out


def export_recommendations_markdown(
    recommendations: List[Recommendation],
    view_id: str,
    area: str,
    run_id: str = None,
) -> Path:
    run_id = run_id or str(uuid.uuid4())[:8]
    ts     = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fname  = f"{view_id}_recommendations_{ts}.md"
    out    = config.EXPORTS_DIR / fname

    summary = get_summary(recommendations)
    lines = []

    lines.append(f"# Recomendaciones de Vistas SQL — `{view_id}`")
    lines.append(f"\n**Área:** {area} · **Generado:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
    lines.append("---\n")

    # Resumen ejecutivo
    lines.append("## Resumen")
    lines.append(f"- **Cobertura actual:** {summary['coverage_pct']}% de los campos ideales ya presentes en la vista")
    lines.append(f"- **Gaps detectados:** {summary['gaps']} campos faltantes")
    lines.append(f"  - 🔴 Alta prioridad: {summary['gaps_alta']}")
    lines.append(f"  - 🟡 Media prioridad: {summary['gaps_media']}")
    lines.append(f"  - 🔵 Baja prioridad: {summary['gaps_baja']}")
    lines.append("")

    # Queries SQL de catálogo sugeridas (si área es financial)
    if area == "financial":
        lines.append("## Queries SQL sugeridas para catálogos")
        lines.append("```sql")
        lines.append("-- Tabla de formas de pago")
        lines.append("ALTER VIEW vw_facturacion ADD forma_pago NVARCHAR(50);")
        lines.append("-- Monto cobrado vs facturado (campo calculado)")
        lines.append("-- monto_cobrado = SUM(pagos) WHERE id_factura = f.id_factura")
        lines.append("```")
        lines.append("")

    # Gaps por prioridad
    for priority, icon in [("Alta", "🔴"), ("Media", "🟡"), ("Baja", "🔵")]:
        gaps = [r for r in recommendations if not r.present and r.priority == priority]
        if not gaps:
            continue
        lines.append(f"## {icon} Campos faltantes — Prioridad {priority}")
        lines.append("")
        lines.append("| Campo sugerido | Tabla/vista probable | Pregunta de negocio | KPI habilitado |")
        lines.append("|----------------|---------------------|---------------------|----------------|")
        for r in gaps:
            lines.append(f"| `{r.field}` | `{r.probable_table}` | {r.business_question} | {r.kpi} |")
        lines.append("")

    # Campos ya presentes
    present = [r for r in recommendations if r.present]
    if present:
        lines.append("## ✅ Campos ya presentes en la vista")
        lines.append("")
        lines.append("| Campo | KPI que ya habilita |")
        lines.append("|-------|---------------------|")
        for r in present:
            lines.append(f"| `{r.field}` | {r.kpi} |")
        lines.append("")

    lines.append("---")
    lines.append("*Generado por BI Cleaner — Hospital Fundación María Ana Mier de Escandón I.A.P.*")

    out.write_text("\n".join(lines), encoding="utf-8")
    return out
