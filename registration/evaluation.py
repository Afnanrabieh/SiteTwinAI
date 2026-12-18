import numpy as np
import open3d as o3d

from config import EVALUATION_DISTANCE


def evaluate(source, target, transformation, name, distance=None):
    result = o3d.pipelines.registration.evaluate_registration(
        source,
        target,
        EVALUATION_DISTANCE if distance is None else distance,
        transformation
    )

    metrics = {
        "fitness": float(result.fitness),
        "inlier_rmse": (
            float(result.inlier_rmse)
            if result.fitness > 0
            else None
        ),
        "correspondences": int(len(result.correspondence_set))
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


def transformation_magnitude(transformation):
    """How far this transformation moves a cloud: rotation angle and translation.

    This describes the transformation itself, not an error against a known answer.
    A real run has no ground truth, so no accuracy figure can be derived from it.
    """
    rotation = np.asarray(transformation)[:3, :3]

    cosine = (np.trace(rotation) - 1) / 2
    cosine = np.clip(cosine, -1, 1)

    return {
        "rotation_degrees": float(np.degrees(np.arccos(cosine))),
        "translation_meters": float(
            np.linalg.norm(np.asarray(transformation)[:3, 3])
        )
    }
