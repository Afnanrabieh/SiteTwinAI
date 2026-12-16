# SiteTwin AI – Registration & Alignment

## Objective

Align the as-built point cloud with the as-designed BIM point cloud.

## Registration Pipeline

1. Point cloud loading
2. Voxel downsampling
3. Normal estimation
4. FPFH feature extraction
5. Multi-attempt RANSAC for global registration
6. Multi-scale Point-to-Plane ICP for fine registration
7. Transformation and aligned point cloud export
8. Interactive 3D visualization

## Dataset

LivingBIM L3_C102

- Design: 300,666 points
- Scan: 2,608,774 points

## Experimental Results

| Metric | Initial Version | Improved Version |
|---|---:|---:|
| Fitness | 3.55% | 48.50% |
| Inlier RMSE | 0.03103 | 0.02239 |

## Execution

Install dependencies:

`pip install -r requirements.txt`

Run the registration:

`python main.py`

## Output Files

- aligned_source.ply
- transformation.npy
- registration_report.json
- index.html

## Current Limitations

The scan coordinate units have not been verified. The current implementation assumes meters.

The improved registration achieves partial alignment. Further geometric validation is required to confirm the orientation and accuracy of the final transformation.

The results are experimental.