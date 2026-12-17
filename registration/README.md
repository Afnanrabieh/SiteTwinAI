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
