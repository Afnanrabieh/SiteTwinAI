"""Inspect synthetic or LivingBIM handoff inputs; never perform registration."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from sitetwin import DataError, load_cloud

ROOT=Path(__file__).resolve().parents[1]

def checked_cloud(path, count, expected_bounds):
    cloud=load_cloud(path)
    if len(cloud.points)!=count or not np.allclose(cloud.get_min_bound(),expected_bounds['min'],atol=1e-8,rtol=1e-10) or not np.allclose(cloud.get_max_bound(),expected_bounds['max'],atol=1e-8,rtol=1e-10):
        raise DataError(f'{path}: cloud does not match report count or bounds')
    return cloud

def file_sha256(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4*1024*1024), b''): digest.update(block)
    return digest.hexdigest()

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--real',action='store_true',help='Inspect actual IFC-derived design and scan')
    p.add_argument('--synthetic-report',type=Path,default=ROOT/'outputs/default/report.json')
    p.add_argument('--design-report',type=Path,default=ROOT/'outputs/livingbim/design/design_report.json')
    p.add_argument('--scan-report',type=Path,default=ROOT/'outputs/livingbim/handoff_scan/report.json')
    p.add_argument('--design-ply',type=Path,help='Override IFC-derived design PLY path')
    p.add_argument('--scan-ply',type=Path,help='Override as-built PLY path')
    p.add_argument('--manifest',type=Path,default=ROOT/'outputs/livingbim/handoff.json',help='Handoff manifest with expected PLY hashes')
    p.add_argument('--inspect-unresolved',action='store_true',help='Allow inspection despite unresolved unit/frame compatibility; does not establish alignment')
    a=p.parse_args(argv)
    try:
        if not a.real:
            report=json.loads(a.synthetic_report.read_text())
            for role in ('design','as_built'):
                e=report['datasets'][role];cloud=checked_cloud(Path(e['output_file']),e['final_points'],e['bounds_after'])
                print(role,len(cloud.points),e['output_unit'],e['transform_input_to_output'])
            return 0
        d=json.loads(a.design_report.read_text());s=json.loads(a.scan_report.read_text());case=s['cases'][0]
        dp=a.design_ply or a.design_report.parent/Path(d['processed_file']).name
        sp=a.scan_ply or a.scan_report.parent/Path(case['output_file']).name
        manifest=json.loads(a.manifest.read_text())
        for role,path,expected in (('design',dp,d['processed_points']),('as_built',sp,case['final_points'])):
            entry=manifest[role]
            if entry['point_count'] != expected or file_sha256(path) != entry['sha256']:
                raise DataError(f'{role}: PLY hash or count does not match handoff manifest')
        if manifest['design']['unit'] != d['output_unit'] or not s['coordinate_unit'].startswith(manifest['as_built']['unit']):
            raise DataError('Reported units do not match the handoff manifest')
        design=checked_cloud(dp,d['processed_points'],d['processed_bounds_m'])
        scan=checked_cloud(sp,case['final_points'],case['bounds_after_native'])
        print(f'Design: {len(design.points):,} points; unit {d["output_unit"]}; frame: {d["coordinate_frame"]}')
        print(f'As-built: {len(scan.points):,} points; unit {s["coordinate_unit"]}; CRS: {s["crs"]}')
        print('WARNING: scan units and frame are unverified; clouds are not established as compatible or aligned.',file=sys.stderr)
        if not a.inspect_unresolved:
            print('Stopped. Use --inspect-unresolved only to inspect the files, not to authorize registration.',file=sys.stderr)
            return 2
        print('Inspection only: no transform or registration applied.')
        return 0
    except (DataError,OSError,ValueError,KeyError) as e:
        print(f'Handoff error: {e}',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
