import numpy as np
import open3d as o3d
import pytest
from scipy.spatial.distance import cdist
from examples.demo import make_page
from sitetwin.core import Config, DataError, convert_units, downsample, load_cloud, remove_outliers, run_pipeline, save_cloud
from validation.evaluate import dataset, trace_voxels


def make(points):
    c=o3d.geometry.PointCloud(); c.points=o3d.utility.Vector3dVector(np.asarray(points, dtype=float)); return c


def test_voxel_centroids_independent_fixture():
    # Open3D's origin is minimum bound minus half a voxel. The two pairs
    # lie in separate 1 m cells; the expected centroids are computed by hand.
    points=np.array([[0,0,0],[.2,0,0],[2,0,0],[2.2,0,0]])
    actual=np.asarray(downsample(make(points),1).points)
    expected=np.array([[.1,0,0],[2.1,0,0]])
    assert np.allclose(actual[np.argsort(actual[:,0])],expected)


@pytest.mark.parametrize('k,ratio',[(3,.5),(3,2.),(4,1.)])
def test_sor_against_brute_force_reference(k,ratio):
    points=np.array([[0.,0,0],[.1,0,0],[.2,0,0],[.3,0,0],[.4,0,0],[2.,0,0],[5.,0,0],[9,0,0]])
    # Open3D 0.19 SearchKNN includes the query itself and uses sample std.
    mean_dist=np.sort(cdist(points,points),axis=1)[:,:k].mean(axis=1)
    expected=points[(mean_dist>0)&(mean_dist<mean_dist.mean()+ratio*mean_dist.std(ddof=1))]
    assert np.array_equal(np.asarray(remove_outliers(make(points),k,ratio).points),expected)


def test_sor_degenerate_duplicate_cloud_fails_explicitly():
    with pytest.raises(DataError, match='empty'):
        remove_outliers(make(np.zeros((10,3))),3,2.)


def test_trace_labels_and_mixed_voxel():
    scan=np.array([[0.,0,0],[.01,0,0],[2,0,0],[4,0,0]])
    traced,out,geo=trace_voxels(scan,np.array([0,-1,1,-1]),1.)
    assert len(traced.points)==3
    assert np.count_nonzero(out & geo)==1
    assert np.count_nonzero(out & ~geo)==1
    assert np.count_nonzero(geo & ~out)==1


def test_six_surface_labels_reproduce():
    truth,scan,labels=dataset(42,50,.008,10)
    _,scan2,labels2=dataset(42,50,.008,10)
    assert np.array_equal(scan,scan2) and np.array_equal(labels,labels2)
    assert len(truth)==300 and (labels==-1).sum()==10
    assert np.all(truth[250:,2]==2.8)  # ceiling present


def test_millimeter_handoff_roundtrip(tmp_path):
    rng=np.random.default_rng(41); xyz=rng.normal(size=(500,3))*1000
    c=make(xyz); c.normals=o3d.utility.Vector3dVector(np.tile([0,0,1.],(500,1)))
    source=tmp_path/'source.ply'; save_cloud(source,c)
    report=run_pipeline(source,source,tmp_path/'out',Config('mm','mm',voxel_size=.02,nb_neighbors=10))
    entry=report['datasets']['design']; result=load_cloud(entry['output_file'])
    converted,_=convert_units(load_cloud(source),'mm','m')
    expected=remove_outliers(downsample(converted,.02),10,2.)
    assert np.allclose(np.asarray(result.points),np.asarray(expected.points),atol=1e-8)
    assert np.allclose(np.asarray(result.normals),np.asarray(expected.normals),atol=1e-8)
    assert entry['output_unit']=='m' and np.allclose(np.diag(entry['transform_input_to_output']),[.001,.001,.001,1])


def test_demo_summary_uses_report_values(monkeypatch):
    monkeypatch.setattr('examples.demo.get_plotlyjs',lambda:'')
    before=make([[0,0,0],[1,0,0],[2,0,0],[3,0,0]])
    after=make([[0,0,0],[1,0,0],[2,0,0]])
    entry={'original_points':4,'final_points':3,'timings_seconds':{'load':.01,'save':.005},
           'downsampling_reduction_percent':25.,'outlier_removal_percent':0.}
    report={'datasets':{'design':entry,'as_built':entry},'parameters':{'voxel_size':.05,'nb_neighbors':20,'std_ratio':2.}}
    page=make_page(report,{'design':(before,after),'as_built':(before,after)})
    assert page.count('<strong>4</strong>')==2
    assert page.count('<strong>3</strong>')==2
    assert page.count('<strong>25.00%</strong>')==2
    assert page.count('<strong>15.0 <small>ms</small></strong>')==2
