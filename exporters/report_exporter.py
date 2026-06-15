"""
report_exporter.py — Genera el reporte de calidad como JSON descargable.
"""

import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

import config
from core.models import QualityReport


def export_report_json(report: QualityReport, run_id: str = None) -> Path:
    """Guarda el QualityReport serializado como JSON en exports/."""
    run_id   = run_id or report.run_id
    ts       = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fname    = f"{report.view_id}_report_{ts}_{run_id[:8]}.json"
    out_path = config.EXPORTS_DIR / fname

    out_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return out_path
