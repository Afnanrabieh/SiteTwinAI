"""Write a machine-readable handoff manifest without claiming frame compatibility."""
from pathlib import Path
import hashlib,json
from examples.registration_input import checked_cloud
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/livingbim'

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    dp=OUT/'design/design_report.json';sp=OUT/'handoff_scan/report.json'
    d=json.loads(dp.read_text());s=json.loads(sp.read_text());c=s['cases'][0]
    design=dp.parent/Path(d['processed_file']).name;scan=sp.parent/Path(c['output_file']).name
    checked_cloud(design,d['processed_points'],d['processed_bounds_m']);checked_cloud(scan,c['final_points'],c['bounds_after_native'])
    manifest={'schema_version':'1.0','dataset':'LivingBIM L3_C102','registration_compatibility':'NOT VERIFIED — scan units and coordinate frame unknown; no alignment performed',
      'design':{'ply':str(design.resolve()),'sha256':sha(design),'report':str(dp.resolve()),'point_count':d['processed_points'],'unit':'m','coordinate_frame':d['coordinate_frame'],'bounds':d['processed_bounds_m'],'ifc_length_to_m':d['source_unit_to_meters'],'processing':{'sampling':d['sampling'],'voxel_m':d['voxel_size_m'],'sor_applied':False}},
      'as_built':{'ply':str(scan.resolve()),'sha256':sha(scan),'report':str(sp.resolve()),'point_count':c['final_points'],'unit':'unknown','coordinate_frame':'unknown, original scan coordinates','bounds':c['bounds_after_native'],'input_to_output':s['transform_input_to_output'],'processing':{'voxel_native':c['voxel_size_native'],'sor_applied':c['sor_applied']}},
      'warnings':['Do not register until scan unit and coordinate frame are established and an appropriate initialization strategy is agreed.', 'PLY does not encode units or CRS; retain these reports.', 'IFC spatial and semantic structure remains in the original IFC.']}
    (OUT/'handoff.json').write_text(json.dumps(manifest,indent=2)+'\n');print(OUT/'handoff.json')
if __name__=='__main__':main()
