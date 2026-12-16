import open3d as o3d

from config import ICP_SCALES
from features import estimate_normals


def run_icp(source, target, initial_transformation):

    reg = o3d.pipelines.registration

    current_transformation = (
        initial_transformation.copy()
    )

    result = None

    for stage, parameters in enumerate(
        ICP_SCALES,
        start=1
    ):

        voxel_size, distance, iterations = parameters

        print(f"\n=== ICP Stage {stage} ===")

        print("Voxel size:", voxel_size)
        print("Max distance:", distance)

        source_down = source.voxel_down_sample(
            voxel_size
        )

        target_down = target.voxel_down_sample(
            voxel_size
        )

        estimate_normals(
            target_down,
            radius=voxel_size * 2.5
        )

        stage_result = reg.registration_icp(
            source_down,
            target_down,
            distance,
            current_transformation,
            reg.TransformationEstimationPointToPlane(),
            reg.ICPConvergenceCriteria(
                relative_fitness=1e-6,
                relative_rmse=1e-6,
                max_iteration=iterations
            )
        )

        print("Fitness:", stage_result.fitness)
        print("RMSE:", stage_result.inlier_rmse)

        if stage_result.fitness <= 0:

            print("No correspondences. Stopping ICP.")
            break

        result = stage_result

        current_transformation = (
            result.transformation.copy()
        )

    if result is None:
        raise RuntimeError("Multi-scale ICP failed")

    print("\nFinal ICP Result:")
    print(result)
    print(result.transformation)

    return result