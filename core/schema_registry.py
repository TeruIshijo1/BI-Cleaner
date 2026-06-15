"""
schema_registry.py — CRUD del registro de vistas en SQLite.
Cada vista tiene su schema registrado, JSON madre archivado
e historial de quality scores.
"""

import json
import logging
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import config
from core.models import ViewSchema

logger = logging.getLogger(__name__)


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(config.DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Crea las tablas si no existen. Llamar al arrancar la app."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS view_schemas (
                view_id          TEXT PRIMARY KEY,
                display_name     TEXT NOT NULL,
                area             TEXT NOT NULL DEFAULT 'auto',
                endpoint_url     TEXT,
                mother_json_path TEXT,
                columns_schema   TEXT DEFAULT '{}',
                business_keys    TEXT DEFAULT '[]',
                catalog_refs     TEXT DEFAULT '{}',
                quality_rules    TEXT DEFAULT '{}',
                created_at       TEXT NOT NULL,
                updated_at       TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quality_history (
                run_id         TEXT PRIMARY KEY,
                view_id        TEXT NOT NULL,
                run_at         TEXT NOT NULL,
                mode           TEXT NOT NULL,
                total_rows     INTEGER,
                total_columns  INTEGER,
                issues_found   INTEGER,
                issues_approved INTEGER,
                quality_score  REAL,
                report_path    TEXT,
                FOREIGN KEY (view_id) REFERENCES view_schemas(view_id)
            );
        """)
    logger.info("Base de datos inicializada en %s", config.DB_PATH)


# ─── CRUD de vistas ───────────────────────────────────────────────────────────

def list_views() -> List[Dict]:
    """Retorna todas las vistas registradas con su último quality score."""
    with _get_conn() as conn:
        rows = conn.execute("""
            SELECT vs.*,
                   qh.quality_score AS last_score,
                   qh.run_at        AS last_run_at,
                   qh.issues_found  AS last_issues
            FROM view_schemas vs
            LEFT JOIN quality_history qh
                ON qh.view_id = vs.view_id
                AND qh.run_at = (
                    SELECT MAX(run_at) FROM quality_history
                    WHERE view_id = vs.view_id
                )
            ORDER BY vs.display_name
        """).fetchall()
    return [dict(r) for r in rows]


def get_view(view_id: str) -> Optional[ViewSchema]:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM view_schemas WHERE view_id = ?", (view_id,)
        ).fetchone()
    if not row:
        return None
    return _row_to_schema(dict(row))


def save_view(schema: ViewSchema) -> None:
    """Inserta o actualiza una vista (upsert)."""
    now = datetime.now(timezone.utc).isoformat()
    schema.updated_at = now
    if not schema.created_at:
        schema.created_at = now

    with _get_conn() as conn:
        conn.execute("""
            INSERT INTO view_schemas
                (view_id, display_name, area, endpoint_url, mother_json_path,
                 columns_schema, business_keys, catalog_refs, quality_rules,
                 created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(view_id) DO UPDATE SET
                display_name     = excluded.display_name,
                area             = excluded.area,
                endpoint_url     = excluded.endpoint_url,
                mother_json_path = excluded.mother_json_path,
                columns_schema   = excluded.columns_schema,
                business_keys    = excluded.business_keys,
                catalog_refs     = excluded.catalog_refs,
                quality_rules    = excluded.quality_rules,
                updated_at       = excluded.updated_at
        """, (
            schema.view_id,
            schema.display_name,
            schema.area,
            schema.endpoint_url,
            schema.mother_json_path,
            json.dumps(schema.columns_schema, ensure_ascii=False),
            json.dumps(schema.business_keys,  ensure_ascii=False),
            json.dumps(schema.catalog_refs,   ensure_ascii=False),
            json.dumps(schema.quality_rules,  ensure_ascii=False),
            schema.created_at,
            schema.updated_at,
        ))
    logger.info("Vista guardada: %s", schema.view_id)


def delete_view(view_id: str) -> None:
    with _get_conn() as conn:
        conn.execute("DELETE FROM view_schemas     WHERE view_id = ?", (view_id,))
        conn.execute("DELETE FROM quality_history  WHERE view_id = ?", (view_id,))
    # Borrar JSON madre si existe
    mother = config.SCHEMAS_DIR / f"{view_id}.json"
    if mother.exists():
        mother.unlink()
    logger.info("Vista eliminada: %s", view_id)


def archive_mother_json(view_id: str, json_bytes: bytes) -> Path:
    """Guarda el JSON madre en registry/schemas/<view_id>.json."""
    dest = config.SCHEMAS_DIR / f"{view_id}.json"
    dest.write_bytes(json_bytes)
    return dest


# ─── Historial de calidad ─────────────────────────────────────────────────────

def save_run(
    *,
    run_id: str,
    view_id: str,
    mode: str,
    total_rows: int,
    total_columns: int,
    issues_found: int,
    issues_approved: int,
    quality_score: float,
    report_path: str = "",
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO quality_history
                (run_id, view_id, run_at, mode, total_rows, total_columns,
                 issues_found, issues_approved, quality_score, report_path)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (run_id, view_id, now, mode, total_rows, total_columns,
              issues_found, issues_approved, quality_score, report_path))


def get_history(view_id: str, limit: int = 20) -> List[Dict]:
    with _get_conn() as conn:
        rows = conn.execute("""
            SELECT * FROM quality_history
            WHERE view_id = ?
            ORDER BY run_at DESC
            LIMIT ?
        """, (view_id, limit)).fetchall()
    return [dict(r) for r in rows]


# ─── Helpers internos ─────────────────────────────────────────────────────────

def _row_to_schema(row: Dict) -> ViewSchema:
    return ViewSchema(
        view_id=row["view_id"],
        display_name=row["display_name"],
        area=row["area"],
        endpoint_url=row.get("endpoint_url"),
        mother_json_path=row.get("mother_json_path"),
        columns_schema=json.loads(row.get("columns_schema") or "{}"),
        business_keys=json.loads(row.get("business_keys") or "[]"),
        catalog_refs=json.loads(row.get("catalog_refs") or "{}"),
        quality_rules=json.loads(row.get("quality_rules") or "{}"),
        created_at=row.get("created_at", ""),
        updated_at=row.get("updated_at", ""),
    )
