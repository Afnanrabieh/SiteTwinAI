import open3d as o3d

from config import RANSAC_DISTANCE


def run_ransac(
    source,
    target,
    source_features,
    target_features,
    distance=None
):
    reg = o3d.pipelines.registration

    max_distance = RANSAC_DISTANCE if distance is None else distance

    result = reg.registration_ransac_based_on_feature_matching(
        source,
        target,
        source_features,
        target_features,
        True,
        max_distance,
        reg.TransformationEstimationPointToPoint(False),
        3,
        [
            reg.CorrespondenceCheckerBasedOnEdgeLength(0.9),
            reg.CorrespondenceCheckerBasedOnDistance(
                max_distance
            )
        ],
        reg.RANSACConvergenceCriteria(100000, 0.999)
    )

    print("\nRANSAC Result:")
    print(result)
    print(result.transformation)

    return result
