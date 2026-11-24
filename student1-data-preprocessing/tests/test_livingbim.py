import json
import numpy as np
import open3d as o3d
import pytest
from scipy.spatial import cKDTree
from sitetwin.core import DataError, load_cloud
from sitetwin.livingbim import Grid, inspect_pts, process_pts, pts_chunks


def write_pts(path, points):
    with path.open('w') as f:
        f.write(f'{len(points)}\n')
        np.savetxt(f, points, fmt='%.6f %.6f %.6f %.0f %.0f %.0f %.0f')


def test_streaming_voxel_matches_open3d_across_chunks():
    rng=np.random.default_rng(42); xyz=rng.normal(size=(500,3)); rgb=rng.integers(0,256,(500,3)); block=np.column_stack((xyz,np.zeros(500),rgb))
    grid=Grid(xyz.min(axis=0),xyz.max(axis=0),.3)
    for part in np.array_split(block,9): grid.add(part)
    result=grid.cloud()
    source=o3d.geometry.PointCloud(); source.points=o3d.utility.Vector3dVector(xyz); source.colors=o3d.utility.Vector3dVector(rgb/255.)
    expected=source.voxel_down_sample(.3)
    dist,idx=cKDTree(np.asarray(result.points)).query(np.asarray(expected.points))
    assert len(result.points)==len(expected.points) and np.max(dist)<1e-12
    assert np.allclose(np.asarray(result.colors)[idx],np.asarray(expected.colors))


def test_pts_pipeline_roundtrip_and_unknown_units(tmp_path):
    rng=np.random.default_rng(5); points=np.column_stack((rng.normal(size=(400,3)),rng.integers(-1000,0,400),rng.integers(0,256,(400,3))))
    source=tmp_path/'scan.pts'; write_pts(source,points)
    report=process_pts(source,tmp_path/'out',voxel_sizes=(.1,.2),neighbors=10,chunk_size=113)
    assert report['original_points']==400 and report['coordinate_unit'].startswith('unknown')
    assert np.array_equal(report['transform_input_to_output'],np.eye(4))
    for case in report['cases']:
        assert len(load_cloud(case['output_file']).points)==case['final_points']
    assert json.loads((tmp_path/'out/report.json').read_text())['original_points']==400


@pytest.mark.parametrize('text',[ '2\n0 0 0 0 0 0 0\n', '1\n0 0 nan 0 0 0 0\n', '1\n0 0 0 0 256 0 0\n', '1\n0 0 0 0 0 0 0\n1 1 1 0 0 0 0\n', 'not a count\n'])
def test_bad_pts_rejected(tmp_path,text):
    path=tmp_path/'bad.pts';path.write_text(text)
    with pytest.raises(DataError): list(pts_chunks(path,2))

def test_real_demo_values_are_taken_from_report(tmp_path):
    from examples.livingbim_demo import page_for
    c=o3d.geometry.PointCloud();c.points=o3d.utility.Vector3dVector([[0,0,0],[1,0,0],[0,1,0]])
    c.colors=o3d.utility.Vector3dVector([[1,0,0],[0,1,0],[0,0,1]])
    before=np.array([[0,0,0,255,0,0],[1,0,0,0,255,0],[0,1,0,0,0,255],[0,0,1,0,0,255]])
    report={'original_points':4,'total_seconds':2.75,'bounds_before_native':{'min':[0,0,0],'max':[1,1,1]},'cases':[{'final_points':3,'total_reduction_percent':25.0,'voxel_size_native':.05,'nb_neighbors':20,'std_ratio':2}]}
    page=page_for(report,before,c)
    assert '<b>4</b>' in page and '<b>3</b>' in page and '<b>25.00%</b>' in page and '<b>2.75 s</b>' in page
    assert 'unverified' in page and 'Displayed samples: 4 original and 3 processed points' in page

def test_archive_extraction_rejects_path_traversal(tmp_path, monkeypatch):
    import hashlib, zipfile
    from examples import livingbim_extract as mod
    archive=tmp_path/'bad.zip'
    with zipfile.ZipFile(archive,'w') as z: z.writestr('../escape.pts','malicious')
    monkeypatch.setattr(mod,'ARCHIVE',archive)
    monkeypatch.setattr(mod,'DEST',tmp_path/'extracted')
    monkeypatch.setattr(mod,'EXPECTED',hashlib.md5(archive.read_bytes(),usedforsecurity=False).hexdigest())
    with pytest.raises(ValueError,match='Unsafe'): mod.extract()
    assert not (tmp_path/'escape.pts').exists()

def test_actual_livingbim_report_and_reloaded_output():
    from pathlib import Path
    from sitetwin.livingbim import pts_chunks
    root=Path(__file__).resolve().parents[1]
    source=root/'data/livingbim/extracted/L3_C102/L3_C102.pts'
    report_path=root/'outputs/livingbim/report.json'
    if not source.exists() or not report_path.exists():
        pytest.skip('Full LivingBIM source or processed report is not present')
    declared, first=next(pts_chunks(source,1000))
    report=json.loads(report_path.read_text())
    assert declared==32446855==report['original_points']
    assert first.shape==(1000,7) and np.isfinite(first).all()
    assert report['coordinate_unit'].startswith('unknown')
    assert np.allclose(report['transform_input_to_output'],np.eye(4))
    for entry in report['cases']:
        cloud=load_cloud(entry['output_file'])
        assert len(cloud.points)==entry['final_points'] and cloud.has_colors()
        assert np.allclose(cloud.get_min_bound(),entry['bounds_after_native']['min'])
        assert np.allclose(cloud.get_max_bound(),entry['bounds_after_native']['max'])

def test_conservative_handoff_no_sor_keeps_voxel_extrema(tmp_path):
    rng=np.random.default_rng(32); points=np.column_stack((rng.normal(size=(150,3)),np.zeros(150),rng.integers(0,256,(150,3))))
    points=np.vstack((points,[0,0,-20,0,1,2,3]))
    source=tmp_path/'scan.pts';write_pts(source,points)
    r=process_pts(source,tmp_path/'out',voxel_sizes=(.05,),neighbors=10,apply_sor=False,chunk_size=61)
    c=r['cases'][0]
    assert not c['sor_applied'] and c['outliers_removed']==0
    assert c['downsampled_points']==c['final_points']
    assert c['bounds_after_native']['min'][2]==pytest.approx(-20)


def test_voxel_size_filename_collision_rejected(tmp_path):
    with pytest.raises(DataError, match='duplicate output filenames'):
        process_pts(tmp_path/'not-needed.pts',tmp_path/'out',voxel_sizes=(.010000001,.010000002))

def test_streaming_voxels_match_open3d_on_real_scan_subset():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    source=root/'data/livingbim/extracted/L3_C102/L3_C102.pts'
    if not source.exists():pytest.skip('LivingBIM scan unavailable')
    _,block=next(pts_chunks(source,25000)); xyz=block[:,:3]
    source_cloud=o3d.geometry.PointCloud();source_cloud.points=o3d.utility.Vector3dVector(xyz)
    source_cloud.colors=o3d.utility.Vector3dVector(block[:,4:7]/255.)
    grid=Grid(xyz.min(axis=0),xyz.max(axis=0),.01)
    for chunk in np.array_split(block,7):grid.add(chunk)
    actual=grid.cloud(); expected=source_cloud.voxel_down_sample(.01)
    distances,indices=cKDTree(np.asarray(actual.points)).query(np.asarray(expected.points))
    assert len(expected.points)==len(actual.points) and distances.max()<1e-10
    assert np.allclose(np.asarray(expected.colors),np.asarray(actual.colors)[indices],atol=1e-10)
