"""
app.py — Punto de entrada Flask de hospital_bi_cleaner.
Define todas las rutas de la aplicación.
"""

import io
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from flask import (
    Flask, flash, jsonify, redirect, render_template,
    request, send_file, session, url_for,
)

import config
from core import schema_registry, catalog_manager
from core.loader import load_from_file, load_from_endpoint
from core.models import ViewSchema, IssueStatus, AreaType
from core.schema_detector import detect_schema, infer_area
from modules.m1_profiler import profile
from modules.m1_cleaner import apply_approved
from exporters.json_exporter import export_json
from exporters.csv_exporter import export_csv
from exporters.report_exporter import export_report_json
from exporters.recommendation_exporter import (
    export_recommendations_json,
    export_recommendations_markdown,
)
from modules.m2_recommender import generate_recommendations, get_summary as rec_summary

# ─── Configuración de la app ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# Inicializar base de datos
schema_registry.init_db()

# ─── Jinja2 filters y globals ────────────────────────────────────────────────

@app.template_filter("format_num")
def _filter_format_num(n):
    try:
        return f"{int(n):,}"
    except (TypeError, ValueError):
        return str(n)


def _area_label(area: str) -> str:
    labels = {
        "medical":    "Médico",
        "financial":  "Financiero",
        "laboratory": "Laboratorio",
        "imaging":    "Imagenología",
        "process":    "Procesos",
        "auto":       "Auto",
    }
    return labels.get(area or "auto", area or "Auto")


def _score_class(score: float) -> str:
    if score >= 75:
        return "good"
    if score >= 50:
        return "medium"
    return "bad"


app.jinja_env.globals.update(
    _area_label=_area_label,
    _score_class=_score_class,
)

# Almacén en memoria para los reportes de la sesión actual
# (run_id → {report, df_original, df_clean})
_SESSION_STORE: dict = {}


# ─────────────────────────────────────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    views = schema_registry.list_views()
    return render_template("index.html", views=views)


# ─────────────────────────────────────────────────────────────────────────────
# GESTIÓN DE VISTAS (Schema Registry)
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/views/new", methods=["GET"])
def view_new():
    return render_template("view_register.html", view=None, areas=_area_choices())


@app.route("/views/<view_id>/edit", methods=["GET"])
def view_edit(view_id: str):
    vs = schema_registry.get_view(view_id)
    if not vs:
        flash("Vista no encontrada.", "error")
        return redirect(url_for("index"))
    return render_template("view_register.html", view=vs, areas=_area_choices())


@app.route("/views/save", methods=["POST"])
def view_save():
    view_id      = request.form.get("view_id", "").strip().replace(" ", "_").lower()
    display_name = request.form.get("display_name", "").strip()
    area         = request.form.get("area", AreaType.AUTO)
    endpoint_url = request.form.get("endpoint_url", "").strip() or None
    biz_keys_raw = request.form.get("business_keys", "")
    business_keys = [k.strip() for k in biz_keys_raw.split(",") if k.strip()]

    if not view_id or not display_name:
        flash("ID de vista y nombre son obligatorios.", "error")
        return redirect(url_for("view_new"))

    # Manejar JSON madre opcional
    mother_path = None
    mother_file = request.files.get("mother_json")
    if mother_file and mother_file.filename:
        try:
            raw_bytes = mother_file.read()
            json.loads(raw_bytes)  # validar que es JSON válido
            saved = schema_registry.archive_mother_json(view_id, raw_bytes)
            mother_path = str(saved)
        except json.JSONDecodeError:
            flash("El JSON madre no es válido.", "error")
            return redirect(url_for("view_new"))

    # Si hay JSON madre, inferir schema de columnas
    columns_schema = {}
    if mother_path:
        try:
            df_mother, _ = load_from_file(mother_path)
            col_schemas  = detect_schema(df_mother)
            columns_schema = {cs.name: cs.to_dict() for cs in col_schemas}
        except Exception as e:
            logger.warning("No se pudo inferir schema del JSON madre: %s", e)

    vs = ViewSchema(
        view_id=view_id,
        display_name=display_name,
        area=area,
        endpoint_url=endpoint_url,
        mother_json_path=mother_path,
        columns_schema=columns_schema,
        business_keys=business_keys,
    )
    schema_registry.save_view(vs)
    flash(f"Vista '{display_name}' guardada correctamente.", "success")
    return redirect(url_for("index"))


@app.route("/views/<view_id>/delete", methods=["POST"])
def view_delete(view_id: str):
    schema_registry.delete_view(view_id)
    flash("Vista eliminada.", "info")
    return redirect(url_for("index"))


