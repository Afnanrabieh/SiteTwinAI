"""Check proximity of IFC mesh vertices to sampled and processed design clouds."""
from pathlib import Path
import json
import numpy as np
import ifcopenshell,ifcopenshell.geom
from scipy.spatial import cKDTree
from sitetwin import load_cloud
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/livingbim/design'

def main():
    report=json.loads((OUT/'design_report.json').read_text());model=ifcopenshell.open(report['source_ifc']);settings=ifcopenshell.geom.settings();settings.set('use-world-coords',True);settings.set('convert-back-units',False)
    vertices=[]; types=[]
    for item in report['included_elements']:
        shape=ifcopenshell.geom.create_shape(settings,model.by_id(item['id'])); v=np.asarray(shape.geometry.verts).reshape(-1,3); vertices.append(v); types.extend([item['type']]*len(v))
    vertices=np.vstack(vertices); types=np.asarray(types); result={'mesh_vertex_count':len(vertices),'unit':'m','distance_to_cloud':{}}
    for role,key in [('sampled','raw_file'),('processed','processed_file')]:
        cloud=load_cloud(OUT/Path(report[key]).name);d=cKDTree(np.asarray(cloud.points)).query(vertices)[0]
        if role=='processed':
            result['processed_by_ifc_type']={kind:{'vertex_count':int((types==kind).sum()),'p95_m':float(np.quantile(d[types==kind],.95)),'max_m':float(d[types==kind].max()),'over_0_05m':int(np.count_nonzero(d[types==kind]>.05))} for kind in sorted(set(types))}
        result['distance_to_cloud'][role]={'p50_m':float(np.quantile(d,.5)),'p95_m':float(np.quantile(d,.95)),'p99_m':float(np.quantile(d,.99)),'max_m':float(d.max()),'vertices_farther_than_0_05m':int(np.count_nonzero(d>.05))}
    (OUT/'geometry_validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
