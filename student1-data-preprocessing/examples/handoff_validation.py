"""Compute reproducible source-sample and semantic-slice proximity summaries."""
from pathlib import Path
import json
import numpy as np
from scipy.spatial import cKDTree
import open3d as o3d
from sitetwin import load_cloud
from sitetwin.livingbim import pts_chunks

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/livingbim'
def main():
    sample=np.load(OUT/'before_sample.npy',allow_pickle=False)[:,:3]
    low_path=OUT/'low_z_132_source.ply'
    if not low_path.exists():
        pieces=[]
        for _,block in pts_chunks(ROOT/'data/livingbim/extracted/L3_C102/L3_C102.pts'):
            part=block[block[:,2]<-1.155]
            if len(part): pieces.append(part)
        if not pieces: raise ValueError('No points below documented low-Z threshold')
        low_source=np.vstack(pieces); c=o3d.geometry.PointCloud()
        c.points=o3d.utility.Vector3dVector(low_source[:,:3]); c.colors=o3d.utility.Vector3dVector(low_source[:,4:7]/255)
        if not o3d.io.write_point_cloud(str(low_path),c): raise OSError('Failed to save low-Z inspection points')
    low=np.asarray(load_cloud(low_path).points)
    neighbor=cKDTree(low).query(low,k=2)[0][:,1]
    low_stats={'count':len(low),'min_xyz':low.min(axis=0).tolist(),'max_xyz':low.max(axis=0).tolist(),
               'nearest_other_low_z_quantiles':np.quantile(neighbor,[0,.25,.5,.75,.95,1]).tolist(),
               'duplicate_nearest':int((neighbor==0).sum())}
    (OUT/'low_z_inspection.json').write_text(json.dumps(low_stats,indent=2)+'\n')
    slices={}
    for category in ('wall','floor','ceiling','door','window','vent','light'):
        groups=[]
        # S1 has no door; S4 doors are included independently when present.
        for f in sorted((ROOT/'data/livingbim/extracted/L3_C102/L3_C102_Slices').glob(f'S*/{category}_*.txt')):
            # Limit peak memory for the 367 MB wall file: read chunks, sample each.
            with f.open('r') as stream:
                while True:
                    lines=[]
                    for _ in range(50000):
                        line=stream.readline()
                        if not line:break
                        lines.append(line)
                    if not lines:break
                    arr=np.loadtxt(lines,usecols=(0,1,2),ndmin=2)
                    groups.append(arr[::max(1,int(np.ceil(len(arr)/1000)))])
        if groups: slices[category]=np.vstack(groups)
    cases=[]
    for folder in ('handoff_scan','sensitivity','.'):
        report=json.loads((OUT/folder/'report.json').read_text())
        for case in report['cases']:
            cloud=load_cloud(OUT/folder/Path(case['output_file']).name); tree=cKDTree(np.asarray(cloud.points))
            d=tree.query(sample,workers=1)[0]; lowd=tree.query(low,workers=1)[0]
            probes={}
            for name,pts in slices.items():
                q=tree.query(pts,workers=1)[0];probes[name]={'count':len(pts),'p95_native':float(np.quantile(q,.95)),'within_0_05_native_percent':float(100*np.mean(q<=.05))}
            cases.append({'folder':folder,'voxel_native':case['voxel_size_native'],'sor_applied':case.get('sor_applied',True),
                'final_points':case['final_points'],'total_reduction_percent':case['total_reduction_percent'],
                'sample_p95_native':float(np.quantile(d,.95)), 'low_z_max_nearest_native':float(lowd.max()),
                'low_z_within_0_01_native':int(np.count_nonzero(lowd<=.01)), 'probes':probes})
    (OUT/'handoff_validation.json').write_text(json.dumps(cases,indent=2)+'\n');print(json.dumps(cases,indent=2))
if __name__=='__main__':main()
