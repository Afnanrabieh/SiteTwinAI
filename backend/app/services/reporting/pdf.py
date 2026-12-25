"""Lay out a :class:`ReportContext` as a PDF with ReportLab.

Sections follow the reference outputs of the deviation module (its summary block, its
region table and its 3D view + top view heatmap figure) inside the report structure
SiteTwin AI uses for every project. Nothing here reads a measurement from anywhere but the
context.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)

from app.services.reporting import theme
from app.services.reporting.context import (
    METHOD_LABELS, REGION_TYPE_LABELS, SEVERITY_LABELS, ReportContext, format_date,
)

S = theme.STYLES


def _p(text: str, style: str = "body") -> Paragraph:
    return Paragraph(text, S[style])


def _e(value) -> str:
    return escape("" if value is None else str(value))


def _kv(rows: list[tuple[str, str]], widths=(52 * mm, None)) -> Table:
    data = [[_p(f"<b>{_e(k)}</b>", "cell"), _p(v, "cell")] for k, v in rows]
    table = Table(data, colWidths=[widths[0], theme.CONTENT_WIDTH - widths[0]])
    table.setStyle(theme.key_value_style())
    return table


def _kpis(items: list[tuple[str, str]]) -> Table:
    row_values = [_p(value, "kpi_value") for value, _ in items]
    row_labels = [_p(_e(label), "kpi_label") for _, label in items]
    width = theme.CONTENT_WIDTH / len(items)
    table = Table([row_values, row_labels], colWidths=[width] * len(items))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), theme.PAPER),
        ("BOX", (0, 0), (-1, -1), 0.5, theme.LINE),
        ("LINEBEFORE", (1, 0), (-1, -1), 0.5, theme.LINE),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _callout(text: str, warn: bool = False) -> Table:
    table = Table([[_p(text, "callout")]], colWidths=[theme.CONTENT_WIDTH])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), theme.WARN_SOFT if warn else theme.GREEN_SOFT),
        ("LINEBEFORE", (0, 0), (0, -1), 3, theme.WARN if warn else theme.GREEN),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def _bullets(lines: list[str]) -> list[Paragraph]:
    return [Paragraph(_e(line), S["body"], bulletText="•") for line in lines]


def _legend(heatmap: dict | None, tolerance_m: float) -> Table | None:
    """A colour bar drawn from the exact stops the module used, with its scale in metres."""
    if not heatmap or not heatmap.get("stops"):
        return None
    stops = heatmap["stops"]
    vmax = float(heatmap["vmaxM"])
    n = 24
    swatches = []
    for i in range(n):
        t = i / (n - 1)
        for a, b in zip(stops, stops[1:]):
            if a["position"] <= t <= b["position"]:
                ca, cb = colors.HexColor(a["color"]), colors.HexColor(b["color"])
                f = 0 if b["position"] == a["position"] else (t - a["position"]) / (b["position"] - a["position"])
                swatches.append(colors.Color(ca.red + (cb.red - ca.red) * f, ca.green + (cb.green - ca.green) * f, ca.blue + (cb.blue - ca.blue) * f))
                break
    cell_w = theme.CONTENT_WIDTH / n
    labels = [""] * n
    for value in (0, vmax / 3, 2 * vmax / 3, vmax):
        labels[min(n - 1, round(value / vmax * (n - 1)))] = f"{value * 1000:.0f}"
    tol_index = min(n - 1, round(tolerance_m / vmax * (n - 1))) if tolerance_m <= vmax else None
    table = Table([[""] * n, [_p(label, "small") for label in labels]], colWidths=[cell_w] * n, rowHeights=[7 * mm, None])
    style = [("BACKGROUND", (i, 0), (i, 0), swatches[i]) for i in range(n)]
    style += [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]
    if tol_index is not None:
        style += [("BOX", (tol_index, 0), (tol_index, 0), 1.6, colors.black)]
    table.setStyle(TableStyle(style))
    return table


def build_story(ctx: ReportContext, heatmap_image: Path | None) -> list:
    c = ctx.counts
    project = ctx.project
    run = ctx.run
    params = run["parameters"]
    tol_mm = c["toleranceM"] * 1000
    story: list = []

    # 1. Cover page --------------------------------------------------------------------
    story += [
        Spacer(1, 40 * mm),
        _p("SITETWIN AI  ·  BIM VS. LIDAR DEVIATION ANALYSIS", "cover_kicker"),
        _p("Construction Deviation Analysis Report", "cover_title"),
        _p(_e(ctx.project_label), "cover_sub"),
        # Clears the forest band (the top 58% of the page) so the details table sits on cream.
        Spacer(1, 76 * mm),
    ]
    status = "Completed analysis" + (" (registration fitted worse than no alignment)" if ((ctx.registration or {}).get("verdict") or {}).get("improved") is False else "")
    story.append(_kv([
        ("Project", _e(project.get("name") or "—")),
        ("Project ID", _e(project.get("id") or run["datasetId"])),
        ("Analysis run", f"{_e(run['runId'])} ({'whole-pipeline analysis' if run['kind'] == 'analysis' else 'deviation detection run'})"),
        ("Analysis completed", _e(format_date(run["completedAt"]))),
        ("Report generated", _e(format_date(ctx.generated_at))),
        ("Analysis status", _e(status)),
    ]))
    story += [Spacer(1, 8 * mm), _kpis([
        (f"{c['withinPercent']:.1f}%", "of scan points within tolerance"),
        (f"{c['deviatingRegions']}", "structural deviating regions"),
        (f"{tol_mm:.0f} mm", "tolerance"),
        (f"{c['scanPoints']:,}", "scan points evaluated"),
    ])]
    story += [NextPageTemplate("content"), PageBreak()]

    # 2. Executive summary -------------------------------------------------------------
    story.append(_p("1. Executive summary", "h1"))
    story.append(_p(
        f"This report compares the as-built LiDAR scan of {_e(ctx.project_label)} with its reference design model. "
        f"The scan was aligned onto the design, every scan point was measured to the nearest design surface, and points "
        f"beyond the {tol_mm:.0f} mm tolerance were grouped into regions. All figures below are the values the SiteTwin AI "
        f"processing modules measured for run {_e(run['runId'])}."))
    story.append(_kpis([
        (f"{c['withinPercent']:.1f}%", "of scan points within tolerance"),
        (f"{c['deviatingRegions']}", "structural deviating regions"),
        (f"{tol_mm:.0f} mm", "configured tolerance"),
        (f"{c['medianMm']:.0f} mm", "median distance to design"),
    ]))
    story.append(Spacer(1, 4 * mm))
    story.append(_p("Main findings", "h2"))
    story += _bullets(ctx.findings)
    if ctx.interpretation:
        story.append(_callout("<b>Overall reading.</b> " + _e(ctx.interpretation[0]),
                              warn=((ctx.registration or {}).get("verdict") or {}).get("improved") is False))
    story.append(_p("Important limitations", "h2"))
    story += _bullets(ctx.limitations[:2])

    # 3. Project information -----------------------------------------------------------
    story.append(_p("2. Project information", "h1"))
    rows = [
        ("Project name", _e(project.get("name") or "—")),
        ("Project ID", _e(project.get("id") or "—")),
    ]
    if project.get("client"):
        rows.append(("Client", _e(project["client"])))
    if project.get("location") or project.get("level"):
        rows.append(("Location / level", _e(" · ".join(x for x in (project.get("location"), project.get("level")) if x))))
    rows += [("Dataset", _e(run["datasetId"])), ("Analysis date", _e(format_date(run["completedAt"])))]
    story.append(_kv(rows))
    if ctx.inputs:
        story.append(_p("Point-cloud inputs", "h2"))
        data = [["Role", "File", "Points", "Size"]]
        for entry in ctx.inputs:
            data.append([
                _p(_e(entry["label"]), "cell"), _p(_e(entry["filename"]), "cell"),
                f"{entry['points']:,}" if entry.get("points") else "—",
                f"{entry['sizeBytes'] / 1048576:.1f} MiB" if entry.get("sizeBytes") else "—",
            ])
        table = Table(data, colWidths=[45 * mm, 70 * mm, 28 * mm, None])
        table.setStyle(theme.data_table_style())
        story.append(table)

    # 4. Methodology -------------------------------------------------------------------
    story.append(_p("3. Methodology", "h1"))
    story.append(_p("Only the stages this run executed are listed."))
    data = [["#", "Stage", "What was done"]]
    for index, stage in enumerate(ctx.stages, 1):
        data.append([str(index), _p(f"<b>{_e(stage['name'])}</b>", "cell"), _p(_e(stage["detail"]), "cell")])
    table = Table(data, colWidths=[8 * mm, 34 * mm, None], repeatRows=1)
    table.setStyle(theme.data_table_style())
    story.append(table)

    # 5. Registration results ------------------------------------------------------------
    reg = ctx.registration
    story.append(_p("4. Registration results", "h1"))
    if reg:
        verdict = reg.get("verdict") or {}
        movement = reg.get("movement") or {}
        before, after = reg.get("before") or {}, reg.get("after") or {}
        rmse = lambda m: "not reported" if m.get("inlierRmse") is None else f"{m['inlierRmse'] * 1000:.1f} mm"  # noqa: E731
        data = [
            ["", "Before alignment", "After alignment"],
            ["Fitness (scan points matched)", f"{before.get('fitness', 0) * 100:.1f}%", f"{after.get('fitness', 0) * 100:.1f}%"],
            ["Inlier RMSE", rmse(before), rmse(after)],
            ["Correspondences", f"{before.get('correspondences', 0):,}", f"{after.get('correspondences', 0):,}"],
        ]
        table = Table(data, colWidths=[70 * mm, 50 * mm, None])
        table.setStyle(theme.data_table_style())
        story.append(_kv([
            ("Method", _e(METHOD_LABELS.get(reg.get("method"), reg.get("method")))),
            ("Evaluation distance", f"{(reg.get('parameters') or {}).get('evaluationDistance', '—')} m"),
            ("Transformation", f"rotation {movement.get('rotationDegrees', 0):.2f}°, translation {movement.get('translationMeters', 0):.3f} m"),
        ]))
        story += [Spacer(1, 3 * mm), table, Spacer(1, 3 * mm)]
        if verdict.get("improved") is False:
            story.append(_callout("<b>Registration did not improve the fit.</b> The alignment used by this run matches fewer scan points than no alignment at all. The deviation figures that follow describe that alignment and should be treated as unreliable.", warn=True))
        elif verdict.get("ambiguous"):
            story.append(_callout("<b>Ambiguous orientation.</b> Two candidate orientations scored close together; confirm the alignment visually.", warn=True))
        else:
            change = verdict.get('fitnessChange', 0) * 100
            effect = (
                f"raised the matched share of scan points by {change:.1f} percentage points"
                if change >= 0.05
                else "left the matched share of scan points essentially unchanged (under 0.1 percentage points), so the clouds were already aligned when it started"
            )
            story.append(_callout(f"<b>Interpretation.</b> The alignment {effect}. No accuracy figure is given, because a real scan has no known correct transformation."))
    else:
        story.append(_p("No registration record was archived with this run."))

    # 6. Deviation analysis ------------------------------------------------------------
    story.append(_p("5. Deviation analysis", "h1"))
    data = [
        ["Measure", "Value", "Meaning"],
        ["Tolerance", f"{c['toleranceM']:.3f} m", "Distance up to which a scan point agrees with the design"],
        ["Scan points evaluated", f"{c['scanPoints']:,}", "After downsampling and cropping to the design"],
        ["Design points", f"{c['designPoints']:,}", "Reference surface the scan was measured against"],
        ["Points within tolerance", f"{c['withinPoints']:,}", f"{c['withinPercent']:.2f}% of evaluated points"],
        ["Points outside tolerance", f"{c['outsidePoints']:,}", f"{100 - c['withinPercent']:.2f}% of evaluated points"],
        ["  of which structural", f"{c['structuralPercent']:.2f}%", f"Beyond tolerance, within {params.get('objectDistanceM')} m"],
        ["  of which objects", f"{c['objectPercent']:.2f}%", f"Beyond {params.get('objectDistanceM')} m: items not in the design"],
        ["Mean / median distance", f"{c['meanMm']:.1f} / {c['medianMm']:.1f} mm", "Absolute distance to the nearest design point"],
        ["95th percentile distance", f"{c['p95Mm']:.1f} mm", "95% of points are closer than this"],
        ["Deviating regions", str(c["deviatingRegions"]), "Structural clusters that passed the size threshold"],
        ["Object regions", str(c["objectRegions"]), "Clusters of objects not in the design"],
        ["Not-observed regions", str(c["notObservedRegions"]), f"{c['notObservedPercent']:.1f}% of design in the scanned area unseen"],
    ]
    table = Table([[_p(_e(x), "cell") if j == 2 and i > 0 else x for j, x in enumerate(row)] for i, row in enumerate(data)],
                  colWidths=[50 * mm, 38 * mm, None], repeatRows=1)
    table.setStyle(theme.data_table_style())
    story.append(table)
    story.append(_p("Points within and outside tolerance are counted from the module's own percentage of the evaluated points.", "caption"))

    # 7. Deviation heatmap -------------------------------------------------------------
    story.append(PageBreak())
    story.append(_p("6. Deviation heatmap", "h1"))
    vmax = float((run.get("heatmap") or {}).get("vmaxM") or params.get("heatmapVmax") or 0.30)
    if heatmap_image and heatmap_image.is_file():
        width = theme.CONTENT_WIDTH
        img = Image(str(heatmap_image))
        img.drawHeight = width * img.imageHeight / img.imageWidth
        img.drawWidth = width
        story.append(img)
        story.append(_p("Figure 1. As-built scan coloured by its absolute distance to the design (3D view and top view), drawn by the deviation module from this run. Grey points are the design; labels are region numbers from section 7.", "caption"))
    else:
        story.append(_callout("The heatmap image was not kept for this run, so it cannot be shown. The measurements above are unaffected.", warn=True))
    legend = _legend(run.get("heatmap"), c["toleranceM"])
    if legend is not None:
        story += [_p("Colour legend: absolute deviation (mm)", "h2"), legend]
    story.append(_p(
        f"Colours follow the Turbo scale from 0 mm (dark blue) to {vmax * 1000:.0f} mm and above (dark red). "
        f"The outlined cell marks the {tol_mm:.0f} mm tolerance: points coloured at or below it agree with the design; "
        f"greens, yellows and reds are beyond tolerance. Colour shows the size of a deviation, not its direction; "
        f"the region table gives the direction.", "body"))

    # 8. Detected regions --------------------------------------------------------------
    story.append(_p("7. Detected regions", "h1"))
    if ctx.regions:
        data = [["#", "Classification", "Severity", "Points", "Centroid X, Y, Z (m)", "Mean (mm)", "Max (mm)"]]
        for r in ctx.regions[:40]:
            data.append([
                str(r.get("id")), _p(_e(REGION_TYPE_LABELS.get(r.get("type"), r.get("type"))), "cell"),
                _e(SEVERITY_LABELS.get(r.get("severity"), r.get("severity"))), f"{r.get('points', 0):,}",
                ", ".join(f"{v:.2f}" for v in r.get("centroid", [])),
                f"{r.get('meanDeviationM', 0) * 1000:+.0f}", f"{r.get('maxAbsDeviationM', 0) * 1000:.0f}",
            ])
        table = Table(data, colWidths=[9 * mm, 40 * mm, 28 * mm, 16 * mm, 38 * mm, 18 * mm, None], repeatRows=1)
        table.setStyle(theme.data_table_style())
        story.append(table)
        if len(ctx.regions) > 40:
            story.append(_p(f"The first 40 of {len(ctx.regions)} regions are listed; the full table is in the archived CSV.", "caption"))
        story.append(_p("Descriptions reported by the module", "h2"))
        for r in ctx.regions[:15]:
            story.append(_p(f"<b>#{_e(r.get('id'))}</b>  {_e(r.get('description'))}  <font color='#6f766f'>(size {' × '.join(f'{v:.2f}' for v in r.get('sizeXyzM', []))} m)</font>", "cell"))
        story.append(_p("Mean deviation is signed: positive means scan points sit inside the room relative to the design surface, negative means behind it.", "caption"))
    else:
        story.append(_callout(f"No deviating regions were detected under the selected tolerance of {c['toleranceM']:.3f} m and the clustering settings in the appendix."))

    # 9. Engineering interpretation ------------------------------------------------------
    story.append(KeepTogether([_p("8. Engineering interpretation", "h1"),
                               _p("The statements below interpret the measured values above; they are readings of the data, not additional measurements.", "small"),
                               Spacer(1, 2 * mm)] + _bullets(ctx.interpretation)))

    # 10. Conclusion -------------------------------------------------------------------
    story.append(_p("9. Conclusion", "h1"))
    conclusion = (
        f"For {_e(ctx.project_label)}, {c['withinPercent']:.1f}% of the evaluated as-built points agree with the design "
        f"within {tol_mm:.0f} mm, with {c['deviatingRegions']} structural deviating region{'s' if c['deviatingRegions'] != 1 else ''}, "
        f"{c['objectRegions']} object region{'s' if c['objectRegions'] != 1 else ''} and {c['notObservedRegions']} "
        f"not-observed region{'s' if c['notObservedRegions'] != 1 else ''}. "
    )
    conclusion += ("Because registration did not improve the fit, these results should be regenerated after a better alignment." if ((reg or {}).get("verdict") or {}).get("improved") is False
                   else "These results describe geometric agreement only and should be read together with the limitations below.")
    story.append(_p(conclusion))
    story.append(_p("Limitations", "h2"))
    story += _bullets(ctx.limitations)

    # 11. Technical appendix -------------------------------------------------------------
    story.append(_p("10. Technical appendix", "h1"))
    rows = [
        ("Run ID", _e(run["runId"])),
        ("Dataset ID", _e(run["datasetId"])),
        ("Deviation parameters", _e(
            f"tolerance {params.get('thresholdM')} m · object distance {params.get('objectDistanceM')} m · "
            f"unobserved distance {params.get('missingDistanceM')} m · voxel {params.get('voxelSize')} m · "
            f"DBSCAN eps {params.get('eps')} m, min points {params.get('minPoints')}, min region {params.get('minRegionPoints')}")),
        ("Heatmap scale", _e(f"Turbo, |deviation| 0 to {vmax} m" + (f", {(run.get('heatmap') or {})['cloudPoints']:,} scan points drawn" if (run.get('heatmap') or {}).get('cloudPoints') else ""))),
    ]
    pre = ctx.preprocessing
    if pre:
        p = pre.get("parameters") or {}
        rows.append(("Preprocessing", _e(f"voxel {p.get('voxelSize')} m · {p.get('nbNeighbors')} neighbours · std ratio {p.get('stdRatio')} · Open3D {pre.get('open3dVersion')}")))
        for d in pre.get("datasets") or []:
            rows.append((f"  {d.get('kind')} cloud", _e(f"{d.get('originalPoints', 0):,} → {d.get('downsampledPoints', 0):,} after voxel grid → {d.get('finalPoints', 0):,} after outlier removal")))
    if reg:
        rows.append(("Registration parameters", _e(", ".join(f"{k} {v}" for k, v in (reg.get("parameters") or {}).items() if v is not None))))
    rows.append(("Archived files", _e(", ".join(name for name in ("deviation_report.json", "deviation_clusters.csv", "deviation_heatmap.html", "deviation_heatmap_cloud.ply", "deviation_heatmap.png")))))
    rows.append(("Processing modules", _e("student1-data-preprocessing (preprocessing), registration / registration_fix.py (alignment), student3-deviation-detection/stage3_deviation.py (deviation, clustering, heatmap)")))
    story.append(_kv(rows))
    return story


def render(ctx: ReportContext, heatmap_image: Path | None, target: Path) -> Path:
    doc = BaseDocTemplate(
        str(target), pagesize=theme.PAGE,
        leftMargin=theme.MARGIN_X, rightMargin=theme.MARGIN_X,
        topMargin=theme.MARGIN_TOP, bottomMargin=theme.MARGIN_BOTTOM,
        title=f"Construction Deviation Analysis Report - {ctx.project_label}",
        author="SiteTwin AI", subject=f"Run {ctx.run['runId']}",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="content")
    cover_frame = Frame(doc.leftMargin, 20 * mm, doc.width, theme.PAGE[1] - 40 * mm, id="cover")
    doc.addPageTemplates([
        PageTemplate(id="cover", frames=[cover_frame], onPage=theme.draw_cover),
        PageTemplate(id="content", frames=[frame], onPage=partial(theme.draw_page_frame, project_label=ctx.project_label, report_id=ctx.report_id)),
    ])
    doc.build(build_story(ctx, heatmap_image))
    return target
