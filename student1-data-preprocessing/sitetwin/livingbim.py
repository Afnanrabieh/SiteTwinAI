"""Streaming PTS ingestion and voxel averaging for large LivingBIM scans.

PTS coordinates are kept in their native, unverified unit. Voxelization uses
Open3D's grid origin (minimum bound minus half a voxel), then Open3D SOR.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import logging
import math
import sys
import time
import warnings
import numpy as np
import open3d as o3d
import psutil
from .core import DataError, bounds, remove_outliers, save_cloud

try:
    import resource
except ImportError:  # The resource module is not available on Windows.
    resource = None

LOG = logging.getLogger(__name__)


def _peak_process_rss_bytes() -> int:
    """Return peak resident memory where available, including on Windows."""
    if sys.platform == 'win32':
        memory = psutil.Process().memory_info()
        return int(getattr(memory, 'peak_wset', memory.rss))
    if resource is not None:
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(peak if sys.platform == 'darwin' else peak * 1024)
    return int(psutil.Process().memory_info().rss)


def pts_chunks(path: Path, chunk_size: int = 250_000):
    """Read every declared PTS record; reject inconsistent or invalid rows."""
    if chunk_size < 1:
        raise DataError('chunk_size must be positive')
    with path.open('rt', encoding='ascii') as f:
        try:
            count = int(f.readline().strip())
        except ValueError as exc:
            raise DataError('PTS first line must be a point count') from exc
        if count <= 0:
            raise DataError('PTS point count must be positive')
        read = 0
        while read < count:
            try:
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', message='loadtxt: input contained no data:', category=UserWarning)
                    block = np.loadtxt(f, dtype=np.float64, max_rows=min(chunk_size, count-read), ndmin=2)
            except ValueError as exc:
                raise DataError(f'Malformed PTS near point {read}: {exc}') from exc
            if block.shape[1] != 7 or len(block) == 0:
                raise DataError(f'Expected seven columns at point {read}')
            if not np.isfinite(block).all():
                raise DataError(f'Nonfinite PTS value near point {read}')
            rgb = block[:, 4:7]
            if np.any((rgb < 0) | (rgb > 255) | (rgb != np.floor(rgb))):
                raise DataError(f'Invalid RGB near point {read}')
            read += len(block)
            yield count, block
        if f.read().strip():
            raise DataError('PTS has records beyond declared count')
        if read != count:
            raise DataError(f'PTS declared {count} points but contains {read}')


def inspect_pts(path: Path, chunk_size: int = 250_000, sample_limit: int = 120_000):
    start = time.perf_counter()
    lo = np.full(3, np.inf); hi = np.full(3, -np.inf); n = 0
    samples = []
    for declared, block in pts_chunks(path, chunk_size):
        xyz = block[:, :3]; lo = np.minimum(lo, xyz.min(axis=0)); hi = np.maximum(hi, xyz.max(axis=0))
        # Evenly spaced, deterministic samples; all records still get validated.
        stride = max(1, math.ceil(declared / sample_limit))
        indexes = np.arange(n, n+len(block)); samples.append(block[indexes % stride == 0][:, [0,1,2,4,5,6]])
        n += len(block)
        if n % 2_500_000 == 0 or n == declared:
            LOG.info('Validated %s / %s points', f'{n:,}', f'{declared:,}')
    return {'count':n, 'min':lo, 'max':hi, 'sample':np.vstack(samples), 'seconds':time.perf_counter()-start}


class Grid:
    def __init__(self, minimum, maximum, voxel):
        self.voxel = voxel
        self.seconds = 0.0
        self.origin = minimum - voxel / 2
        self.dims = np.floor((maximum-self.origin)/voxel).astype(np.int64)+1
        if math.prod(int(v) for v in self.dims) > np.iinfo(np.int64).max:
            raise DataError('Voxel grid index exceeds int64')
        self.keys = np.empty(0, dtype=np.int64)
        self.counts = np.empty(0, dtype=np.int64)
        self.sums = np.empty((0,6), dtype=np.float64)

    def add(self, block):
        ijk = np.floor((block[:,:3]-self.origin)/self.voxel).astype(np.int64)
        if np.any(ijk < 0) or np.any(ijk >= self.dims):
            raise DataError('Point outside validated bounds')
        key = (ijk[:,0]*self.dims[1]+ijk[:,1])*self.dims[2]+ijk[:,2]
        unique, inv = np.unique(key, return_inverse=True)
        count = np.bincount(inv).astype(np.int64)
        values = block[:, [0,1,2,4,5,6]]
        sums = np.column_stack([np.bincount(inv, weights=values[:,i]) for i in range(6)])
        all_keys = np.concatenate((self.keys, unique))
        merged, idx = np.unique(all_keys, return_inverse=True)
        self.counts = np.bincount(idx, weights=np.concatenate((self.counts,count))).astype(np.int64)
        all_sums = np.vstack((self.sums,sums))
        self.sums = np.column_stack([np.bincount(idx,weights=all_sums[:,i]) for i in range(6)])
        self.keys = merged

    def cloud(self):
        values = self.sums / self.counts[:,None]
        c = o3d.geometry.PointCloud(); c.points = o3d.utility.Vector3dVector(values[:,:3])
        c.colors = o3d.utility.Vector3dVector(values[:,3:]/255.)
        return c


def process_pts(path: Path, output_dir: Path, voxel_sizes=(0.05, 0.1), neighbors=20, ratio=2.0, chunk_size=250_000, apply_sor=True):
    """Run all declared PTS points through streaming voxel centroids and Open3D SOR."""
    if not voxel_sizes or any(not math.isfinite(v) or v <= 0 for v in voxel_sizes):
        raise DataError('Voxel sizes must be finite and positive')
    if len({f'{v:g}' for v in voxel_sizes}) != len(voxel_sizes):
        raise DataError('Voxel sizes produce duplicate output filenames')
    if isinstance(neighbors, bool) or not isinstance(neighbors, int) or neighbors < 2 or not math.isfinite(ratio) or ratio <= 0:
        raise DataError('SOR requires integer neighbors >= 2 and a finite positive ratio')
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir/'report.json').unlink(missing_ok=True)
    started = time.perf_counter()
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(4*1024*1024), b''): digest.update(data)
    source_sha256 = digest.hexdigest()
    manifest_path = path.parent.parent/'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest.get('scan_sha256') != source_sha256:
            raise DataError('Scan SHA-256 does not match extraction manifest')
    info = inspect_pts(path,chunk_size)
    grids = [Grid(info['min'],info['max'],v) for v in voxel_sizes]
    start = time.perf_counter()
    processed = 0
    for declared, block in pts_chunks(path, chunk_size):
        for grid in grids:
            t = time.perf_counter(); grid.add(block); grid.seconds += time.perf_counter() - t
        processed += len(block)
        if processed % 2_500_000 == 0 or processed == declared:
            LOG.info('Voxelized %s / %s points', f'{processed:,}', f'{declared:,}')
    voxel_time = time.perf_counter()-start
    reports=[]
    for grid in grids:
        reduced=grid.cloud(); t=time.perf_counter()
        cleaned=remove_outliers(reduced,neighbors,ratio) if apply_sor else reduced; sor_time=time.perf_counter()-t
        output=output_dir/f'processed_voxel_{grid.voxel:g}.ply'; t=time.perf_counter(); save_cloud(output,cleaned); save_time=time.perf_counter()-t
        n0=info['count']; n1=len(reduced.points); n2=len(cleaned.points)
        reports.append({'voxel_size_native':grid.voxel, 'sor_applied':apply_sor, 'nb_neighbors':neighbors if apply_sor else None,'std_ratio':ratio if apply_sor else None,
          'original_points':n0,'downsampled_points':n1,'final_points':n2,
          'downsampling_reduction_percent':100*(n0-n1)/n0, 'outliers_removed':n1-n2,
          'outlier_removal_percent':100*(n1-n2)/n1,'total_reduction_percent':100*(n0-n2)/n0,
          'bounds_after_voxel_native':bounds(reduced), 'bounds_after_native':bounds(cleaned), 'voxel_aggregation_seconds':grid.seconds, 'sor_seconds':sor_time,'save_seconds':save_time,
          'output_file':str(output.resolve())})
    np.save(output_dir/'before_sample.npy',info['sample'])
    report={'dataset':'LivingBIM L3_C102','source':str(path.resolve()),'input_format':'PTS: count header, XYZ intensity RGB', 'source_sha256':source_sha256,
      'coordinate_unit':'unknown; native coordinates preserved', 'crs':'unknown',
      'transform_input_to_output':np.eye(4).tolist(), 'alignment':'not performed',
      'original_points':info['count'], 'bounds_before_native':{'min':info['min'].tolist(),'max':info['max'].tolist(),'dimensions':(info['max']-info['min']).tolist()},
      'validation_and_sampling_seconds':info['seconds'],'voxel_both_sizes_seconds':voxel_time,
      'total_seconds':time.perf_counter()-started,
      'peak_process_rss_bytes':_peak_process_rss_bytes(), 'cases':reports,
      'warnings':['Scan coordinate units and coordinate reference system are unverified; no unit conversion was applied.',
        'Columns 4-7 are interpreted as intensity and RGB following the common PTS convention; publisher field metadata was not found.',
        'PTS intensity is validated but not preserved in legacy Open3D output; original source is retained.',
        'Voxel centroids and colors use streaming NumPy aggregation with Open3D-compatible grid origin; SOR, when enabled, uses Open3D.',
        'Before preview is a deterministic subset, while all input points are processed.']}
    (output_dir/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    return report