@app.route("/views/<view_id>/history")
def view_history(view_id: str):
    vs      = schema_registry.get_view(view_id)
    history = schema_registry.get_history(view_id)
    return render_template("history.html", view=vs, history=history)


# ─────────────────────────────────────────────────────────────────────────────
# ANÁLISIS — cargar JSON y perfilar
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/analyze", methods=["GET"])
def analyze_form():
    views = schema_registry.list_views()
    return render_template("analyze.html", views=views)


@app.route("/analyze", methods=["POST"])
def analyze():
    view_id  = request.form.get("view_id", "adhoc").strip()
    source   = request.form.get("source_type", "file")

    try:
        if source == "file":
            f = request.files.get("json_file")
            if not f or not f.filename:
                flash("Selecciona un archivo JSON.", "error")
                return redirect(url_for("analyze_form"))
            raw_bytes = f.read()
            tmp_path  = config.EXPORTS_DIR / f"_tmp_{uuid.uuid4()}.json"
            tmp_path.write_bytes(raw_bytes)
            df, meta = load_from_file(tmp_path)
            tmp_path.unlink(missing_ok=True)
            source_label = f.filename

        else:  # endpoint
            url     = request.form.get("endpoint_url", "").strip()
            if not url:
                flash("Ingresa la URL del endpoint.", "error")
                return redirect(url_for("analyze_form"))
            df, meta = load_from_endpoint(url)
            source_label = url

    except Exception as e:
        flash(f"Error cargando datos: {e}", "error")
        return redirect(url_for("analyze_form"))

    if df.empty:
        flash("El JSON no contiene datos.", "warning")
        return redirect(url_for("analyze_form"))

    # Recuperar vista registrada (si existe)
    vs = schema_registry.get_view(view_id)
    registered_schema = vs.columns_schema if vs and vs.columns_schema else None
    business_keys     = vs.business_keys  if vs else []
    rules             = vs.quality_rules  if vs else {}

    # Perfilar
    report = profile(
        df,
        view_id=view_id,
        source=source_label,
        business_keys=business_keys,
        registered_schema=registered_schema,
        rules=rules,
    )

    # Guardar en store de sesión
    _SESSION_STORE[report.run_id] = {
        "report": report,
        "df_original": df,
        "df_clean": None,
        "view_id": view_id,
    }
    session["run_id"] = report.run_id

    # Persistir en historial
    schema_registry.save_run(
        run_id=report.run_id,
        view_id=view_id,
        mode=report.mode,
        total_rows=report.total_rows,
        total_columns=report.total_columns,
        issues_found=len(report.issues),
        issues_approved=0,
        quality_score=report.quality_score,
    )

    return redirect(url_for("report_quality", run_id=report.run_id))


# ─────────────────────────────────────────────────────────────────────────────
# REPORTE DE CALIDAD (approve / reject)
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/report/<run_id>")
def report_quality(run_id: str):
    store = _SESSION_STORE.get(run_id)
    if not store:
        flash("Sesión expirada. Vuelve a cargar el JSON.", "error")
        return redirect(url_for("index"))
    report = store["report"]
    view_id = store.get("view_id", "adhoc")
    vs = schema_registry.get_view(view_id)
    schema_registered = bool(vs and vs.columns_schema)
    # Drift detectado durante el profiling
    drift = getattr(report, "drift", None)
    return render_template(
        "report_quality.html",
        report=report,
        run_id=run_id,
        schema_registered=schema_registered,
        drift=drift,
        view_id=view_id,
    )


@app.route("/report/<run_id>/action", methods=["POST"])
def issue_action(run_id: str):
    """Aprueba o rechaza un issue individual."""
    store = _SESSION_STORE.get(run_id)
    if not store:
        return jsonify({"error": "Sesión no encontrada"}), 404

    data      = request.get_json()
    issue_id  = data.get("issue_id")
    action    = data.get("action")  # "approve" | "reject"

    if action not in ("approve", "reject"):
        return jsonify({"error": "Acción inválida"}), 400

    report = store["report"]
    for issue in report.issues:
        if issue.issue_id == issue_id:
            issue.status = IssueStatus.APPROVED if action == "approve" else IssueStatus.REJECTED
            return jsonify({"ok": True, "status": issue.status})

    return jsonify({"error": "Issue no encontrado"}), 404


@app.route("/report/<run_id>/approve_all", methods=["POST"])
def approve_all(run_id: str):
    store = _SESSION_STORE.get(run_id)
    if not store:
        return jsonify({"error": "Sesión no encontrada"}), 404
    for issue in store["report"].issues:
        if issue.status == IssueStatus.PENDING:
            issue.status = IssueStatus.APPROVED
    return jsonify({"ok": True})


