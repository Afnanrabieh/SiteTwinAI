import open3d as o3d

from config import (
    RANSAC_DISTANCE,
    RANSAC_ATTEMPTS,
    RANSAC_ITERATIONS
)


def run_ransac(
    source,
    target,
    source_features,
    target_features
):

    reg = o3d.pipelines.registration

    best_result = None
    best_score = (-1.0, float("-inf"))

    for attempt in range(RANSAC_ATTEMPTS):

        print(
            f"\nRANSAC Attempt "
            f"{attempt + 1}/{RANSAC_ATTEMPTS}"
        )

        o3d.utility.random.seed(42 + attempt)

        result = (
            reg.registration_ransac_based_on_feature_matching(
                source,
                target,
                source_features,
                target_features,
                True,
                RANSAC_DISTANCE,
                reg.TransformationEstimationPointToPoint(
                    False
                ),
                3,
                [
                    reg.CorrespondenceCheckerBasedOnEdgeLength(
                        0.9
                    ),
                    reg.CorrespondenceCheckerBasedOnDistance(
                        RANSAC_DISTANCE
                    )
                ],
                reg.RANSACConvergenceCriteria(
                    RANSAC_ITERATIONS,
                    0.999
                )
            )
        )

        print("Fitness:", result.fitness)
        print("RMSE:", result.inlier_rmse)

        if result.fitness <= 0:
            continue

        score = (
            result.fitness,
            -result.inlier_rmse
        )

        if score > best_score:

            best_score = score
            best_result = result

            print("New best alignment found")

    if best_result is None:
        raise RuntimeError(
            "RANSAC failed to find a valid alignment"
        )

    print("\nBest RANSAC Result:")
    print(best_result)
    print(best_result.transformation)

    return best_result