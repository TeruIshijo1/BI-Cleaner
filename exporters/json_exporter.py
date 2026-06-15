"""
json_exporter.py — Exporta el DataFrame limpio como JSON.
"""

import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

import config


def export_json(
    df: pd.DataFrame,
    view_id: str = "dataset",
    run_id: str = None,
) -> Path:
    """
    Serializa el DataFrame como lista de objetos JSON (orient='records').
    Retorna la ruta del archivo generado en exports/.
    """
    run_id  = run_id or str(uuid.uuid4())[:8]
    ts      = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fname   = f"{view_id}_clean_{ts}_{run_id[:8]}.json"
    out_path = config.EXPORTS_DIR / fname

    # Convertir fechas a ISO string para compatibilidad con Power BI
    records = _df_to_json_records(df)
    out_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return out_path


def _df_to_json_records(df: pd.DataFrame) -> list:
    """Convierte DataFrame a lista de dicts, maneja tipos no serializables."""
    result = []
    for rec in df.to_dict(orient="records"):
        clean_rec = {}
        for k, v in rec.items():
            if pd.isna(v) if not isinstance(v, (list, dict)) else False:
                clean_rec[k] = None
            elif hasattr(v, "isoformat"):
                clean_rec[k] = v.isoformat()
            else:
                clean_rec[k] = v
        result.append(clean_rec)
    return result
