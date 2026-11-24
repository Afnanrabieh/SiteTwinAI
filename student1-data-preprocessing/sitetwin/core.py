"""Validated, independently usable point-cloud preprocessing and handoff."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import json
import logging
import math
import time
from typing import Any

import numpy as np
import open3d as o3d

LOG = logging.getLogger(__name__)
UNIT_METERS = {'m': 1.0, 'cm': 0.01, 'mm': 0.001, 'ft': 0.3048}

class DataError(ValueError):
    """An input cloud or configuration cannot be safely processed."""

@dataclass(frozen=True)
class Config:
    design_unit: str
    as_built_unit: str
    output_unit: str = 'm'
    voxel_size: float = 0.05
    nb_neighbors: int = 20
    std_ratio: float = 2.0

    def __post_init__(self) -> None:
        for unit in (self.design_unit, self.as_built_unit, self.output_unit):
            if unit not in UNIT_METERS:
                raise DataError(f'Unsupported unit {unit!r}; choose {list(UNIT_METERS)}')
        if not math.isfinite(self.voxel_size) or self.voxel_size <= 0:
            raise DataError('voxel_size must be finite and positive')
        if isinstance(self.nb_neighbors, bool) or not isinstance(self.nb_neighbors, int) or self.nb_neighbors < 2:
            raise DataError('nb_neighbors must be an integer >= 2')
        if not math.isfinite(self.std_ratio) or self.std_ratio <= 0:
            raise DataError('std_ratio must be finite and positive')

def validate_cloud(cloud: o3d.geometry.PointCloud) -> None:
    points = np.asarray(cloud.points)
    if not len(points):
        raise DataError('Point cloud is empty or could not be decoded')
    if not np.isfinite(points).all():
        raise DataError('Point coordinates contain NaN or infinity')
    for name in ('colors', 'normals'):
        values = np.asarray(getattr(cloud, name))
        if len(values) and (len(values) != len(points) or not np.isfinite(values).all()):
            raise DataError(f'Invalid {name} values')

def load_cloud(path: str | Path) -> o3d.geometry.PointCloud:
    path = Path(path)
    if path.suffix.lower() not in ('.ply', '.pcd'):
        raise DataError(f'Unsupported format: {path.suffix}; use PLY or PCD')
    if not path.is_file():
        raise DataError(f'File not found: {path}')
    if path.stat().st_size == 0:
        raise DataError(f'Empty file: {path}')
    try:
        cloud = o3d.io.read_point_cloud(str(path), remove_nan_points=False, remove_infinite_points=False)
        validate_cloud(cloud)
    except Exception as exc:
        if isinstance(exc, DataError):
            raise DataError(f'{path}: {exc}') from exc
        raise DataError(f'Cannot read {path}: {exc}') from exc
    return cloud

def bounds(cloud: o3d.geometry.PointCloud) -> dict[str, Any]:
    validate_cloud(cloud)
    low, high = cloud.get_min_bound(), cloud.get_max_bound()
    return {'min': low.tolist(), 'max': high.tolist(), 'dimensions': (high-low).tolist()}

def convert_units(cloud: o3d.geometry.PointCloud, source: str, target: str) -> tuple[o3d.geometry.PointCloud, np.ndarray]:
    validate_cloud(cloud)
    if source not in UNIT_METERS or target not in UNIT_METERS:
        raise DataError('Unknown unit')
    factor = UNIT_METERS[source] / UNIT_METERS[target]
    matrix = np.diag([factor, factor, factor, 1.0])
    result = o3d.geometry.PointCloud(cloud)
    # Units scale positions only; Open3D.transform also scales normal vectors.
    result.points = o3d.utility.Vector3dVector(np.asarray(result.points) * factor)
    validate_cloud(result)
    return result, matrix

def downsample(cloud: o3d.geometry.PointCloud, voxel_size: float) -> o3d.geometry.PointCloud:
    validate_cloud(cloud)
    if not math.isfinite(voxel_size) or voxel_size <= 0:
        raise DataError('voxel_size must be finite and positive')
    result = cloud.voxel_down_sample(voxel_size)
    validate_cloud(result)
    return result

def remove_outliers(cloud: o3d.geometry.PointCloud, nb_neighbors: int, std_ratio: float) -> o3d.geometry.PointCloud:
    validate_cloud(cloud)
    if isinstance(nb_neighbors, bool) or not isinstance(nb_neighbors, int) or nb_neighbors < 2 or nb_neighbors >= len(cloud.points):
        raise DataError('nb_neighbors must be >= 2 and less than the downsampled point count')
    if not math.isfinite(std_ratio) or std_ratio <= 0:
        raise DataError('std_ratio must be finite and positive')
    result, _ = cloud.remove_statistical_outlier(nb_neighbors=nb_neighbors, std_ratio=std_ratio)
    validate_cloud(result)
    return result

def save_cloud(path: str | Path, cloud: o3d.geometry.PointCloud) -> None:
    validate_cloud(cloud)
    path = Path(path)
    if path.suffix.lower() != '.ply':
        raise DataError('Output must be PLY')
    path.parent.mkdir(parents=True, exist_ok=True)
    if not o3d.io.write_point_cloud(str(path), cloud, write_ascii=False):
        raise DataError(f'Failed to write {path}')

def process_one(path: str | Path, output: str | Path, source_unit: str, config: Config) -> dict[str, Any]:
    timings: dict[str, float] = {}
    def stage(name, fn):
        start = time.perf_counter()
        result = fn()
        timings[name] = time.perf_counter() - start
        return result
    original = stage('load_and_validate', lambda: load_cloud(path))
    n0 = len(original.points)
    converted, transform = stage('unit_conversion', lambda: convert_units(original, source_unit, config.output_unit))
    before_bounds = bounds(converted)
    reduced = stage('voxel_downsample', lambda: downsample(converted, config.voxel_size))
    n1 = len(reduced.points)
    final = stage('statistical_outlier_removal', lambda: remove_outliers(reduced, config.nb_neighbors, config.std_ratio))
    n2 = len(final.points)
    stage('save', lambda: save_cloud(output, final))
    warnings = ['Units are explicitly supplied by the user and cannot be verified from coordinates.']
    if n2 < n1 * 0.5:
        warnings.append('SOR removed more than half of the downsampled points; inspect parameter choice.')
    result = {'input_file': str(Path(path).resolve()), 'output_file': str(Path(output).resolve()),
              'source_unit': source_unit, 'output_unit': config.output_unit,
              'transform_input_to_output': transform.tolist(), 'transform_convention': 'column vector; output = matrix @ [x,y,z,1]',
              'original_points': n0, 'downsampled_points': n1, 'final_points': n2,
              'downsampling_reduction_percent': 100*(n0-n1)/n0,
              'outliers_removed': n1-n2, 'outlier_removal_percent': 100*(n1-n2)/n1,
              'bounds_before': before_bounds, 'bounds_after': bounds(final),
              'timings_seconds': timings, 'warnings': warnings,
              'attributes': {'colors': final.has_colors(), 'normals': final.has_normals()}}
    LOG.info('%s: %d -> %d -> %d points', path, n0, n1, n2)
    return result

def run_pipeline(design: str | Path, as_built: str | Path, output_dir: str | Path, config: Config) -> dict[str, Any]:
    """Create two PLY clouds and a JSON report. No registration is performed."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Do not overwrite source files, even if the user chooses an input directory as output.
    for source in (design, as_built):
        if Path(source).resolve() in [(output_dir / x).resolve() for x in ('design_processed.ply', 'as_built_processed.ply')]:
            raise DataError('Output path would overwrite an input file')
    # A failed rerun must not leave an old report claiming current success.
    (output_dir / 'report.json').unlink(missing_ok=True)
    start = time.perf_counter()
    datasets = {'design': process_one(design, output_dir/'design_processed.ply', config.design_unit, config),
                'as_built': process_one(as_built, output_dir/'as_built_processed.ply', config.as_built_unit, config)}
    report = {'schema_version': '1.0', 'parameters': asdict(config), 'datasets': datasets,
              'total_pipeline_seconds': time.perf_counter()-start,
              'alignment': 'not performed', 'open3d_version': o3d.__version__}
    (output_dir/'report.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    return report
