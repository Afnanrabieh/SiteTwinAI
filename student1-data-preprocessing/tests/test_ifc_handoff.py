import json
from pathlib import Path
import numpy as np
import pytest
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.placement
import ifcopenshell.util.unit
from sitetwin import DataError, load_cloud
from sitetwin.ifc_design import sample_triangles, convert_ifc
from examples.registration_input import main

ROOT=Path(__file__).resolve().parents[1]
IFC=ROOT/'data/livingbim/extracted/L3_C102/L3_HW_C102.ifc'


def test_triangle_sampling_on_known_plane_and_reproducible():
    v=np.array([[0.,0,0],[1,0,0],[0,1,0]]);f=np.array([[0,1,2]])
    a,area=sample_triangles(v,f,.1,np.random.default_rng(2));b,_=sample_triangles(v,f,.1,np.random.default_rng(2))
    assert area==.5 and np.array_equal(a,b) and np.allclose(a[:,2],0)
    assert np.all(a[:,:2]>=0) and np.all(a[:,0]+a[:,1]<=1+1e-12)
    with pytest.raises(DataError):sample_triangles(v,np.array([[0,0,0]]),.1,np.random.default_rng())

@pytest.mark.skipif(not IFC.exists(),reason='LivingBIM IFC not available')
def test_real_ifc_placement_and_unit_conversion():
    model=ifcopenshell.open(str(IFC)); scale=ifcopenshell.util.unit.calculate_unit_scale(model)
    assert np.isclose(scale,.3048)
    e=next(e for e in model.by_type('IfcElement') if e.Representation and e.ObjectPlacement)
    local=ifcopenshell.geom.settings();local.set('use-world-coords',False)
    world=ifcopenshell.geom.settings();world.set('use-world-coords',True)
    lv=np.array(ifcopenshell.geom.create_shape(local,e).geometry.verts).reshape(-1,3)
    wv=np.array(ifcopenshell.geom.create_shape(world,e).geometry.verts).reshape(-1,3)
    m=ifcopenshell.util.placement.get_local_placement(e.ObjectPlacement).copy();m[:3,3]*=scale
    assert np.allclose(lv @ m[:3,:3].T + m[:3,3],wv,atol=1e-8)

@pytest.mark.skipif(not IFC.exists(),reason='LivingBIM IFC not available')
def test_ifc_end_to_end_ply_and_report(tmp_path):
    report=convert_ifc(IFC,tmp_path,spacing_m=.2,voxel_m=.1)
    assert len(report['included_elements'])==109 and not report['conversion_failures']
    assert report['output_unit']=='m' and np.isclose(report['source_unit_to_meters'],.3048)
    for file,count in [('raw_file','raw_points'),('processed_file','processed_points')]:
        assert len(load_cloud(report[file]).points)==report[count]>0
    assert json.loads((tmp_path/'design_report.json').read_text())['source_sha256']==report['source_sha256']


def test_handoff_stops_by_default_and_checks_clouds(tmp_path,capsys):
    import open3d as o3d
    c=o3d.geometry.PointCloud();c.points=o3d.utility.Vector3dVector([[0,0,0],[1,1,1],[2,2,2]])
    o3d.io.write_point_cloud(str(tmp_path/'d.ply'),c);o3d.io.write_point_cloud(str(tmp_path/'s.ply'),c)
    b={'min':[0,0,0],'max':[2,2,2]}
    d={'processed_file':'d.ply','processed_points':3,'processed_bounds_m':b,'output_unit':'m','coordinate_frame':'project'}
    s={'coordinate_unit':'unknown','crs':'unknown','cases':[{'output_file':'s.ply','final_points':3,'bounds_after_native':b}]}
    dp=tmp_path/'d.json';sp=tmp_path/'s.json';dp.write_text(json.dumps(d));sp.write_text(json.dumps(s))
    import hashlib
    manifest=tmp_path/'manifest.json'
    digest=hashlib.sha256((tmp_path/'d.ply').read_bytes()).hexdigest()
    manifest.write_text(json.dumps({'design':{'sha256':digest,'point_count':3,'unit':'m'},'as_built':{'sha256':digest,'point_count':3,'unit':'unknown'}}))
    args=['--real','--design-report',str(dp),'--scan-report',str(sp),'--manifest',str(manifest)]
    assert main(args)==2
    assert 'unverified' in capsys.readouterr().err
    assert main(args+['--inspect-unresolved'])==0
    d['processed_points']=4;dp.write_text(json.dumps(d));assert main(args)==1

