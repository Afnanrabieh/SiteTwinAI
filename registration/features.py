import open3d as o3d

from config import (
    VOXEL_SIZE,
    NORMAL_RADIUS,
    FEATURE_RADIUS
)


def estimate_normals(cloud, radius=None):
    cloud.estimate_normals(
        o3d.geometry.KDTreeSearchParamHybrid(
            radius=NORMAL_RADIUS if radius is None else radius,
            max_nn=30
        )
    )

    return cloud


def extract_fpfh(cloud, radius=None):
    return o3d.pipelines.registration.compute_fpfh_feature(
        cloud,
        o3d.geometry.KDTreeSearchParamHybrid(
            radius=FEATURE_RADIUS if radius is None else radius,
            max_nn=100
        )
    )


def prepare_point_cloud(
    cloud,
    voxel_size=None,
    normal_radius=None,
    feature_radius=None
):
    """Downsample, estimate normals and extract FPFH features.

    The radii keep the ratios config.py sets (two and five voxels), so calling this
    with only a voxel size scales the neighbourhoods with it. Passing nothing
    reproduces the configured defaults exactly.
    """
    voxel = VOXEL_SIZE if voxel_size is None else voxel_size

    downsampled = cloud.voxel_down_sample(voxel)

    if downsampled.is_empty():
        raise ValueError("Downsampled cloud is empty")

    estimate_normals(
        downsampled,
        voxel * 2 if normal_radius is None else normal_radius
    )

    features = extract_fpfh(
        downsampled,
        voxel * 5 if feature_radius is None else feature_radius
    )

    print("Downsampled:", downsampled)
    print("FPFH shape:", features.data.shape)

    return downsampled, features
