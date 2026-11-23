# SiteTwin AI — Part 1: Data & Preprocessing

A standalone Python module that prepares two **unaligned** point clouds for a separate registration stage. The bundled 4 × 3 × 2.8 m room and noisy scan are synthetic; they are not construction-site measurements. This project calls Open3D's voxel and statistical filters; it does not implement them from scratch or perform registration, ICP, RANSAC, deviation detection, or clustering.

## LivingBIM real-data demonstration

The specific LivingBIM L3_C102 archive comes from [Zenodo record 12764203](https://zenodo.org/records/12764203). The archive and all generated outputs are not included in Git. After installing the dependencies in the setup section, download the exact archive from the record into the expected folder (about 859 MB; extraction needs approximately 4.9 GB of additional space):

```sh
mkdir -p data/livingbim
curl -fL -o data/livingbim/L3_C102.zip 'https://zenodo.org/records/12764203/files/L3_C102.zip?download=1'
```

Then, from the project folder, run:

```sh
.venv/bin/python -m examples.livingbim_extract
.venv/bin/python -m examples.livingbim_demo --process
```

Extraction verifies Zenodo's published MD5 before writing and refuses to overwrite existing extracted files. The second command processes **all** declared `.pts` records, saves two PLY outputs and a JSON report in `outputs/livingbim`, and opens a local interactive browser visualization. It may take several minutes and considerable disk space. To reopen a previous result without preprocessing again, use:

```sh
.venv/bin/python -m examples.livingbim_demo
```

The display uses deterministic subsets for browser performance; reported counts and voxelization use the entire input. The PTS scan's coordinate units and CRS are unverified: coordinates are preserved in native units with an identity transform, and voxel sizes 0.05 and 0.10 are in **native units**, not asserted metres. The accompanying IFC has its own unit information, which must not be assumed to apply to the scan. The full scan and model have not been registered here. The streaming voxel implementation uses NumPy centroid aggregation and the Open3D voxel origin; statistical outlier removal uses Open3D. PLY contains XYZ and RGB; the original PTS is kept because its intensity column is not retained in the output. The original synthetic demo remains available separately below. See `LIVINGBIM_VALIDATION_REPORT.md` for measured results and limitations.

## Student 1 real-data handoff

The actual IFC-derived design and the conservative real scan outputs are described in [STUDENT1_FINAL_HANDOFF_REPORT.md](STUDENT1_FINAL_HANDOFF_REPORT.md). In a VS Code terminal opened at this project folder:

```sh
.venv/bin/python -m examples.handoff_demo
.venv/bin/python -m examples.registration_input --real --inspect-unresolved
```

The first command opens separate design and scan comparisons in the browser. The second **only inspects** both PLY files; it does not establish compatibility or perform alignment. Without `--inspect-unresolved`, the real-data example stops with exit status 2 after its warning. Use `--design-report`, `--scan-report`, `--design-ply`, `--scan-ply`, and `--manifest` to configure paths. The manifest must contain the correct SHA-256 hashes and counts for the selected PLY files; integrity and unit checks do not establish geometric compatibility. Generated reports are excluded from Git: first run `.venv/bin/python -m examples.generate_and_experiment` on a fresh checkout, then run the original synthetic example with `.venv/bin/python -m examples.registration_input`.

The recommended scan output uses a 0.01 **native-unit** voxel and skips SOR so uncertain low-Z points are not discarded. The IFC design uses a nominal 0.03 m area-weighted surface sampling density and 0.03 m voxel. The scan unit and its frame are unknown; model coordinates are IFC project coordinates converted from feet to metres. They must not be treated as registered or physically compatible. The metadata, reports, and original IFC must accompany the PLY files.

After installing the updated requirements and extracting the archive, regenerate both real clouds and the manifest with `.venv/bin/python -m examples.prepare_handoff`. This overwrites generated handoff outputs and may take a minute or more. Then regenerate the demo with `.venv/bin/python -m examples.handoff_demo`. Large data and outputs remain excluded from Git.

## Interactive macOS demonstration

In VS Code, open this project folder, then run this single command in the integrated terminal (after the one-time setup below):

```sh
.venv/bin/python -m examples.demo
```

The command reruns the actual pipeline on the bundled synthetic design and simulated scan, then opens a local, self-contained page in your default browser. Each dataset has side-by-side **Before** and **After** views and measured point counts, total reduction and per-cloud processing time. Drag a view to rotate it; scroll or pinch over it to zoom. The cameras are independent and start with the same axes and viewpoint. Plotly's toolbar offers camera reset and image export. The page works offline after dependencies are installed and requires a WebGL-capable browser. If the browser does not open, open `outputs/demo/index.html` manually. The command overwrites the demo's generated files in `outputs/demo`; the report there records the exact run. Use `--no-open` to generate without launching a browser. Timings are the sum of the per-cloud measured pipeline stages, including load and save but excluding visualization, and will vary between runs.

## Setup

Python 3.10–3.12 is recommended; use an Open3D-supported 64-bit platform. From this directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m examples.generate_and_experiment
```

Generated outputs and reports are excluded from Git; run the generator after cloning before using examples that read `outputs/default/report.json`. The generator uses a fixed NumPy seed, writes `data/synthetic/{design,as_built}.ply`, runs the default pipeline, saves headless before/after images, and writes six experiment runs and `outputs/experiment.csv`. Running it again replaces generated files. Results can differ slightly with library version, platform, or threading; timings and memory are machine-specific.

For your own files:

```sh
python -m sitetwin --design path/design.ply --as-built path/scan.pcd --output outputs/my_run --design-unit mm --as-built-unit m --output-unit m --voxel-size 0.05 --nb-neighbors 20 --std-ratio 2.0
```

The two source units are mandatory and supplied by the user. PLY/PCD generally cannot be trusted to contain standardized unit metadata; coordinates alone cannot establish units. Confirm the source units and coordinate reference systems with the dataset provider. Output coordinates, bounds and voxel size use `--output-unit`; no centering, rotation or alignment is applied. The 4×4 column-vector matrix in the report maps input coordinates to output coordinates and currently contains only unit scale. Each cloud retains its own coordinate frame. The transform is not an estimated relationship between clouds. Large world coordinates can reduce numerical precision; use an explicitly documented origin strategy with the registration team if necessary. Use a projected metric coordinate system, not geographic latitude/longitude.

The general PLY/PCD pipeline does not directly read IFC/BIM. The separate LivingBIM handoff workflow above converts the specific IFC model with IfcOpenShell and records its sampling density, coordinate frame and units. Obtain a real scan and design representation with known units, frame/origin, scan coverage and appropriate permission; confirm these before comparison.

## Python API and registration contract

```python
from sitetwin import Config, run_pipeline, load_cloud
report = run_pipeline('design.ply', 'scan.pcd', 'outputs/run',
                      Config(design_unit='mm', as_built_unit='m', voxel_size=0.05))
design = load_cloud(report['datasets']['design']['output_file'])
scan = load_cloud(report['datasets']['as_built']['output_file'])
```

`run_pipeline` returns the same JSON-compatible dictionary written to `report.json` (schema `1.0`). Each dataset entry contains the input and output paths, point counts, source/output units, input-to-output transform, bounds before and after filtering, stage timings, warnings and attribute availability. Saved file paths in the report are absolute and describe the machine that ran it; after moving a run folder, use the filenames `design_processed.ply` and `as_built_processed.ply` in that folder. `examples/registration_input.py` illustrates loading. Open3D PLY preserves XYZ and supported colors/normals; arbitrary PCD fields, intensities, labels, timestamps and sensor metadata are **not** preserved by this legacy point-cloud API. Normals/colors are averaged during voxelization; compute or re-estimate normals and features as needed downstream. Nonfinite XYZ, colors or normals are rejected, not silently dropped. Empty, unreadable, unsupported, and missing files produce `DataError`; the CLI returns a nonzero exit status. A failed multi-file run can leave partial outputs, but the previous report is removed at the start of a rerun; use a fresh output directory for each run. Review bounds and warnings; normal filtering can alter geometry. Output PLY files must not overwrite an input.

## Method and academic explanation

A point cloud is a set of 3D coordinates, optionally with attributes such as color and surface normals. The design cloud approximates planned surfaces; the scan samples observed surfaces. Preprocessing makes them manageable without presuming that they coincide.

**Voxel downsampling:** Open3D partitions space into cubes and replaces points within each occupied cube with their centroid. Smaller cubes retain more detail but cost more storage and computation; larger cubes reduce density but can blur edges, merge nearby surfaces and erase thin objects. A voxel is measured in output units. Hash-grid implementations are typically expected O(n) time and O(n) memory, but actual performance depends on implementation and data. Voxel centroids and membership depend on the point cloud's bounds; do not expect point-to-point correspondence between clouds.

**Statistical outlier removal (SOR):** Open3D 0.19 computes mean distance over `nb_neighbors` nearest search results (including the query point itself), then retains positive mean distances strictly below the global mean plus `std_ratio` times the sample standard deviation. Degenerate clouds with zero distances or identical distance statistics can yield no retained points, which this module reports as an error. Neighbor search typically builds a spatial index (often roughly O(n log n) construction and query cost, plus neighbor-dependent work; worst cases and actual Open3D behavior vary), with O(n) index/statistic storage and temporary neighbor storage. Lower ratios are stricter; increasing neighbors changes the neighborhood scale. A global threshold may remove valid sparse edges or retain clustered noise, especially with uneven scan density. Downsampling first changes the density and hence SOR's behavior; compare parameters on the actual geometry.

Point counts alone do not establish quality. Compare before/after plots, local features, coverage and registration outcomes. The reported outlier percentage uses the **downsampled** count as denominator; voxel reduction uses the original count. Bounds before filtering are measured after unit conversion. Timings use a monotonic wall clock and exclude plot generation. In the experiment CSV, RSS values are process resident memory snapshots before and after each complete pair, **not peak memory or per-stage allocation**. For a rigorous benchmark use repeated independent processes, warmups, peak RSS and larger real scans. Processing copies clouds and can need several times the raw XYZ memory; use spatial tiling or streaming for large scans (not implemented here).

## Experiment and limitations

See `outputs/experiment.csv` for actual measured results. The script tests voxel sizes 0.03, 0.05 and 0.10 m with SOR settings (10, 1.0) and (20, 2.0) on the same seeded synthetic scan. These are sensitivity comparisons, not accuracy estimates or evidence of performance on real construction data. Noise is independent Gaussian (σ = 0.008 m), with 300 uniformly scattered outliers; there are no occlusions, moving objects, real scanner artifacts or actual deviations. Refer to the images and counts; assess edge retention and noise against labeled reference data before choosing parameters for a real project.

The point count and bounding box may change as expected when sparse valid extrema are filtered. Unit declarations cannot be independently verified, and geometric validity does not establish matching reference frames. Open3D's reader can emit warnings for malformed files; the module rejects empty decoded results, but a reader that accepts a partially damaged file may not detect all corruption. Pipeline output is not transactional. Values such as voxel size and thresholds require dataset-specific tuning. Tests exercise PLY/PCD, errors, invalid coordinates, densities, parameters, conversion, round-trip geometry and reproducibility.

## Lecturer presentation

“My contribution prepares a planned point cloud and an as-built scan for the registration team. I validate file contents and finite coordinates, convert explicitly declared units while recording the scale transform, then call Open3D's voxel downsampling and statistical outlier filters. The pipeline saves PLY clouds and a JSON report with counts, bounds, settings, timings and warnings. A seeded synthetic room provides repeatable tests and a six-setting sensitivity experiment; it is not real LiDAR evidence. The output clouds remain in their original coordinate frames, and the registration team is responsible for alignment.”

### Measured synthetic comparison

The following are the generated scan results from one run on this machine (20,300 input points). Full pair-processing times and resident-memory snapshots are in the CSV; timings include both clouds and file writes.

| Voxel (m) | Neighbors | Std. ratio | After voxel | Final | SOR removed (%) | Pair time (s) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.03 | 10 | 1.0 | 17,866 | 17,595 | 1.52 | 0.025 |
| 0.03 | 20 | 2.0 | 17,866 | 17,616 | 1.40 | 0.029 |
| 0.05 | 10 | 1.0 | 13,719 | 13,450 | 1.96 | 0.018 |
| 0.05 | 20 | 2.0 | 13,719 | 13,479 | 1.75 | 0.025 |
| 0.10 | 10 | 1.0 | 5,329 | 5,083 | 4.62 | 0.009 |
| 0.10 | 20 | 2.0 | 5,329 | 5,113 | 4.05 | 0.011 |

Larger voxels retained fewer points in this sample; the two SOR settings also produced different counts. Both neighbor count and ratio change between the paired settings, so this experiment cannot isolate either parameter's individual effect. RSS snapshots ranged from 206.9 to 208.8 MB in this process; these are not peak measurements. The reported times are single, short runs and should not be treated as stable benchmarks. Counts alone cannot determine which setting best preserves useful detail.

For the independent, labeled synthetic accuracy and geometry review, see [VALIDATION_REPORT.md](VALIDATION_REPORT.md).
