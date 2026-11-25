import copy
import numpy as np
import open3d as o3d

from config import ROTATION_DEGREES, TRANSLATION


def create_transformation():
    angles = np.radians(ROTATION_DEGREES)

    rotation = o3d.geometry.get_rotation_matrix_from_xyz(
        angles
    )

    transformation = np.eye(4)

    transformation[:3, :3] = rotation
    transformation[:3, 3] = TRANSLATION

    return transformation


def apply_test_transformation(source):
    transformation = create_transformation()

    transformed_source = copy.deepcopy(source)
    transformed_source.transform(transformation)

    expected = np.linalg.inv(transformation)

    return transformed_source, expected
