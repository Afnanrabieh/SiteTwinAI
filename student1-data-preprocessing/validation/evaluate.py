"""Reproducible labeled, voxel-aware synthetic validation; see VALIDATION_REPORT.md."""
from itertools import product
from pathlib import Path
import csv
import json
import time
import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree
from sitetwin.core import downsample, load_cloud, remove_outliers
from examples.generate_and_experiment import synthetic

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'validation' / 'results'
SIZE = np.array([4., 3., 2.8])
SURFACES = ((0, 0.), (0, 4.), (1, 0.), (1, 3.), (2, 0.), (2, 2.8))
NAMES = ('wall_x0', 'wall_x4', 'wall_y0', 'wall_y3', 'floor', 'ceiling')


def cloud(x):
    c = o3d.geometry.PointCloud()
    c.points = o3d.utility.Vector3dVector(x)
    return c


def dataset(seed, density, noise, outliers=300):
    rng = np.random.default_rng(seed)
    samples = []
    for axis, value in SURFACES:
        xyz = rng.random((density, 3)) * SIZE
        xyz[:, axis] = value
        samples.append(xyz)
    true = np.vstack(samples)
    scan = np.vstack((true + rng.normal(0, noise, true.shape),
                      rng.uniform([-1, -1, -1], [5, 4, 3.8], (outliers, 3))))
    # -1 denotes an injected outlier; 0..5 identify its generating surface.
    labels = np.r_[np.repeat(np.arange(6), density), np.full(outliers, -1)]
    return true, scan, labels


def trace_voxels(scan, labels, voxel):
    c = cloud(scan)
    lo = c.get_min_bound() - voxel * 0.5
    hi = c.get_max_bound() + voxel * 0.5
    traced, _, members = c.voxel_down_sample_and_trace(voxel, lo, hi, False)
    # Verify trace uses the exact voxel partition and centroids of production API.
    ordinary = downsample(c, voxel)
    a, b = np.asarray(traced.points), np.asarray(ordinary.points)
    assert len(a) == len(b)
    assert cKDTree(a).query(b)[0].max(initial=0) < 1e-10
    outlier = np.array([np.any(labels[np.asarray(ids)] == -1) for ids in members])
    geometry = np.array([np.any(labels[np.asarray(ids)] >= 0) for ids in members])
    return traced, outlier, geometry


def surface_probes(step=0.15):
    probes = {}
    for (axis, value), name in zip(SURFACES, NAMES):
        other = [i for i in range(3) if i != axis]
        u = np.linspace(0, SIZE[other[0]], int(np.ceil(SIZE[other[0]] / step)) + 1)
        v = np.linspace(0, SIZE[other[1]], int(np.ceil(SIZE[other[1]] / step)) + 1)
        p = np.zeros((len(u)*len(v), 3)); p[:, axis] = value
        p[:, other[0]], p[:, other[1]] = (g.ravel() for g in np.meshgrid(u, v))
        probes[name] = p
    return probes


def edge_probes():
    edges = []
    for varying in range(3):
        fixed = [i for i in range(3) if i != varying]
        for a, b in product((0., 1.), repeat=2):
            p = np.zeros((31, 3)); p[:, varying] = np.linspace(0, SIZE[varying], 31)
            p[:, fixed[0]] = a*SIZE[fixed[0]]; p[:, fixed[1]] = b*SIZE[fixed[1]]
            edges.append(p)
    corners = np.array(list(product(*[(0., x) for x in SIZE])))
    return np.vstack(edges), corners


