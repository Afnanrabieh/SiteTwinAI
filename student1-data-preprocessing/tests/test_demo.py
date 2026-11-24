import numpy as np
from examples.demo import make_figure
from examples.generate_and_experiment import synthetic
from sitetwin.core import downsample


def test_demo_plots_full_clouds_with_matching_scale():
    before, _ = synthetic(seed=4, n_per_surface=30, outliers=0)
    after = downsample(before, .2)
    fig = make_figure(before, after)
    assert len(fig.data[0].x) == len(before.points)
    assert len(fig.data[1].x) == len(after.points)
    assert np.allclose(fig.data[0].x, np.asarray(before.points)[:, 0])
    assert fig.layout.scene.xaxis.range == fig.layout.scene2.xaxis.range
    assert fig.layout.scene.camera == fig.layout.scene2.camera
