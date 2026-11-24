# LivingBIM L3_C102 — validation report

## Source and provenance

The exact archive is [LivingBIM, Zenodo record 12764203, L3_C102.zip](https://zenodo.org/records/12764203), version v3. The downloaded archive is 859,120,028 bytes and its MD5 `12a1a6709b959826baa72b67b98fc3c5` matches Zenodo's published value. Extraction checked archive paths, symlinks, duplicate names and a size limit; it produced 121 files totaling 4,886,415,749 uncompressed bytes. ZIP decompression also checks each member's CRC. The scan SHA-256 is `d4e329e298a832b19ae925f111d7dbd302dc9158ab55d3e8e65ad054bbca45fe` and is checked against the extraction manifest during processing.

`L3_C102.pts` has a single point-count header followed by seven numeric columns. The reader interprets these as XYZ, intensity and RGB according to the common PTS convention; the inspected record did not establish official column semantics. It validated **all 32,446,855 declared rows** for seven fields, finite values and integral 0–255 RGB. Slice files are separate `.txt` point clouds with RGB before intensity; they are not fed to the PTS reader. The archive also contains panoramas and `L3_HW_C102.ifc`. The IFC is an IFC2X3 Level 3 model with walls and doors and identifies project length units as feet (0.3048 m per foot). Its name identifies the C102 area, but actual spatial correspondence and alignment with the scan were not established.

The scan PTS header and the Zenodo record did **not** establish the scan's unit, datum, CRS or relationship to the IFC. IFC units cannot be transferred to the scan by assumption. The pipeline keeps scan XYZ in **native, unverified units**, applies the identity transform, and does not align the datasets. Do not combine the PLY and IFC as registered geometry or interpret the numerical distances as metres until the dataset provider or independent documentation confirms units and reference frames.

## Processing and performance

The scan's native XYZ bounds were [0.934, -1.078, -3.518] to [7.197, 6.841, 2.662], dimensions [6.263, 7.9190000000000005, 6.18]. All input points were streamed and validated. A first contiguous 10,000-point sample had median nearest-neighbor spacing approximately 0.00245 native units; it is a local sample, not a whole-scan resolution estimate. Initial voxel sizes 0.05 and 0.10 native units are provisional sensitivity choices several times larger than that local spacing, not physical tolerances. Their large reductions make them unsuitable for uncritical use on small features. SOR uses 20 neighbors and standard-deviation ratio 2.0. Selection requires tuning after units, task tolerances and registration needs are established.

The PTS reader processes chunks; voxel centroids and RGB averages are accumulated by a bounded-memory NumPy implementation using Open3D's min-bound-minus-half-voxel grid origin. An automated test compares the results against Open3D voxel downsampling across multiple chunks on a fixture. This is a new implementation, not a call to Open3D's full-cloud voxel function. Open3D performs SOR and writes the PLY. XYZ coordinates are not shifted or rescaled, though voxel centroids change individual positions as expected. RGB is averaged and saved as PLY color; the intensity field is validated but not preserved by the legacy Open3D PLY output. The original PTS is retained. PLY does not encode a trustworthy unit or CRS; keep the JSON report with it.

| Voxel (native units) | After voxel | After SOR | SOR removed (% of voxel points) | Total point reduction | 95th percentile sample-to-output distance (native units) |
|---:|---:|---:|---:|---:|---:|
| 0.05 | 101,617 | 100,098 | 1,519 (1.49%) | 99.692% | 0.0295 |
| 0.1 | 27,628 | 27,342 | 286 (1.04%) | 99.916% | 0.0584 |

The measured processing run took 25.45 s for hashing, validation, both voxel sizes, both SOR runs and output writes, excluding visualization. Validation and sampling took 10.06 s; the shared second pass including input parsing and both voxel accumulations took 14.63 s. Per-size accumulation, SOR, and save timings are in `report.json`; shared read time should not be attributed independently to both sizes. Peak process RSS reported by the OS was 203.2 MiB; this is the process high-water mark, not total system memory or a controlled benchmark. Timing is one run on the available MacBook, not a repeatability or throughput claim.

## Geometry checks

The saved before/after image was visually inspected. The major room surfaces and interior objects are discernible in both samples, but the output is visibly sparser and fine details cannot be guaranteed from a plot. The interactive demo displays deterministic subsets of the 119,731-point source preview and the 100,098-point 0.05 output, capped at 40,000 points per view; the full scan was used for filtering. Systematic stride sampling may miss small or sparsely sampled features.

For the 0.05 output, nearest-neighbor distance from that source sample to the processed cloud has median 0.0192, 95th percentile 0.0295, and maximum 0.2588 native units. 99.993% of sampled input points lie within 0.05 native units of some processed point. The 0.10 result is sparser and its corresponding 95th percentile is 0.0584. These are one-way proximity summaries, not surface error, geometric completeness, or classification accuracy. An unrelated nearby surface can satisfy the query.

The archive's S1 files named wall, floor and ceiling were used as labeled spatial probes. For each file, a deterministic stride limits the sample to about 15,000 points; these labels are dataset annotations, not independent ground truth for outliers or guarantees of correspondence. Distances were computed to the full 0.05 processed cloud; the result is a proximity check, not the fraction of original physical elements retained:

| S1 category | Files | Probes | 95th percentile distance (native) | Probes within 0.05 native units |
|---|---:|---:|---:|---:|
| Wall | 10 | 106,516 | 0.0294 | 99.97% |
| Floor | 1 | 12,972 | 0.0294 | 99.62% |
| Ceiling | 3 | 25,207 | 0.0303 | 98.71% |

The minimum Z was -3.518 in the full scan, -3.510 after voxelization, and -1.155 after SOR. The source contains 132 points below the final minimum. This indicates that the filter eliminated low-extreme voxels, but does **not** prove those original points were noise: averaging changes point positions, and sparse legitimate structure might be removed. Inspect these points and compare alternate SOR settings with the dataset provider before relying on the result. The observed 1.49% SOR removal is a fraction of voxel centroids, not a verified false-positive rate.

## Verification and outstanding work

- The pipeline was run on the actual full archive after checksum verification. Both output PLY files were reloaded with Open3D; tests checked counts, color availability and bounds against the report. Output paths and all parameters, counts, stage timings, native bounds, transform and warnings are in `outputs/livingbim/report.json`.
- The interactive page was generated from the original sample, saved processed PLY and the actual report; its displayed counts and timings were inspected in Chrome. The separate synthetic demo was also regenerated. The full suite after integration: **40 passed, 0 failed**, with one expected NumPy warning from the deliberately truncated-input test.
- The labeled slices cover only S1, not the entire scan. No independently verified outlier labels or geometry ground truth were available, so no real-data precision, recall, accuracy or guarantee that SOR preserves every valid feature is claimed. The two tested voxel sizes vary together with geometry density; the results are not a full parameter optimization.
- Confirm scan units, CRS, origin, RGB/intensity interpretation and IFC/scan correspondence with the dataset authors. Perform tolerance-driven validation of thin structures and sparse regions, compare SOR settings and evaluate registration with the teammate's actual module. The project does not read IFC as a point cloud; conversion to sampled geometry with documented units and frames is required before registration.
- Source and generated real-data files are excluded by `.gitignore`; no dataset has been pushed or merged. Retain the extracted archive and report locally. For another machine, install requirements and rerun the extraction and processing commands in the README.
