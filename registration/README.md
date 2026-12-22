# SiteTwin AI - Registration and Alignment



This module aligns the as-built point cloud with the design
point cloud using rigid registration.

## Pipeline

1. Point cloud loading
2. Synthetic transformation
3. Voxel downsampling
4. Normal estimation
5. FPFH feature extraction
6. RANSAC global registration
7. ICP fine registration
8. Evaluation
9. 3D visualization

## Installation

pip install -r requirements.txt

## Run

python main.py

The module is also callable as a library, which is how the FastAPI service runs it: see
`backend/app/services/registration.py`, which calls `prepare_point_cloud`, `run_ransac`,
`run_icp` and `evaluate` directly. Each of those takes its distances and voxel size as
optional arguments, falling back to `config.py` when they are omitted, so a run started
from the web uses the same code as `python main.py`.

The service deliberately skips two things `main.py` does: `APPLY_TEST_TRANSFORMATION`,
which rotates the scan by a known amount so the module can measure itself against that
known answer, and `visualize`, which opens a desktop window.

## Visualization

python -m http.server 8000 --directory outputs

## Outputs

- aligned_source.ply
- transformation.npy
- registration_report.json
- index.html

## Current status

Initial implementation using synthetic point clouds.
Real LivingBIM registration has not been validated.

Feature matching can settle on a confidently wrong orientation where a room's walls are
near-symmetric: on the bundled synthetic pair it drops fitness from about 0.97 to about
0.33 while rotating the scan 23 degrees. `student3-deviation-detection/registration_fix.py`
was written for that case and is the method the web application uses by default; this one
is offered alongside it. Both report their own before-and-after fitness, so the web page
can say when an alignment fits worse than no alignment at all.