@app.route("/report/<run_id>/reject_all", methods=["POST"])
def reject_all(run_id: str):
    store = _SESSION_STORE.get(run_id)
    if not store:
        return jsonify({"error": "Sesión no encontrada"}), 404
    for issue in store["report"].issues:
        if issue.status == IssueStatus.PENDING:
            issue.status = IssueStatus.REJECTED
    return jsonify({"ok": True})


@app.route("/report/<run_id>/apply", methods=["POST"])
def apply_cleaning(run_id: str):
    """Aplica las limpiezas aprobadas y genera los archivos de exportación."""
    store = _SESSION_STORE.get(run_id)
    if not store:
        flash("Sesión expirada.", "error")
        return redirect(url_for("index"))

    report = store["report"]
    df_orig = store["df_original"]

    # Aplicar limpiezas aprobadas
    df_clean = apply_approved(df_orig, report.issues)
    store["df_clean"] = df_clean

    # Exportar archivos
    view_id = store.get("view_id", "dataset")
    json_path = export_json(df_clean, view_id=view_id, run_id=run_id)
    csv_path  = export_csv(df_clean,  view_id=view_id, run_id=run_id)
    rpt_path  = export_report_json(report, run_id=run_id)

    store["exports"] = {
        "json": str(json_path),
        "csv":  str(csv_path),
        "report": str(rpt_path),
        "json_name": json_path.name,
        "csv_name":  csv_path.name,
        "report_name": rpt_path.name,
        "clean_rows": len(df_clean),
        "removed_rows": len(df_orig) - len(df_clean),
    }

    # Actualizar historial
    approved_count = sum(1 for i in report.issues if i.status == IssueStatus.APPROVED)
    schema_registry.save_run(
        run_id=run_id,
        view_id=view_id,
        mode=report.mode,
        total_rows=report.total_rows,
        total_columns=report.total_columns,
        issues_found=len(report.issues),
        issues_approved=approved_count,
        quality_score=report.quality_score,
        report_path=str(rpt_path),
    )

    return redirect(url_for("download_page", run_id=run_id))


# ─────────────────────────────────────────────────────────────────────────────
# DESCARGAS
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/download/<run_id>")
def download_page(run_id: str):
    store = _SESSION_STORE.get(run_id)
    if not store or not store.get("exports"):
        flash("No hay exportaciones disponibles.", "error")
        return redirect(url_for("index"))
    exports = store["exports"]
    report  = store["report"]
    return render_template("download.html", exports=exports, report=report, run_id=run_id)


@app.route("/download/<run_id>/<filetype>")
def download_file(run_id: str, filetype: str):
    store = _SESSION_STORE.get(run_id)
    if not store or not store.get("exports"):
        flash("Archivo no disponible.", "error")
        return redirect(url_for("index"))

    exports = store["exports"]
    key_map = {"json": "json", "csv": "csv", "report": "report"}
    path_key = key_map.get(filetype)
    if not path_key:
        return "Tipo inválido", 400

    file_path = Path(exports[path_key])
    if not file_path.exists():
        return "Archivo no encontrado", 404

    return send_file(
        str(file_path),
        as_attachment=True,
        download_name=file_path.name,
    )


# ─────────────────────────────────────────────────────────────────────────────
# FASE 2 — SCHEMA CONFIRM + RECOMENDACIONES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/report/<run_id>/schema")
def schema_confirm(run_id: str):
    """Muestra la página para confirmar el schema inferido en Discovery Mode."""
    store = _SESSION_STORE.get(run_id)
    if not store:
        flash("Sesión expirada.", "error")
        return redirect(url_for("index"))
    report    = store["report"]
    view_id   = store.get("view_id", "adhoc")
    area      = report.area or "auto"
    col_schemas = report.column_schemas
    return render_template(
        "schema_confirm.html",
        run_id=run_id,
        view_id=view_id,
        area=area,
        column_schemas=col_schemas,
    )


@app.route("/report/<run_id>/schema/save", methods=["POST"])
def schema_save(run_id: str):
    """Guarda el schema confirmado por el usuario en el registry."""
    store = _SESSION_STORE.get(run_id)
    if not store:
        flash("Sesión expirada.", "error")
        return redirect(url_for("index"))

    view_id      = request.form.get("view_id",      "").strip()
    display_name = request.form.get("display_name", view_id).strip()
    area         = request.form.get("area",         "auto")
    endpoint_url = request.form.get("endpoint_url", "").strip() or None
    col_count    = int(request.form.get("col_count", 0))

    # Reconstruir columnas con los tipos y claves de negocio editados
    columns_schema = {}
    business_keys  = []
    for i in range(1, col_count + 1):
        name    = request.form.get(f"col_name_{i}", "")
        type_   = request.form.get(f"col_type_{i}", "unknown")
        is_bk   = bool(request.form.get(f"col_biz_key_{i}"))
        if name:
            columns_schema[name] = {"inferred_type": type_}
            if is_bk:
                business_keys.append(name)

    vs = ViewSchema(
        view_id=view_id,
        display_name=display_name,
        area=area,
        endpoint_url=endpoint_url,
        columns_schema=columns_schema,
        business_keys=business_keys,
    )
    schema_registry.save_view(vs)
    flash(f"Schema de '{display_name}' guardado. La próxima vez se usará Validated Mode.", "success")
    return redirect(url_for("report_quality", run_id=run_id))


