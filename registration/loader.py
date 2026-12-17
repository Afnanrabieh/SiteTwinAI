import open3d as o3d
import numpy as np

from config import (
    TARGET_PATH,
    SOURCE_PATH,
    TARGET_COLOR,
    SOURCE_COLOR
)


def load_point_cloud(path):
    if not path.exists():
        raise FileNotFoundError(path)

    cloud = o3d.io.read_point_cloud(str(path))

    if cloud.is_empty():
        raise ValueError(f"Empty point cloud: {path}")

    if not np.isfinite(np.asarray(cloud.points)).all():
        raise ValueError(f"Invalid points: {path}")

    return cloud


def load_data():
    target = load_point_cloud(TARGET_PATH)
    source = load_point_cloud(SOURCE_PATH)

    target.paint_uniform_color(TARGET_COLOR)
    source.paint_uniform_color(SOURCE_COLOR)

    print("Target:", target)
    print("Source:", source)

    return source, target
