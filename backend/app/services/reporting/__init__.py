"""SiteTwin AI report generation.

* ``theme``   - layout and styling (colours, type, tables, page frame)
* ``context`` - project metadata and the archived run's measurements, assembled for print
* ``pdf``     - the report's sections, laid out with ReportLab

Heatmap and other assets are the archived run's own files (``app.services.run_archive``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.services.reporting.context import build_context
from app.services.reporting.pdf import render


def generate_report(
    record: dict[str, Any],
    project: dict[str, Any],
    *,
    heatmap_image: Path | None,
    target: Path,
    generated_at: str,
    report_id: str,
) -> Path:
    """Write one report for one archived run. Raises if the run has nothing to report."""
    context = build_context(record, project, report_id=report_id, generated_at=generated_at)
    return render(context, heatmap_image, target)
