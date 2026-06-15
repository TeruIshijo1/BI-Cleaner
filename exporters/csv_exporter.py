"""
csv_exporter.py — Exporta el DataFrame limpio como CSV (UTF-8 con BOM para Excel).
"""

import uuid
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

import config


def export_csv(
    df: pd.DataFrame,
    view_id: str = "dataset",
    run_id: str = None,
) -> Path:
    """
    Guarda el DataFrame como CSV con encoding utf-8-sig (BOM).
    El BOM hace que Excel y Power BI reconozcan correctamente tildes y ñ.
    """
    run_id   = run_id or str(uuid.uuid4())[:8]
    ts       = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fname    = f"{view_id}_clean_{ts}_{run_id[:8]}.csv"
    out_path = config.EXPORTS_DIR / fname

    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    return out_path
