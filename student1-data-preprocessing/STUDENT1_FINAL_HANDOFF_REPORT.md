# Student 1 — final LivingBIM handoff report

Date: 18 November 2026. Source: [LivingBIM L3_C102, Zenodo record 12764203](https://zenodo.org/records/12764203), archive MD5 `12a1a6709b959826baa72b67b98fc3c5` verified before extraction. No registration, alignment or deviation detection was performed. **The two clouds must not be treated as physically compatible until the scan's units and frame are established.**

## Student 1 checklist

| Requirement | Status | Evidence / qualification |
|---|---|---|
| Exact real as-built scan obtained and processed | PASS | All 32,446,855 PTS records validated; full input processed. SHA-256 in scan report. |
| Actual IFC model inspected and converted | PASS | IFC2X3 model; 109 represented elements converted, zero reported conversion failures; sampled PLY and per-element manifest. |
| IFC units and placement | PASS | IFC project length is international foot, 0.3048 m; object placement chains resolved by IfcOpenShell in project frame. Local/world comparison test passed. |
| Scan unit, origin and CRS | NOT VERIFIED | PTS header gives a count, not reliable unit/CRS metadata; dataset record did not document these. Coordinates retained unchanged in native units. |
| Relative scan/model compatibility and alignment | NOT VERIFIED | IFC output metres/project frame; scan native unknown frame. Cloud bounding boxes differ; no correspondence or alignment was established. Default real handoff stops with status 2. |
| Surface sampling and design PLY | PASS | 507,992 IFC surface samples; 300,666 after 0.03 m voxel; PLY reload and bounds checked. Sampling is approximate and does not preserve IFC semantics. |
| Scan PLY and geometry sensitivity | PASS | 0.01 native-unit voxel, no SOR, 2,608,774 points; 0.01/0.02/0.05/0.10 comparisons and slice proximity checks below. |
| Geometry correctness and preservation of all openings / fine features | NOT VERIFIED | Vertex and sampled-slice proximity are limited checks; no independently labeled surface ground truth or physical tolerances. IFC has no IfcOpeningElement / IfcRelVoidsElement in this model. |
| Low-Z points investigated | PASS | All 132 extracted for inspection; their identity as noise or valid geometry remains **NOT VERIFIED**. The conservative output preserves nearby representatives. |
| Metadata, counts, bounds and coordinate transformations | PASS | Separate JSON reports and `handoff.json` record source hashes, counts, bounds, units and transforms. PLY alone does not provide the unit/CRS contract. |
| Real handoff example and separate interactive views | PASS | Both files load with Open3D; reports/counts checked; browser page shows separate design and scan views. Rotation/zoom controls present; automated drag interaction was not independently verified. |
| Existing functionality / regression suite | PASS | Synthetic handoff and real-data demos preserved; final run **50 passed, 0 failed**, one expected NumPy warning from truncated-input test. |
| End-to-end execution with Student 2's actual registration module | NOT VERIFIED | That module was not provided; scan units, frame and alignment remain unresolved. |
| GitHub protection | PASS | `data/livingbim/` and `outputs/livingbim/` are in `.gitignore`; no push, merge or dataset upload performed. |

## Deliverables and machine-readable contract

- Design: `outputs/livingbim/design/design_processed.ply` — 300,666 points; SHA-256 `4b1cb4c4802a647abd6dc5b398f3378e74f89995793ce8942e030e7028e9c896`.
- Scan: `outputs/livingbim/handoff_scan/processed_voxel_0.01.ply` — 2,608,774 points; SHA-256 `599ffb6432e79f7d9d4ad6c0ecb94e8d835d8055c280e288452af9b2b407282b`.
- Joint manifest: `outputs/livingbim/handoff.json`.
- Design report with per-element GUIDs and resolved placements: `outputs/livingbim/design/design_report.json`.
- Scan report: `outputs/livingbim/handoff_scan/report.json`.
- Interactive local page: `outputs/livingbim/handoff_demo.html`; code regenerates it using the current reports and PLY files.
- Original IFC and scan remain at `data/livingbim/extracted/L3_C102/`; the raw scan and original IFC were not edited. Archive extraction manifest contains source hashes.

## Final metadata investigation and independent audit

The [official record](https://zenodo.org/records/12764203) and its [metadata API](https://zenodo.org/api/records/12764203) describe as-designed BIM and as-built point clouds for one facility, but specify no scan unit, CRS, coordinate origin, or IFC-to-PTS transform. The title and filenames `L3_C102.pts` and `L3_HW_C102.ifc` support an area-pairing hypothesis; they do **not** independently prove identical physical coverage or registration. The authors’ [institutional abstract](https://pure.kfupm.edu.sa/en/publications/livingbim-dataset-as-designed-and-as-built-dataset-for-an-academi/) likewise describes one facility without this mapping. The conference paper’s full text returned HTTP 403 in this environment, so it was not reviewed; do not interpret its absence here as evidence that no documentation exists.

The PTS file has a point-count header without a unit, CRS or origin. The archive manifest lists the PTS, IFC, semantic slice files, and three panorama sidecars. Those sidecars contain numerical `position` and `orientation` values, but provide neither unit definitions nor a documented mapping to the PTS or IFC. The IFC project defines feet via its IfcUnitAssignment and a 0.3048-metre conversion. Its geometric context has an origin and true-north direction, and the IfcSite contains reference latitude, longitude and elevation fields; the underlying datum, reliability, relationship of those fields to the scan, and scan origin are not established. These IFC fields cannot be used to assign a unit or CRS to the PTS.

To resolve this blocker, obtain the dataset authors’ scan export metadata or calibration documentation stating the PTS coordinate unit, origin/axes and reference frame, confirmation that this IFC covers C102, and a documented IFC-to-scan coordinate relationship or common surveyed control points. Until then no numeric scale, offset or alignment has been inferred. A fresh independent Open3D audit reloaded both PLY files, verified all XYZ values finite, checked counts and bounding boxes against the manifest, checked SHA-256 for both PLYs and sources, and rechecked the Zenodo archive MD5. The scan has colors; the design sample has no colors. The audit output is `outputs/livingbim/independent_audit.json`; run `.venv/bin/python -m examples.audit_handoff` to repeat it. This is an integrity check, not independent proof of geometry or frame compatibility.

Two implementation safeguards were added during this review: the real handoff checks PLY hashes against the supplied manifest, as well as counts, bounds and reported units; voxel-size combinations whose formatted filenames would collide are rejected before processing. Regression tests cover both. SHA checks detect accidental differences from this manifest; they do not authenticate a manifest that has itself been changed.

## IFC conversion and frame details

IfcOpenShell 0.8.5 uses `use-world-coords=True` to resolve element placement chains and `convert-back-units=False` to emit SI metre geometry. “World” here means IFC project coordinates, **not** verified georeferenced coordinates or scan coordinates. The source unit scale was independently read as 0.3048. A regression test compares vertices generated in element-local coordinates after the resolved placement and unit conversion against IfcOpenShell world-coordinate vertices for all 109 represented elements. See [IfcOpenShell geometry processing](https://docs.ifcopenshell.org/ifcopenshell-python/geometry_processing.html) and [geometry settings](https://docs.ifcopenshell.org/ifcopenshell/geometry_settings.html).

Included elements by IFC type: `{'IfcSlab': 1, 'IfcColumn': 3, 'IfcWallStandardCase': 9, 'IfcCovering': 5, 'IfcBuildingElementProxy': 9, 'IfcPlate': 2, 'IfcDoor': 1, 'IfcMember': 10, 'IfcBeam': 69}`. The represented element geometry was triangulated, then independently sampled in proportion to triangle area with seed 42 and nominal 0.03 m spacing (roughly 1/0.03² samples per m²). This is a nominal density, **not** a maximum distance guarantee. A 0.03 m voxel filter was applied to the sampled design; SOR was not applied to modeled surfaces. The two unrepresented parent elements are an IfcCurtainWall and an IfcElementAssembly. Inspection of their IfcRelAggregates found respectively 13 represented panel/door/mullion children and 69 represented beam children; all 82 children are included among the 109 converted elements. The parent objects themselves have no independent representation, so are not separately sampled. This verifies their recorded children, not model completeness. The source IFC has zero `IfcOpeningElement` and zero `IfcRelVoidsElement` entities; represented door/wall meshes are converted as supplied, but the completeness or correctness of openings cannot be inferred. Internal faces and overlapping geometry may be sampled; curves, non-element/representation-free objects, and unsupported or absent geometry are not reconstructed. Conversion records per-element GUIDs, triangles, sample counts, area and source-unit placement matrices. The PLY has no semantic hierarchy; preserve the original IFC.

Design processed bounds in metres: min `[5.6261000000026975, 20.937205703862944, 177.61088329085024]`, max `[13.969999999999455, 29.301095420968505, 182.60060000000007]`. The 1,098 mesh vertices are not a complete surface accuracy reference: 95% are within 0.0325 m of the processed sample, maximum 0.0513 m; 1 vertex is farther than 0.05 m. This does not establish opening, edge or thin-feature completeness.

## Scan sensitivity and low-Z investigation

The scan retains its original unknown native unit and identity input-to-output transform. Its original XYZ bounds were `{'min': [0.934, -1.078, -3.518], 'max': [7.197, 6.841, 2.662], 'dimensions': [6.263, 7.9190000000000005, 6.18]}`. The table uses the same deterministic 119,731-point source sample for all one-way nearest-output measurements; distances are native units, not metres. Smaller voxels improve these sampled proximity values, but sample distance does not prove geometric accuracy or distinguish noise from structure. SOR removes voxel centroids, not raw input points.

| Voxel (native) | SOR (20, 2.0) | Final points | Total reduction | Sample-to-output p95 (native) | Low-Z source points within 0.01 native |
|---:|:---:|---:|---:|---:|---:|
| 0.01 | no | 2,608,774 | 91.960% | 0.00585 | 132 / 132 |
| 0.01 | yes | 2,557,583 | 92.118% | 0.00587 | 0 / 132 |
| 0.02 | yes | 649,876 | 97.997% | 0.01170 | 0 / 132 |
| 0.05 | yes | 100,098 | 99.692% | 0.02947 | 0 / 132 |
| 0.1 | yes | 27,342 | 99.916% | 0.05842 | 3 / 132 |

The 132 raw points below Z = -1.155 occupy XYZ bounds `[1.226, 1.765, -3.518]` to `[1.731, 5.768, -1.194]`. Their median nearest **other low-Z point** distance is 0.0050 native units, indicating local clusters; this alone does not determine whether they are scanner artifacts or valid sparse geometry. For 0.01 without SOR, all 132 have an output representative within 0.01 native units, maximum nearest distance 0.00497; averaging means the exact source points are not guaranteed to remain. With 0.01 plus SOR none are within 0.01 native units of the final cloud. The earlier 0.05-plus-SOR output also eliminated low-extreme voxels. No labels establish the correct classification, so the conservative handoff intentionally skips SOR and retains these regions; the optional SOR comparison outputs remain available.

Semantic slice probes from the archive sample walls, floor, ceiling, door and windows across S1–S4, not independent ground truth. For the 0.01/no-SOR output:

| Dataset-labeled category | Probes | p95 nearest distance (native) | Within 0.05 native |
|---|---:|---:|---:|
| wall | 253,355 | 0.00582 | 100.00% |
| floor | 114,927 | 0.00580 | 100.00% |
| ceiling | 178,826 | 0.00587 | 100.00% |
| door | 1,929 | 0.00584 | 100.00% |
| window | 53,589 | 0.00595 | 100.00% |

These are one-way nearest-point checks; nearby unrelated surfaces can satisfy them, and subsampling can miss small objects and holes. Door/window label proximity does not prove that openings or their boundaries are preserved. Probes and exact metrics are in `outputs/livingbim/handoff_validation.json`. Additional sampled vent and light probes had 95th-percentile distances of 0.00594 and 0.00580 native units respectively for the 0.01/no-SOR output; these labels provide only one-way proximity evidence, not thickness or topology validation. For the IFC, the processed sample has a 95th-percentile nearest distance of 0.03328 m for 554 beam mesh vertices and 0.02363 m for 80 member vertices. These measurements do not verify their interior surfaces or boundaries. More parameter and geometry testing, particularly thin features and actual registration requirements, is needed once units are confirmed.

## Running and verification

From VS Code with the project folder open and dependencies installed:

```sh
.venv/bin/python -m examples.handoff_demo
.venv/bin/python -m examples.registration_input --real --inspect-unresolved
.venv/bin/python -m examples.audit_handoff
.venv/bin/python -m pytest -q
```

The second command verifies SHA-256 and point counts against the handoff manifest, checks report units, and is **inspection only**; it emits a warning, it is not authorization or evidence to perform registration. Without the flag, the example loads/checks the files and returns exit status 2. Report, PLY, and manifest paths can be overridden via its command-line arguments; the selected manifest must match the chosen PLY hashes and reported units. The synthetic command `.venv/bin/python -m examples.registration_input` remains available. To regenerate both outputs and the joint manifest from the extracted original files, run `.venv/bin/python -m examples.prepare_handoff`; this overwrites generated handoff outputs. Recreate the page with the first command above. To reproduce the smaller SOR comparison, run `.venv/bin/python -m examples.sensitivity_scan`, followed by `.venv/bin/python -m examples.handoff_validation` and `.venv/bin/python -m examples.design_validation`; the first command overwrites only the generated sensitivity folder, and the second requires the existing 0.05 and 0.10 comparison outputs. No registration is performed.

**Student 2 next steps:** obtain authoritative scan unit/CRS/origin and the IFC-to-scan relationship from the dataset provider or independently validated survey metadata; verify if and how units should be standardized; confirm that the IFC is the intended area; choose an initialization and registration strategy only after resolving these questions. Continue to preserve the original files and record every subsequent transform. No claim of scan-to-BIM accuracy is supported by this handoff.

**Completion decision:** The implemented Student 1 loading, conversion, preprocessing, reporting, and inspection handoff have been exercised and are ready to deliver with their documented limitations. The real pair is **not verified safe for registration** until the outstanding scan unit, frame, physical-area correspondence and integration questions above are resolved; these cannot be truthfully marked PASS from the available evidence.
