import open3d as o3d

from config import (
    VOXEL_SIZE,
    NORMAL_RADIUS,
    FEATURE_RADIUS
)


def estimate_normals(cloud, radius=NORMAL_RADIUS):

    cloud.estimate_normals(
        o3d.geometry.KDTreeSearchParamHybrid(
            radius=radius,
            max_nn=50
        )
    )

    cloud.normalize_normals()

    return cloud


def extract_fpfh(cloud):

    return o3d.pipelines.registration.compute_fpfh_feature(
        cloud,
        o3d.geometry.KDTreeSearchParamHybrid(
            radius=FEATURE_RADIUS,
            max_nn=150
        )
    )


def prepare_point_cloud(cloud):

    downsampled = cloud.voxel_down_sample(VOXEL_SIZE)

    if downsampled.is_empty():
        raise ValueError("Downsampled cloud is empty")

    estimate_normals(downsampled)

    features = extract_fpfh(downsampled)

    print("Downsampled:", downsampled)
    print("FPFH shape:", features.data.shape)

    return downsampled, features