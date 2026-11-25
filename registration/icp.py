import open3d as o3d

from config import ICP_DISTANCE
from features import estimate_normals


def run_icp(source, target, initial_transformation):
    reg = o3d.pipelines.registration

    estimate_normals(target)

    result = reg.registration_icp(
        source,
        target,
        ICP_DISTANCE,
        initial_transformation,
        reg.TransformationEstimationPointToPlane(),
        reg.ICPConvergenceCriteria(
            relative_fitness=1e-6,
            relative_rmse=1e-6,
            max_iteration=100
        )
    )

    print("\nICP Result:")
    print(result)
    print(result.transformation)

    return result