def test_generated_real_handoff_consistency():
    out=ROOT/'outputs/livingbim'; page=out/'handoff_demo.html';manifest=out/'handoff.json'
    if not page.exists() or not manifest.exists():pytest.skip('Generated real handoff artifacts not present')
    import hashlib
    h=json.loads(manifest.read_text());text=page.read_text()
    assert 'NOT VERIFIED' in h['registration_compatibility'] and 'not overlaid or aligned' in text
    for role in ('design','as_built'):
        e=h[role];p=Path(e['ply']); digest=hashlib.sha256(p.read_bytes()).hexdigest()
        assert digest==e['sha256']
        assert f"{e['point_count']:,}" in text
    assert 'SOR not applied' in text
    dr=json.loads((out/'design/design_report.json').read_text())
    sr=json.loads((out/'handoff_scan/report.json').read_text()); case=sr['cases'][0]
    assert f"<b>{sr['original_points']:,}</b>" in text
    assert f"<b>{case['final_points']:,}</b>" in text
    assert f"<b>{case['total_reduction_percent']:.2f}%</b>" in text
    assert f"<b>{sr['total_seconds']:.2f} s</b>" in text
    assert f"<b>{dr['raw_points']:,}</b>" in text
    assert f"<b>{dr['processed_points']:,}</b>" in text
    assert f"<b>{dr['elapsed_seconds']:.2f} s</b>" in text


def test_handoff_detects_file_tampering_same_count_and_bounds(tmp_path, capsys):
    import hashlib,open3d as o3d
    c=o3d.geometry.PointCloud();c.points=o3d.utility.Vector3dVector([[0,0,0],[1,1,1],[2,2,2]])
    dp=tmp_path/'d.ply';sp=tmp_path/'s.ply'
    o3d.io.write_point_cloud(str(dp),c);o3d.io.write_point_cloud(str(sp),c)
    digest=hashlib.sha256(dp.read_bytes()).hexdigest(); b={'min':[0,0,0],'max':[2,2,2]}
    dr=tmp_path/'d.json';sr=tmp_path/'s.json';mf=tmp_path/'manifest.json'
    dr.write_text(json.dumps({'processed_file':dp.name,'processed_points':3,'processed_bounds_m':b,'output_unit':'m','coordinate_frame':'project'}))
    sr.write_text(json.dumps({'coordinate_unit':'unknown','crs':'unknown','cases':[{'output_file':sp.name,'final_points':3,'bounds_after_native':b}]}))
    mf.write_text(json.dumps({'design':{'sha256':digest,'point_count':3,'unit':'m'},'as_built':{'sha256':digest,'point_count':3,'unit':'unknown'}}))
    c.points=o3d.utility.Vector3dVector([[0,0,0],[1.5,1,1],[2,2,2]]);o3d.io.write_point_cloud(str(dp),c)
    args=['--real','--design-report',str(dr),'--scan-report',str(sr),'--manifest',str(mf),'--inspect-unresolved']
    assert main(args)==1 and 'hash' in capsys.readouterr().err

@pytest.mark.skipif(not IFC.exists(),reason='LivingBIM IFC not available')
def test_all_represented_ifc_placements_and_aggregate_children():
    model=ifcopenshell.open(str(IFC));scale=ifcopenshell.util.unit.calculate_unit_scale(model)
    local=ifcopenshell.geom.settings();local.set('use-world-coords',False)
    world=ifcopenshell.geom.settings();world.set('use-world-coords',True)
    elements=[e for e in model.by_type('IfcElement') if e.Representation is not None and not e.is_a('IfcOpeningElement')]
    included={e.id() for e in elements}
    for e in elements:
        lv=np.asarray(ifcopenshell.geom.create_shape(local,e).geometry.verts).reshape(-1,3)
        wv=np.asarray(ifcopenshell.geom.create_shape(world,e).geometry.verts).reshape(-1,3)
        m=ifcopenshell.util.placement.get_local_placement(e.ObjectPlacement).copy();m[:3,3]*=scale
        assert np.allclose(lv @ m[:3,:3].T+m[:3,3],wv,atol=1e-8)
    for e_id, count in ((931,13),(4138,69)):
        children=[c for rel in model.by_id(e_id).IsDecomposedBy if rel.is_a('IfcRelAggregates') for c in rel.RelatedObjects]
        assert len(children)==count and all(c.id() in included for c in children)
