import numpy as np
import open3d as o3d

from config import EVALUATION_DISTANCE


def evaluate(source, target, transformation, name):
    result = o3d.pipelines.registration.evaluate_registration(
        source,
        target,
        EVALUATION_DISTANCE,
        transformation
    )

    metrics = {
        "fitness": float(result.fitness),
        "inlier_rmse": (
            float(result.inlier_rmse)
            if result.fitness > 0
            else None
        )
    }

    print(f"\n{name}")
    print(metrics)

    return metrics


def transformation_error(estimated, expected):
    rotation_difference = (
        estimated[:3, :3] @ expected[:3, :3].T
    )

    cosine = (np.trace(rotation_difference) - 1) / 2
    cosine = np.clip(cosine, -1, 1)

    rotation_error = np.degrees(np.arccos(cosine))

    translation_error = np.linalg.norm(
        estimated[:3, 3] - expected[:3, 3]
    )

    return {
        "rotation_error_degrees": float(rotation_error),
        "translation_error_meters": float(translation_error)
    }
