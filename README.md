# SiteTwin AI 
### AI-Based Construction Deviation Detection Using Point Clouds

## About the Project

**SiteTwin AI** is a 3D construction inspection system designed to detect and measure geometric deviations between a building's original design and its actual construction.

The system compares a planned 3D building model (BIM) with a LiDAR-generated point cloud representing the as-built structure.

For example, if a wall was designed to be 20 cm thick but was constructed with a different thickness or position, SiteTwin AI aims to identify, measure, and visualize the deviation.

The goal is to help construction professionals improve quality control, detect construction errors earlier, reduce manual inspection efforts, and support better decision-making.

## Main Features

- **BIM and LiDAR Comparison:** Compare planned building geometry with actual construction scans.
- **Point Cloud Processing:** Process and prepare 3D point cloud data for analysis.
- **Automatic Registration:** Align design and as-built point clouds into a common coordinate system.
- **Deviation Detection:** Identify and measure geometric differences between the two models.
- **Deviation Clustering:** Group detected deviations into separate regions.
- **3D Visualization:** Display deviations using interactive, color-coded heatmaps.
- **Inspection Reports:** Present detected deviations and their measurements in a structured report.

## Input Data

The system uses two main data sources:

| Input | Description |
|---|---|
| BIM Model | A 3D representation of the planned building design. |
| LiDAR Point Cloud | A 3D scan representing the actual constructed building. |

Since BIM models and point clouds use different representations, BIM geometry must be converted into a point cloud before comparison.

The initial version focuses on LiDAR data. Camera-based input may be considered as a future extension.

## Algorithms and Methods

| Algorithm / Method | Purpose |
|---|---|
| Voxel Downsampling | Reduce point cloud density while preserving geometric structure. |
| Statistical Outlier Removal | Remove noisy and isolated points. |
| FPFH | Extract geometric features for point cloud matching. |
| RANSAC | Estimate initial alignment between point clouds. |
| ICP | Refine point cloud registration. |
| KD-Tree | Efficient nearest-neighbor search. |
| Distance Computation | Measure geometric deviations. |
| DBSCAN | Group detected deviations into spatial clusters. |

## Technologies

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Open3D | 3D point cloud processing and visualization |
| NumPy | Numerical computations |
| SciPy | Spatial data structures and geometric calculations |
| Streamlit | Interactive web application interface |

**Supported and planned data formats:**
- IFC – BIM model format.
- PLY – 3D point cloud format.
- PCD – Point Cloud Data format.

## Dataset

### LivingBIM

[LivingBIM Dataset – Zenodo](https://zenodo.org/records/12764203)

LivingBIM is the selected dataset for the SiteTwin AI project.

It provides BIM models and building scan data, making it a relevant source for comparing planned building geometry with actual construction conditions.

The dataset will serve as the primary source for design and as-built data used in the system.

## Expected Output

The system is designed to provide an interactive inspection interface where users can:

- Upload a BIM model and its corresponding LiDAR scan.
- Configure a deviation threshold (e.g., 3 cm).
- Run an automatic geometric comparison.
- View the building in an interactive 3D environment.
- Identify deviations through color-coded heatmaps.
- Examine detected regions and their measurements.
- Generate a summary inspection report.

## Evaluation

System performance will be evaluated based on:

- Deviation detection accuracy.
- Point cloud registration quality.
- Processing time.
- Sensitivity to noise.
- Effects of different point cloud densities.
- Performance of different algorithm configurations.

## Future Enhancements

- Support for additional BIM and point cloud formats.
- Camera-based 3D reconstruction.
- Automatic classification of construction deviations.
- Advanced inspection reports and historical comparisons.
- Support for larger and more complex construction environments.

##  Project Information

**Project Name:** SiteTwin AI  
**Domain:** Point Clouds, 3D Geometry Processing, Construction Technology  
**Course:** Point Clouds & Algorithms  
**Programming Language:** Python  
**Dataset:** LivingBIM


