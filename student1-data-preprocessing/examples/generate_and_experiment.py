"""Reproduce synthetic inputs, six parameter combinations and headless plots."""
from pathlib import Path
import csv
import json
import time
import numpy as np
import open3d as o3d
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import psutil
from sitetwin.core import Config, load_cloud, run_pipeline, save_cloud

ROOT = Path(__file__).resolve().parents[1]

def synthetic(seed=42, n_per_surface=4000, noise=0.008, outliers=300):
    rng = np.random.default_rng(seed)
    # Four walls and floor in a 4 x 3 x 2.8 metre room; independent samples.
    surfaces = []
    for axis, value in [(0,0),(0,4),(1,0),(1,3),(2,0)]:
        p = rng.random((n_per_surface,3)) * [4,3,2.8]
        p[:,axis] = value
        surfaces.append(p)
    clean = np.vstack(surfaces)
    scan = clean + rng.normal(0, noise, clean.shape)
    scan = np.vstack([scan, rng.uniform([-1,-1,-1],[5,4,3.8],(outliers,3))])
    def cloud(points):
        c = o3d.geometry.PointCloud()
        c.points = o3d.utility.Vector3dVector(points)
        return c
    return cloud(clean), cloud(scan)

def plot_clouds(before, after, path, title):
    fig = plt.figure(figsize=(11,5))
    for i, (cloud, label) in enumerate(((before,'Before'),(after,'After')), 1):
        pts = np.asarray(cloud.points)
        # Fixed stride makes the rendered subset deterministic.
        pts = pts[::max(1, len(pts)//8000)]
        ax = fig.add_subplot(1,2,i,projection='3d')
        ax.scatter(pts[:,0],pts[:,1],pts[:,2],s=0.3,alpha=0.5)
        ax.set(xlabel='x (m)',ylabel='y (m)',zlabel='z (m)',title=label)
        ax.set_xlim(-1,5); ax.set_ylim(-1,4); ax.set_zlim(-1,4)
        ax.view_init(20,-60)
    fig.suptitle(title); fig.tight_layout(); fig.savefig(path,dpi=160); plt.close(fig)

def main():
    data, out = ROOT/'data/synthetic', ROOT/'outputs'
    data.mkdir(parents=True,exist_ok=True); out.mkdir(parents=True,exist_ok=True)
    clean, scan = synthetic()
    save_cloud(data/'design.ply',clean); save_cloud(data/'as_built.ply',scan)
    config = Config('m','m',voxel_size=0.05,nb_neighbors=20,std_ratio=2.0)
    report = run_pipeline(data/'design.ply',data/'as_built.ply',out/'default',config)
    for key, original in [('design',clean),('as_built',scan)]:
        plot_clouds(original,load_cloud(report['datasets'][key]['output_file']),out/f'{key}_before_after.png',f'Synthetic {key}: before and after')
    rows = []
    process = psutil.Process()
    for voxel in (0.03,0.05,0.10):
        for neighbors, ratio in ((10,1.0),(20,2.0)):
            start = time.perf_counter(); rss_before = process.memory_info().rss
            report = run_pipeline(data/'design.ply',data/'as_built.ply',out/'experiments'/f'v{voxel}_k{neighbors}_s{ratio}',Config('m','m',voxel_size=voxel,nb_neighbors=neighbors,std_ratio=ratio))
            d = report['datasets']['as_built']
            rows.append({'voxel_m':voxel,'neighbors':neighbors,'std_ratio':ratio,'original':d['original_points'],'downsampled':d['downsampled_points'],'final':d['final_points'],'sor_removed_percent':round(d['outlier_removal_percent'],2),'pipeline_seconds':round(time.perf_counter()-start,3),'rss_before_mb':round(rss_before/1e6,1),'rss_after_mb':round(process.memory_info().rss/1e6,1)})
    with (out/'experiment.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
    print(json.dumps(rows,indent=2))
if __name__ == '__main__': main()
