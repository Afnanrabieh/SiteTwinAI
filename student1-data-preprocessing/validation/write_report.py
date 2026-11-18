"""Summarize the stored measured evaluation; does not rerun tests or alter data."""
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
with (ROOT/'validation/results/sensitivity.csv').open() as f:
    rows=list(csv.DictReader(f))

def pct(x): return f'{100*float(x):.1f}'
def val(r,k,n=3): return f'{float(r[k]):.{n}f}'
base=next(r for r in rows if r['density_per_surface']=='4000' and r['noise_sigma_m']=='0.008' and r['voxel_m']=='0.05' and r['neighbors']=='20')
table=[]
for r in rows:
    cov=min(float(r[k]) for k in ('wall_x0_coverage','wall_x4_coverage','wall_y0_coverage','wall_y3_coverage','floor_coverage','ceiling_coverage'))
    table.append(f"| {r['density_per_surface']} | {r['noise_sigma_m']} | {r['voxel_m']} | {r['neighbors']}, {r['std_ratio']} | {r['final']} | {r['mixed_voxels']} | {pct(r['precision'])} | {pct(r['recall'])} | {100*cov:.1f} | {pct(r['edge_coverage'])} | {float(r['filtering_seconds'])*1000:.2f} |")
surfaces='\n'.join(f"| {name} | {pct(base[key+'_coverage'])}% |" for name,key in [('Wall x=0','wall_x0'),('Wall x=4','wall_x4'),('Wall y=0','wall_y0'),('Wall y=3','wall_y3'),('Floor z=0','floor'),('Ceiling z=2.8','ceiling')])
text=f'''# SiteTwin AI — technical validation report

**Scope and date:** Review of Part 1 using Open3D 0.19.0, 18 November 2026, on the available MacBook environment. Findings apply to the checked code and synthetic experiments, not real construction scans. The other team members' registration code was not available or executed.

## Review and corrections

- **Fixed normals during unit conversion.** Open3D's general homogeneous transform also multiplied existing normals by the length scale (observed a unit normal becoming length 0.001 when converting mm to m). Uniform unit conversion now scales only point positions and preserves normals and colors. Regression tests cover this and a PLY handoff.
- **Fixed stale success reports on failure.** A failed rerun could leave an earlier `report.json` alongside partial new files. The previous report is now removed before processing begins, after overwrite checks. A failed run may still leave partial PLY files; outputs are not transactional. Always require a successful return and fresh report.
- **Clarified SOR behavior.** The project calls Open3D, not a custom implementation. Its 0.19.0 implementation searches `nb_neighbors` results including the point itself, uses sample standard deviation, and retains positive mean distances strictly below the threshold. Zero-distance or equal-distance degenerate clouds can yield an empty output; this module raises `DataError`. The README was corrected. See [Open3D 0.19 source](https://github.com/isl-org/Open3D/blob/v0.19.0/cpp/open3d/geometry/PointCloud.cpp#L608-L671) and [Open3D PointCloud API](https://www.open3d.org/docs/release/python_api/open3d.geometry.PointCloud.html).
- The original demonstration room contains **four walls and a floor, not a ceiling**. It is left unchanged. A separate six-surface room tests ceiling behavior. Neither room contains doors, openings, beams, clutter or occlusions.
- No registration, frame transformation, or accuracy guarantee is implied by preprocessing. The demo's “registration-ready” text refers to the Open3D input format, not demonstrated compatibility with the other team's unavailable implementation.

## Independent algorithm and regression checks

- A hand-calculated two-voxel fixture checks centroid positions against the production voxel wrapper. A brute-force pairwise-distance implementation checks SOR retained point sets for three settings, including the query-point and sample-standard-deviation conventions. These are small fixtures, not a proof across all inputs.
- For every sensitivity case, `voxel_down_sample_and_trace` membership and centroids are compared to the production `voxel_down_sample` result (nearest-point difference < 1e-10 m). The final traced SOR point set is also compared to production downsampling followed by production SOR. This verifies that the labeled evaluation tracks the same centroids and filtered output for these cases.
- PLY and PCD reads, error conditions, NaN/Inf, sizes, unit scaling, normal preservation, synthetic repeatability, output reload, stale report, demo statistics, and geometry tolerances are covered by the automated suite. Final suite result: **30 passed, 0 failed**. Test count is pytest's parameter-expanded count.
- A mm-to-m test saved, processed and reloaded a PLY through Open3D, checked XYZ against independently reloaded production results, checked normals, and checked the report's unit and scale matrix. PLY itself does **not** reliably encode these units; the JSON report must accompany it. This confirms Open3D-level interoperability only; the separate Registration module was unavailable for an end-to-end test.
- The demo loads the original PLY and the actual output PLY from the returned report. Its counts and percentages are computed from report values; time is the sum of measured per-cloud stage timings, including load and save but excluding plotting and other work. Tests check plotted arrays and report-derived values. Independent camera controls can create visual differences after interaction, so use reset for comparisons. A point-count reduction is not an accuracy score.

## Labeled experiment: methodology

Run `MPLCONFIGDIR=/tmp/sitetwin-mpl .venv/bin/python -m validation.evaluate` from the project root to regenerate measured artifacts. `validation/results/demo_labels.npz` records point labels for the existing demo input, after checking that it exactly equals the fixed-seed generator. Labels 0–4 identify the generating wall/floor and -1 denotes an injected outlier. The separate `labeled_baseline.npz` contains the exact six-surface validation sample, its original geometry, noisy scan, labels and seed. All values are synthetic metres.

For each of 16 combinations, seed 42 samples uniformly on all six 4 × 3 × 2.8 m room surfaces, adds independent zero-mean Gaussian noise (σ 0.008 or 0.03 m), and injects 300 uniformly distributed points within [-1,5] × [-1,4] × [-1,3.8] m. These deliberate outliers can lie near a surface. Point density is 1,000 or 4,000 per surface; voxel size is 0.05 or 0.15 m; SOR settings are (10, 1.0) and (20, 2.0). This is one seed per case, not a statistical confidence interval or a realistic sensor model.

Voxel trace supplies input member indices for each centroid. A **pure outlier voxel** contains only injected points; a **pure geometry voxel** contains only genuine surface samples; **mixed** contains both. We exclude mixed voxels from classification precision and recall, reporting their count rather than assigning an arbitrary label. TP is a pure outlier voxel removed by SOR; FP is a pure geometry voxel removed. Precision = TP/(TP+FP), recall = TP/(all pure outlier voxels). These are **voxel-level SOR** metrics after downsampling, not input-point classification or whole-pipeline detection rates. Some outliers can be absorbed into mixed voxels and some form a shared pure voxel. Uniform, mostly isolated injected noise is an easy test; high precision here cannot be generalized.

Geometry measurements use only surviving pure-geometry voxel centroids; retained outlier and mixed voxels cannot artificially improve scores. On each ideal finite plane, probes spaced at most 0.15 m cover the whole surface including boundaries. Coverage is the fraction within 0.15 m of a surviving pure-geometry centroid, measured in 3D. Edge probes sample 12 ideal room edges at 31 positions each; corner metric is the worst distance of the 8 ideal corners to those centroids. The 95th-percentile centroid-to-nearest **infinite** room plane distance describes surface noise and possible edge averaging; it is not a full bounded-surface error or symmetric Chamfer distance. Nearest distances can be satisfied by an adjacent plane near an edge. These measures do not prove preservation of thin features.

For interpretation only, use provisional tolerances of at least 95% coverage for each surface and the edge probes, all corner distances ≤ 0.15 m, and 95th-percentile centroid-plane distance ≤ 0.06 m. They are chosen for this 3–4 m room and supplied noise, not lecturer standards or construction tolerances. Inspect and tighten them for real requirements.

## Sensitivity results

Every row below is a single measurement, includes only the voxel and SOR calls with validation and cloud construction, excludes file I/O, label tracing and metrics, and is sensitive to warmup, scheduling and hardware. The full CSV contains all six individual coverage values, counts, voxel retention, distances and unrounded timings. Precision/recall, minimum surface coverage and edge coverage are percentages; the SOR column is `(neighbors, std_ratio)`.

| Points / surface | Noise σ (m) | Voxel (m) | SOR | Final | Mixed | Precision % | Recall % | Min surface % | Edge % | Filter ms |
|---:|---:|---:|:---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(table)}

For the 4,000-per-surface, σ 0.008 m, 0.05 m, (20, 2.0) baseline: original {base['original']}, voxelized {base['voxel_points']}, final {base['final']}; {base['tp']} pure outlier voxels removed out of {base['pure_outlier_voxels']}, {base['fp']} pure geometry voxels removed, {base['mixed_voxels']} mixed voxels excluded. Precision {pct(base['precision'])}%, recall {pct(base['recall'])}%; pure geometry voxel retention {pct(base['geometry_voxel_retention'])}%. Baseline surface coverage:

| Surface | Coverage within 0.15 m |
|---|---:|
{surfaces}

Baseline edge coverage is {pct(base['edge_coverage'])}%, worst corner distance {val(base,'max_corner_distance_m')} m and centroid-plane 95th percentile {val(base,'centroid_plane_distance_p95_m')} m. These meet the provisional criteria for that case. Check the CSV for the remaining cases; do not infer the corner/plane criteria from the abbreviated table.

Across these cases a larger voxel usually reduces the final count substantially; it also creates more mixed voxels and can blur or merge geometry. In each paired comparison the (10, 1.0) setting had higher pure-outlier recall than (20, 2.0), but both parameters change, so neither parameter's effect is isolated. Remaining pure-outlier voxels show that SOR did not remove all injected noise. Timings are too short and variable to establish a performance benchmark. Density and noise change the geometry of local neighborhoods; reported counts alone do not measure fidelity.

## Remaining limitations and integration conditions

- Validate actual units and coordinate reference systems externally. The module cannot infer units, orientation, datum, or alignment from XYZ and does not estimate any transform between design and scan. Matrix in JSON maps input to output via scale only.
- The legacy Open3D point cloud API preserves XYZ and supported colors/normals, but not arbitrary PCD fields, intensity, timestamps, labels, or source metadata. PLY does not carry a trustworthy unit/CRS contract. Save JSON alongside PLY; normals/colors are averaged by voxelization. Regenerate normals for registration if appropriate. Partial corruption that the file reader accepts may remain undetected.
- Existing synthetic labels are reproducible only for the saved file's current order; PLY point order changes or edits invalidate them. The validation suite uses a separate six-plane scene and injected noise only. Test multiple seeds, surface types, edge thicknesses, occlusions, uneven density and realistic scans with independently labeled ground truth before claiming real-world precision, recall or preservation.
- A single distance threshold and random samples cannot establish corner/edge integrity at building tolerances. Point-level classification after voxel merging is ambiguous. Mixed voxels and outlier contamination deserve further analysis, as does measurement error in input ground truth.
- PLY files can be loaded with Open3D and the supplied registration example, but the actual teammate's module was unavailable; verify its specific interface, coordinate expectations, unit metadata and any normal/feature requirements together.
- Fixed output filenames and partial failure remain a risk; use a fresh output directory for each run. Large-coordinate numerical precision, large scans, tiled/streaming processing and reproducible performance benchmarking have not been validated.

**Conclusion:** The tested wrappers, synthetic trace correspondence, measured demo values, and Open3D PLY handoff have concrete evidence, and the normal scaling and stale-report defects were corrected. The measurements support the stated synthetic cases and tolerances only. Real-world accuracy, robust feature preservation, and integration with the team's actual registration implementation remain unverified.
'''
(ROOT/'VALIDATION_REPORT.md').write_text(text,encoding='utf8')