def run_case(density, noise, voxel, k, ratio):
    _, scan, labels = dataset(42, density, noise)
    start = time.perf_counter()
    traced, has_outlier, has_geometry = trace_voxels(scan, labels, voxel)
    processed, keep = traced.remove_statistical_outlier(nb_neighbors=k, std_ratio=ratio)
    # Verify production filter yields the same points for this same downsampled cloud.
    production = remove_outliers(traced, k, ratio)
    assert np.array_equal(np.asarray(production.points), np.asarray(processed.points))
    original_production = remove_outliers(downsample(cloud(scan), voxel), k, ratio)
    actual = np.asarray(original_production.points)
    assert len(actual) == len(processed.points)
    assert cKDTree(np.asarray(processed.points)).query(actual)[0].max(initial=0) < 1e-10
    removed = np.ones(len(traced.points), bool); removed[np.asarray(keep, int)] = False
    pure_outlier = has_outlier & ~has_geometry
    pure_geometry = has_geometry & ~has_outlier
    mixed = has_geometry & has_outlier
    tp = np.count_nonzero(removed & pure_outlier)
    fp = np.count_nonzero(removed & pure_geometry)
    positives = np.count_nonzero(pure_outlier)
    # Only pure voxels participate in precision and recall; mixed counted separately.
    precision = tp/(tp+fp) if tp+fp else float('nan')
    recall = tp/positives if positives else float('nan')
    # Use surviving pure geometry voxels, so residual noise cannot inflate coverage.
    kept_geometry = np.asarray(traced.points)[~removed & pure_geometry]
    tree = cKDTree(kept_geometry)
    surf = {name: float(np.mean(tree.query(p)[0] <= .15)) for name, p in surface_probes().items()}
    edge, corners = edge_probes()
    edge_d = tree.query(edge)[0]; corner_d = tree.query(corners)[0]
    # Reverse distance indicates whether retained geometry centroids lie near true planes.
    points = kept_geometry
    plane_dist = np.min(np.column_stack([np.abs(points[:,axis]-val) for axis,val in SURFACES]),axis=1)
    # Measure only production stages; separately from trace, labels, and metrics.
    t = time.perf_counter(); prod_down = downsample(cloud(scan), voxel); remove_outliers(prod_down, k, ratio)
    filtering_time = time.perf_counter()-t
    return dict(density_per_surface=density, noise_sigma_m=noise, voxel_m=voxel, neighbors=k,
                std_ratio=ratio, original=len(scan), voxel_points=len(traced.points), final=len(processed.points),
                mixed_voxels=int(mixed.sum()), pure_outlier_voxels=int(positives), tp=int(tp), fp=int(fp),
                precision=precision, recall=recall, geometry_voxel_retention=float(np.mean(~removed[pure_geometry])),
                **{f'{name}_coverage': value for name, value in surf.items()},
                edge_coverage=float(np.mean(edge_d <= .15)), max_corner_distance_m=float(corner_d.max()),
                centroid_plane_distance_p95_m=float(np.percentile(plane_dist, 95)),
                filtering_seconds=filtering_time)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Verify and label the existing demo dataset without rewriting it.
    _, existing = synthetic()
    stored = np.asarray(load_cloud(ROOT / "data/synthetic/as_built.ply").points)
    assert np.array_equal(stored, np.asarray(existing.points)), "Demo data differs from seeded generator"
    demo_labels = np.r_[np.repeat(np.arange(5), 4000), np.full(300, -1)]
    np.savez_compressed(OUT/"demo_labels.npz", labels=demo_labels,
                        surface_names=np.array(NAMES[:5]), seed=42)
    # Store exact labeled baseline input independently from the presentation dataset.
    truth, scan, labels = dataset(42, 4000, .008)
    np.savez_compressed(OUT/'labeled_baseline.npz', true_geometry=truth, scan=scan, labels=labels,
                        surface_names=np.array(NAMES), seed=42, noise_sigma_m=.008)
    rows = [run_case(*args) for args in product((1000, 4000), (.008, .03), (.05, .15), ((10, 1.0), (20, 2.0)))
            for args in [(args[0],args[1],args[2],args[3][0],args[3][1])]]
    with (OUT/'sensitivity.csv').open('w', newline='') as f:
        writer=csv.DictWriter(f, fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    (OUT/'sensitivity.json').write_text(json.dumps(rows, indent=2, allow_nan=False)+'\n')
    print(json.dumps(rows, indent=2))

if __name__ == '__main__': main()
