"""Independently reload, hash and validate the saved real-data handoff."""
from pathlib import Path
import hashlib,json
import numpy as np
from sitetwin import DataError,load_cloud
from sitetwin.core import bounds
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/livingbim'

def sha(path,algorithm='sha256'):
    h=hashlib.new(algorithm,usedforsecurity=False)
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    manifest=json.loads((OUT/'handoff.json').read_text());results={}
    for role in ('design','as_built'):
        entry=manifest[role];path=Path(entry['ply']); c=load_cloud(path); xyz=np.asarray(c.points); b=bounds(c)
        if sha(path)!=entry['sha256'] or len(xyz)!=entry['point_count'] or not np.isfinite(xyz).all():raise DataError(f'{role} failed integrity validation')
        if not all(np.allclose(b[x],entry['bounds'][x],rtol=1e-10,atol=1e-8) for x in ('min','max','dimensions')):raise DataError(f'{role} bounds mismatch')
        results[role]={'file':str(path),'sha256':entry['sha256'],'points':len(xyz),'bounds':b,'unit':entry['unit'],'colors_present':c.has_colors(),'finite_xyz':True}
    design=json.loads((OUT/'design/design_report.json').read_text());scan=json.loads((OUT/'handoff_scan/report.json').read_text())
    if sha(Path(design['source_ifc']))!=design['source_sha256'] or sha(Path(scan['source']))!=scan['source_sha256']:raise DataError('Source hash mismatch')
    archive=ROOT/'data/livingbim/L3_C102.zip'; digest=sha(archive,'md5')
    if digest!='12a1a6709b959826baa72b67b98fc3c5':raise DataError('Archive checksum mismatch')
    results['sources']={'archive_md5':digest,'ifc_sha256':design['source_sha256'],'pts_sha256':scan['source_sha256']}
    results['compatibility']='not verified; scan unit and coordinate frame unknown'
    (OUT/'independent_audit.json').write_text(json.dumps(results,indent=2)+'\n');print(json.dumps(results,indent=2))
if __name__=='__main__':main()
