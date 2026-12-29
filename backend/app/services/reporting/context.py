"""Assemble what a report says from one archived run and the project's details.

Measurements come only from the run's archived record (``run.json``), which holds the
deviation module's summary and regions and the registration and preprocessing records the
run was measured on. Project details (name, client, location) are metadata supplied by the
caller. The only arithmetic is unit conversion and turning the module's own percentage of
points within tolerance into a point count; both are named where they happen.

Interpretation sentences are kept apart from measurements and are worded as readings of
the figures, never as a judgement that the construction is safe or compliant.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

REGION_TYPE_LABELS = {
    "extra_or_displaced": "Extra or displaced material",
    "recessed_or_missing_material": "Recessed or missing material",
    "object_not_in_design": "Object not in the design",
    "not_observed_in_scan": "Not observed in the scan",
}
SEVERITY_LABELS = {
    "minor": "Minor",
    "moderate": "Moderate",
    "major": "Major",
    "object": "Object",
    "check_occlusion": "Check occlusion",
}
METHOD_LABELS = {
    "gravity": "Gravity-aware alignment (four yaw candidates, ICP refinement)",
    "fpfh": "Feature matching (FPFH descriptors, RANSAC, ICP refinement)",
}
STRUCTURAL = ("extra_or_displaced", "recessed_or_missing_material")


def format_date(iso: str | None) -> str:
    if not iso:
        return "not recorded"
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%d %B %Y, %H:%M UTC")
    except ValueError:
        return iso


@dataclass
class ReportContext:
    report_id: str
    generated_at: str
    project: dict[str, Any]
    run: dict[str, Any]
    inputs: list[dict[str, Any]]
    preprocessing: dict[str, Any] | None
    registration: dict[str, Any] | None
    deviation: dict[str, Any]
    regions: list[dict[str, Any]]
    counts: dict[str, Any]
    stages: list[dict[str, str]]
    findings: list[str] = field(default_factory=list)
    interpretation: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    @property
    def project_label(self) -> str:
        name = self.project.get("name") or self.project.get("id") or self.run["datasetId"]
        return f"Project {name}" if str(name).isdigit() else str(name)


def _inputs(record: dict[str, Any]) -> list[dict[str, Any]]:
    entries = []
    for key, label in (("design", "Reference design model"), ("as-built", "As-built point cloud")):
        entry = (record.get("inputs") or {}).get(key)
        if entry:
            entries.append({
                "label": label,
                "filename": entry.get("filename"),
                "points": entry.get("pointCount"),
                "sizeBytes": entry.get("sizeBytes"),
                "source": entry.get("source"),
            })
    return entries


def _stages(record: dict[str, Any], deviation: dict[str, Any]) -> list[dict[str, str]]:
    """The stages this run actually went through, in order, and what each did."""
    pre = record.get("preprocessing")
    reg = record.get("registration")
    params = deviation.get("parameters") or {}
    stages = []
    if record.get("inputs"):
        stages.append({"name": "Data input", "detail": "The design model and the as-built scan were uploaded and decoded as point clouds."})
    if pre:
        p = pre.get("parameters") or {}
        stages.append({"name": "Preprocessing", "detail": (
            f"Voxel downsampling at {p.get('voxelSize')} m, then statistical outlier removal "
            f"({p.get('nbNeighbors')} neighbours, standard-deviation ratio {p.get('stdRatio')}), with Open3D.")})
    if reg:
        stages.append({"name": "Registration", "detail": (
            f"{METHOD_LABELS.get(reg.get('method'), reg.get('method'))}. The design was held fixed and the scan moved onto it.")})
    stages.append({"name": "Deviation detection", "detail": (
        f"The aligned scan was cropped to the design, and every scan point was measured to its nearest design point "
        f"(KD-tree) with a sign from the design normal. Tolerance {params.get('thresholdM')} m; points beyond "
        f"{params.get('objectDistanceM')} m are treated as objects not in the design.")})
    stages.append({"name": "Clustering", "detail": (
        f"Points outside tolerance were grouped with DBSCAN (eps {params.get('eps')} m, {params.get('minPoints')} "
        f"minimum points; regions under {params.get('minRegionPoints')} points are not reported). Design surface with "
        f"no scan point within {params.get('missingDistanceM')} m was grouped into 'not observed' regions.")})
    stages.append({"name": "Final results", "detail": "Summary statistics, the classified regions and the deviation heatmap, as reported by the module."})
    return stages


def build_context(
    record: dict[str, Any],
    project: dict[str, Any],
    *,
    report_id: str,
    generated_at: str,
) -> ReportContext:
    deviation = record.get("deviation") or {}
    summary = deviation.get("summary") or {}
    regions = deviation.get("regions") or []
    registration = record.get("registration")
    if not summary:
        raise ValueError("This run has no deviation summary, so there is nothing to report.")

    scan_points = int(summary.get("scanPointsAnalyzed") or 0)
    within_pct = float(summary.get("withinTolerancePercent") or 0.0)
    # The module reports the share as within.mean() * 100 over the scan points it compared,
    # so the count is that share of the same points.
    within_points = round(within_pct * scan_points / 100)
    structural = [r for r in regions if r.get("type") in STRUCTURAL]
    counts = {
        "scanPoints": scan_points,
        "designPoints": int(summary.get("designPoints") or 0),
        "withinPoints": within_points,
        "outsidePoints": scan_points - within_points,
        "withinPercent": within_pct,
        "structuralPercent": float(summary.get("structuralDeviationPercent") or 0.0),
        "objectPercent": float(summary.get("objectPointsPercent") or 0.0),
        "deviatingRegions": int(summary.get("deviatingRegions") or 0),
        "objectRegions": int(summary.get("objectRegions") or 0),
        "notObservedRegions": int(summary.get("notObservedRegions") or 0),
        "notObservedPercent": float(summary.get("designPointsNotObservedPercent") or 0.0),
        "medianMm": float(summary.get("medianAbsDeviationM") or 0.0) * 1000,
        "meanMm": float(summary.get("meanAbsDeviationM") or 0.0) * 1000,
        "p95Mm": float(summary.get("p95AbsDeviationM") or 0.0) * 1000,
        "toleranceM": float(summary.get("thresholdM") or 0.0),
        "maxStructuralMm": max((abs(r["maxAbsDeviationM"]) for r in structural), default=None),
    }
    if counts["maxStructuralMm"] is not None:
        counts["maxStructuralMm"] *= 1000

    ctx = ReportContext(
        report_id=report_id,
        generated_at=generated_at,
        project=project,
        run={
            "runId": record.get("runId"),
            "datasetId": record.get("datasetId"),
            "kind": record.get("kind"),
            "completedAt": record.get("completedAt"),
            "adopted": bool(record.get("adopted")),
            "heatmap": deviation.get("heatmap"),
            "parameters": deviation.get("parameters") or {},
        },
        inputs=_inputs(record),
        preprocessing=record.get("preprocessing"),
        registration=registration,
        deviation=deviation,
        regions=regions,
        counts=counts,
        stages=_stages(record, deviation),
    )
    _write_findings(ctx)
    return ctx


def _write_findings(ctx: ReportContext) -> None:
    c = ctx.counts
    tol_mm = c["toleranceM"] * 1000
    ctx.findings = [
        f"{c['withinPercent']:.1f}% of the {c['scanPoints']:,} compared scan points lie within the {tol_mm:.0f} mm tolerance of the design.",
        (f"{c['deviatingRegions']} structural deviating region{'s' if c['deviatingRegions'] != 1 else ''} passed the clustering thresholds"
         + (f"; the largest structural deviation measured is {c['maxStructuralMm']:.0f} mm." if c["maxStructuralMm"] is not None else ".")),
        f"{c['objectPercent']:.1f}% of scan points sit more than {ctx.run['parameters'].get('objectDistanceM')} m from the design and form {c['objectRegions']} object region{'s' if c['objectRegions'] != 1 else ''} (items not in the design, such as furniture).",
        f"{c['notObservedPercent']:.1f}% of the design surface inside the scanned area had no scan point nearby ({c['notObservedRegions']} region{'s' if c['notObservedRegions'] != 1 else ''}).",
    ]

    reg = ctx.registration
    lines = []
    if reg:
        verdict = reg.get("verdict") or {}
        if verdict.get("improved") is False:
            lines.append("Registration fitted worse than leaving the clouds unaligned. The distances in this report may therefore describe a misalignment rather than the construction, and should not be relied on until registration is repeated.")
        elif verdict.get("ambiguous"):
            lines.append("Registration chose between orientations that scored close together; the alignment should be confirmed visually in the 3D viewer before the deviations are acted on.")
        else:
            before, after = reg["before"]["fitness"] * 100, reg["after"]["fitness"] * 100
            if after - before >= 0.05:
                lines.append(f"Registration improved the fit from {before:.1f}% to {after:.1f}% of scan points matched, so the distances are measured against an alignment that fits better than none.")
            else:
                lines.append(f"Registration left the fit essentially unchanged ({before:.1f}% of scan points matched before and {after:.1f}% after): the clouds were already aligned, and the distances are measured against that alignment.")
    if c["withinPercent"] >= 90 and c["deviatingRegions"] == 0:
        lines.append("Most of the scan agrees with the design within tolerance and no structural region was large enough to report. Remaining out-of-tolerance points are scattered rather than grouped into a displaced surface.")
    elif c["deviatingRegions"] > 0:
        lines.append("The structural regions listed in section 7 are the locations to inspect on site; each one is a connected group of points beyond tolerance, and its description states the direction of the offset.")
    else:
        outside = 100 - c["withinPercent"]
        if c["objectPercent"] >= c["structuralPercent"]:
            lines.append(f"{outside:.1f}% of points lie outside tolerance without forming a reportable structural region; most of them ({c['objectPercent']:.1f}% of all points) are more than {ctx.run['parameters'].get('objectDistanceM')} m from the design, i.e. objects not in the design rather than displaced surfaces.")
        else:
            lines.append(f"{outside:.1f}% of points lie outside tolerance, and most of them ({c['structuralPercent']:.1f}% of all points) are within {ctx.run['parameters'].get('objectDistanceM')} m of the design, yet no cluster reached the {ctx.run['parameters'].get('minRegionPoints')}-point minimum. The offsets are spread thinly rather than concentrated in one displaced surface; the heatmap shows where they occur, and a lower minimum region size would examine them more closely.")
    if c["notObservedPercent"] >= 20:
        lines.append("A large part of the design was not observed by the scan. Absence of scan points can mean missing construction or simply occlusion, so those areas are not counted as deviations and need a further scan or site check.")
    ctx.interpretation = lines

    ctx.limitations = [
        "No accuracy figure is given for registration: a real scan has no known correct transformation to compare against.",
        "Percentages are computed on the downsampled and cropped clouds the module compared, not on the raw scan.",
        "Distances are to the nearest design point, so a deviation larger than the spacing between design surfaces can be measured against the wrong surface.",
        "These results describe geometric agreement with the design model only. They are not a structural assessment and do not certify the construction as safe or compliant.",
    ]
    sampling = ctx.deviation.get("sampling") or {}
    if sampling.get("designFilled"):
        ctx.limitations.append(f"The design points were about {sampling['designSpacingM'] * 100:.1f} cm apart, so the flat surfaces between them were filled in before measuring. The scan points were about {sampling['scanSpacingM'] * 100:.1f} cm apart; deviations smaller than a few times that spacing cannot be resolved.")
    if ctx.run["adopted"]:
        ctx.limitations.append("This run was recorded before per-run archiving existed. Its heatmap was reproduced from the same files and parameters, and was accepted only because the module's summary matched the recorded summary exactly.")
