import json
import numpy as np
import open3d as o3d
import pytest
from sitetwin.core import Config, DataError, bounds, convert_units, downsample, load_cloud, remove_outliers, run_pipeline, save_cloud
from examples.generate_and_experiment import synthetic

def make(points):
    c=o3d.geometry.PointCloud(); c.points=o3d.utility.Vector3dVector(np.asarray(points,dtype=float)); return c

@pytest.mark.parametrize('ext',['ply','pcd'])
def test_formats(tmp_path, ext):
    c,_=synthetic(n_per_surface=50,outliers=3)
    path=tmp_path/f'cloud.{ext}'
    assert o3d.io.write_point_cloud(str(path),c)
    assert np.allclose(np.asarray(load_cloud(path).points),np.asarray(c.points),atol=1e-5)

def test_invalid_files(tmp_path):
    for name, data in [('missing.ply',None),('empty.ply',b''),('broken.pcd',b'not a cloud'),('unknown.xyz',b'1')]:
        path=tmp_path/name
        if data is not None: path.write_bytes(data)
        with pytest.raises(DataError): load_cloud(path)
    with pytest.raises(DataError): save_cloud(tmp_path/'empty.ply',make(np.empty((0,3))))

@pytest.mark.parametrize('value',[float('nan'),float('inf'),float('-inf')])
def test_invalid_coordinates(value):
    with pytest.raises(DataError): bounds(make([[0,0,0],[value,0,0]]))

def test_units_and_no_mutation():
    c=make([[1000,2000,3000],[0,0,0]])
    result, matrix=convert_units(c,'mm','m')
    assert np.allclose(np.asarray(result.points)[0],[1,2,3])
    assert np.allclose(matrix @ [1000,2000,3000,1],[1,2,3,1])
    assert np.asarray(c.points)[0,0]==1000

@pytest.mark.parametrize('density',[100,1000])
def test_voxels_and_geometry(density):
    c,_=synthetic(n_per_surface=density,outliers=0)
    small=downsample(c,0.03); big=downsample(c,0.4)
    assert len(big.points)<len(small.points)<=len(c.points)
    # All synthetic points remain on their original plane after averaging within voxels,
    # except near intersections; dimensions remain close to the room dimensions.
    assert np.allclose(bounds(big)['dimensions'],[4,3,2.8],atol=0.4)

def test_outlier_settings():
    rng=np.random.default_rng(3)
    c=make(np.vstack([rng.normal(0,0.1,(500,3)),[[10,10,10],[12,12,12]]]))
    strict=remove_outliers(c,10,1.0); loose=remove_outliers(c,20,3.0)
    assert len(strict.points)<len(c.points)
    assert len(loose.points)>=len(strict.points)
    with pytest.raises(DataError): remove_outliers(c,1000,1.0)

def test_synthetic_reproducibility():
    a,b=synthetic(seed=5,n_per_surface=20); c,d=synthetic(seed=5,n_per_surface=20)
    assert np.array_equal(np.asarray(a.points),np.asarray(c.points))
    assert np.array_equal(np.asarray(b.points),np.asarray(d.points))
    assert not np.array_equal(np.asarray(b.points),np.asarray(synthetic(seed=6,n_per_surface=20)[1].points))

def test_pipeline_roundtrip(tmp_path):
    design,scan=synthetic(n_per_surface=300,outliers=30)
    p=tmp_path/'design.ply'; q=tmp_path/'scan.ply'; save_cloud(p,design); save_cloud(q,scan)
    r=run_pipeline(p,q,tmp_path/'out',Config('m','m',voxel_size=.1,nb_neighbors=10,std_ratio=2))
    assert json.loads((tmp_path/'out/report.json').read_text())['alignment']=='not performed'
    for entry in r['datasets'].values():
        result=load_cloud(entry['output_file'])
        assert len(result.points)==entry['final_points']>0
        assert np.allclose(bounds(result)['dimensions'],entry['bounds_after']['dimensions'])
        assert entry['original_points']>=entry['downsampled_points']>=entry['final_points']
    with pytest.raises(DataError): run_pipeline(tmp_path/'out/design_processed.ply',q,tmp_path/'out',Config('m','m'))

@pytest.mark.parametrize('kwargs',[{'voxel_size':0},{'std_ratio':float('nan')},{'nb_neighbors':1},{'design_unit':'unknown'}])
def test_bad_config(kwargs):
    args={'design_unit':'m','as_built_unit':'m'}; args.update(kwargs)
    with pytest.raises(DataError): Config(**args)

def test_nonfinite_in_ply_file(tmp_path):
    path=tmp_path/'nan.ply'
    path.write_text('ply\nformat ascii 1.0\nelement vertex 2\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\nnan 1 2\n')
    with pytest.raises(DataError, match='NaN or infinity'):
        load_cloud(path)

def test_tiny_cloud_and_invalid_filter_params():
    c=make([[0,0,0],[1,1,1]])
    with pytest.raises(DataError): remove_outliers(c,2,1)
    with pytest.raises(DataError): downsample(c,0)
    with pytest.raises(DataError): remove_outliers(make([[0,0,0],[1,1,1],[2,2,2]]),2,-1)

def test_unit_conversion_preserves_normals_and_colors():
    c=make([[1000,0,0],[0,0,0]])
    c.normals=o3d.utility.Vector3dVector([[0,0,1],[0,1,0]])
    c.colors=o3d.utility.Vector3dVector([[.1,.2,.3],[.4,.5,.6]])
    result,_=convert_units(c,'mm','m')
    assert np.array_equal(np.asarray(result.normals),np.asarray(c.normals))
    assert np.array_equal(np.asarray(result.colors),np.asarray(c.colors))
    assert np.allclose(np.asarray(result.points)[0],[1,0,0])

def test_failed_rerun_does_not_leave_old_report(tmp_path):
    c,_=synthetic(n_per_surface=30,outliers=0)
    src=tmp_path/'input.ply'; save_cloud(src,c)
    out=tmp_path/'output'
    run_pipeline(src,src,out,Config('m','m',nb_neighbors=5))
    assert (out/'report.json').exists()
    with pytest.raises(DataError):
        run_pipeline(src,tmp_path/'missing.ply',out,Config('m','m',nb_neighbors=5))
    assert not (out/'report.json').exists()
