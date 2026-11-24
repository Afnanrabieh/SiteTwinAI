"""Describe coverage changes on actual scan; measurements are not labeled accuracy."""
from pathlib import Path
import json
import numpy as np
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sitetwin.core import bounds, load_cloud
from sitetwin.livingbim import pts_chunks

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/livingbim'


def run():
    report=json.loads((OUT/'report.json').read_text())
    sample=np.load(OUT/'before_sample.npy',allow_pickle=False)
    points=sample[:,:3]
    results=[]
    lower_limits=[case['bounds_after_native']['min'][2] for case in report['cases']]
    below=[0]*len(lower_limits)
    for _,block in pts_chunks(Path(report['source'])):
        for i,limit in enumerate(lower_limits): below[i] += int(np.count_nonzero(block[:,2] < limit))
    for entry in report['cases']:
        cloud=load_cloud(entry['output_file']); xyz=np.asarray(cloud.points)
        dist=cKDTree(xyz).query(points,workers=1)[0]
        tree=cKDTree(xyz)
        structural={}
        slice_dir=ROOT/'data/livingbim/extracted/L3_C102/L3_C102_Slices/S1'
        for category in ('wall','floor','ceiling'):
            subsets=[]
            for file in sorted(slice_dir.glob(category+'_*.txt')):
                values=np.loadtxt(file,dtype=np.float64,ndmin=2,usecols=(0,1,2))
                subsets.append(values[::max(1,int(np.ceil(len(values)/15000)))])
            if subsets:
                probes=np.vstack(subsets); d=tree.query(probes,workers=1)[0]
                structural[category]={'files':len(subsets),'sample_points':len(probes),
                    'distance_p95_native':float(np.quantile(d,.95)),
                    'fraction_within_voxel':float(np.mean(d<=entry['voxel_size_native']))}
        results.append({'semantic_slice_s1':structural,'voxel_size_native':entry['voxel_size_native'], 'original_preview_sample':len(points),
            'processed_points':len(xyz), 'raw_points_below_output_min_z':below[len(results)], 'sample_to_processed_distance_quantiles_native':dict(zip(('p50','p95','p99','max'),map(float,np.quantile(dist,[.5,.95,.99,1])))),
            'sample_fraction_within_voxel':float(np.mean(dist<=entry['voxel_size_native'])),
            'output_bounds_native':bounds(cloud)})
        if entry is report['cases'][0]:
            fig=plt.figure(figsize=(14,7)); limit=40000
            before=sample[::max(1,int(np.ceil(len(sample)/limit)))]
            stride=max(1,int(np.ceil(len(xyz)/limit))); after=np.column_stack((xyz[::stride],np.asarray(cloud.colors)[::stride]*255))
            low=np.array(report['bounds_before_native']['min']); high=np.array(report['bounds_before_native']['max']); mid=(low+high)/2; radius=max(high-low)*.55
            for i,(arr,title) in enumerate(((before,'Before · sample'),(after,'After · sample')),1):
                ax=fig.add_subplot(1,2,i,projection='3d');ax.scatter(arr[:,0],arr[:,1],arr[:,2],s=.12,c=np.clip(arr[:,3:]/255,0,1))
                ax.set(xlim=(mid[0]-radius,mid[0]+radius),ylim=(mid[1]-radius,mid[1]+radius),zlim=(mid[2]-radius,mid[2]+radius),xlabel='x (native)',ylabel='y (native)',zlabel='z (native)',title=title);ax.view_init(25,-60);ax.set_box_aspect((1,1,1))
            fig.suptitle('LivingBIM L3_C102: actual scan, sampled for display');fig.tight_layout();fig.savefig(OUT/'before_after.png',dpi=160);plt.close(fig)
    (OUT/'geometry_metrics.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')
    print(json.dumps(results,indent=2))
if __name__=='__main__':run()