@app.route("/report/<run_id>/recommendations")
def recommendations(run_id: str):
    """Corre el Módulo 2 y muestra el reporte de recomendaciones SQL."""
    store = _SESSION_STORE.get(run_id)
    if not store:
        flash("Sesión expirada.", "error")
        return redirect(url_for("index"))

    report  = store["report"]
    view_id = store.get("view_id", "adhoc")
    area    = report.area or "auto"
    columns = [cs.name for cs in report.column_schemas]

    recs    = generate_recommendations(columns, area)
    summary = rec_summary(recs)

    # Guardar en store para descarga posterior
    store["recommendations"] = recs
    store["rec_exports"]     = {}

    coverage_class = _score_class(summary["coverage_pct"])
    area_label     = _area_label(area)

    return render_template(
        "report_recommendations.html",
        report=report,
        run_id=run_id,
        area_label=area_label,
        coverage_class=coverage_class,
        summary=summary,
        recommendations=recs,
    )


@app.route("/download/<run_id>/recommendations/<fmt>")
def download_recommendations(run_id: str, fmt: str):
    """Descarga el reporte de recomendaciones en JSON o Markdown."""
    store = _SESSION_STORE.get(run_id)
    if not store or not store.get("recommendations"):
        flash("Genera el reporte de recomendaciones primero.", "error")
        return redirect(url_for("index"))

    recs    = store["recommendations"]
    view_id = store.get("view_id", "adhoc")
    report  = store["report"]
    area    = report.area or "auto"
    exports = store.setdefault("rec_exports", {})

    if fmt == "json":
        if "json" not in exports:
            exports["json"] = str(export_recommendations_json(recs, view_id, area, run_id))
        path = Path(exports["json"])
    elif fmt == "md":
        if "md" not in exports:
            exports["md"] = str(export_recommendations_markdown(recs, view_id, area, run_id))
        path = Path(exports["md"])
    else:
        return "Formato inválido", 400

    if not path.exists():
        return "Archivo no encontrado", 404

    return send_file(str(path), as_attachment=True, download_name=path.name)

# ─────────────────────────────────────────────────────────────────────────────

@app.route("/catalogs")
def catalogs():
    cats = catalog_manager.list_catalogs()
    return render_template("catalog_manager.html", catalogs=cats)


@app.route("/catalogs/upload", methods=["POST"])
def catalog_upload():
    catalog_id = request.form.get("catalog_id", "").strip().replace(" ", "_").lower()
    f          = request.files.get("catalog_json")
    if not catalog_id or not f or not f.filename:
        flash("ID de catálogo y archivo son obligatorios.", "error")
        return redirect(url_for("catalogs"))
    try:
        raw = f.read()
        json.loads(raw)  # validar
        catalog_manager.save_catalog(catalog_id, raw)
        flash(f"Catálogo '{catalog_id}' cargado correctamente.", "success")
    except json.JSONDecodeError:
        flash("El archivo no es un JSON válido.", "error")
    return redirect(url_for("catalogs"))


@app.route("/catalogs/<catalog_id>/delete", methods=["POST"])
def catalog_delete(catalog_id: str):
    catalog_manager.delete_catalog(catalog_id)
    flash(f"Catálogo '{catalog_id}' eliminado.", "info")
    return redirect(url_for("catalogs"))


# ─────────────────────────────────────────────────────────────────────────────
# API — endpoints JSON para el frontend JS
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/report/<run_id>")
def api_report(run_id: str):
    store = _SESSION_STORE.get(run_id)
    if not store:
        return jsonify({"error": "not found"}), 404
    return jsonify(store["report"].to_dict())


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _area_choices():
    return [
        ("auto",      "Detectar automáticamente"),
        ("medical",   "Médico / Clínico"),
        ("financial", "Monetario / Financiero"),
        ("laboratory","Laboratorio"),
        ("imaging",   "Imagenología"),
        ("process",   "Tiempos de Proceso"),
    ]


if __name__ == "__main__":
    app.run(debug=config.DEBUG, port=5000)
