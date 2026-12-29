"""Give the deviation module clouds and clustering settings that suit their point spacing.

``stage3_deviation.py`` was tuned on clouds with a point about every 2 cm. Two of its steps
depend on that spacing, and the pipeline's preprocessed clouds are several times sparser:

* It measures to the nearest design *point*. With design points 7 cm apart, a scan point
  lying exactly on a wall can be 5 cm from the nearest one, so points on the design surface
  are counted as deviations.
* It clusters with DBSCAN, 30 points within 10 cm. A flat wall sampled every 5 cm has about
  12 points in that circle, so every point is noise, however far the wall has moved.

This module fixes the inputs and leaves the comparison itself to the deviation module. It
fills the design surface between points that already lie on one plane, and it scales the
clustering settings so that they ask for the same thing at any spacing: the same share of a
fully sampled flat patch, and the same minimum region area. At the reference spacing both
steps change nothing.
"""

from __future__ import annotations

import math
from typing import Any

#: The spacing the module's defaults were tuned at, and those defaults.
REFERENCE_SPACING_M = 0.02
REFERENCE_EPS_M = 0.10
REFERENCE_MIN_POINTS = 30
REFERENCE_MIN_REGION_POINTS = 150
REFERENCE_OBJECT = {"eps": 0.20, "min_points": 100, "min_region_points": 500}

#: A neighbourhood spans at least this many point spacings, so it holds enough points to judge.
SPACINGS_PER_EPS = 3.0
#: No region rests on fewer points than this, however sparse the scan. It is the smallest
#: region the deviation module itself reports, for unobserved design surfaces.
FEWEST_REGION_POINTS = 50
#: Spacing within this factor of the reference counts as the reference.
SPACING_SLACK = 1.25

#: Two design points are joined only when both see the other within this distance of their
#: own tangent plane and their normals agree to about 15 degrees. Corners stay open.
PLANE_TOLERANCE_M = 0.01
NORMAL_AGREEMENT = 0.966
#: Reach of a join, in point spacings: wide enough to close a surface, and too short to
#: bridge a doorway or window.
JOIN_SPACINGS = 2.2


def surface_spacing(points: Any) -> float:
    """Typical distance between points on the surfaces of a cloud, in metres.

    Counts neighbours in a disc and returns the side of the square each one covers. The
    plain nearest-neighbour distance understates the spacing of randomly sampled surfaces.
    """
    import numpy as np
    from scipy.spatial import cKDTree

    if len(points) < 10:
        return REFERENCE_SPACING_M
    probe = points[np.random.default_rng(0).choice(len(points), min(3000, len(points)), replace=False)]
    tree = cKDTree(points)
    radius = 4 * float(np.median(tree.query(probe, k=2)[0][:, 1]))
    if radius <= 0:
        return REFERENCE_SPACING_M
    neighbours = float(np.median(tree.query_ball_point(probe, radius, return_length=True)))
    return math.sqrt(math.pi * radius**2 / neighbours)


def needs_filling(spacing: float) -> bool:
    return spacing > REFERENCE_SPACING_M * SPACING_SLACK


def fill_surface(points: Any, spacing: float) -> Any:
    """Add points on the straight lines between neighbouring coplanar points.

    Only gaps between existing points are filled, so no surface grows past its own edge.
    """
    import numpy as np
    import open3d as o3d
    from scipy.spatial import cKDTree

    cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    cloud.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=max(0.15, 3 * spacing), max_nn=30))
    normals = np.asarray(cloud.normals)
    pairs = cKDTree(points).query_pairs(JOIN_SPACINGS * spacing, output_type="ndarray")
    if len(pairs) == 0:
        return points
    first, second = pairs.T
    step = points[second] - points[first]
    joined = (
        (np.abs((normals[first] * normals[second]).sum(1)) > NORMAL_AGREEMENT)
        & (np.abs((step * normals[first]).sum(1)) < PLANE_TOLERANCE_M)
        & (np.abs((step * normals[second]).sum(1)) < PLANE_TOLERANCE_M)
    )
    first, step = first[joined], step[joined]
    between = np.maximum(1, np.ceil(np.linalg.norm(step, axis=1) / REFERENCE_SPACING_M).astype(int) - 1)
    filled = [points]
    for count in np.unique(between):
        chosen = between == count
        for index in range(1, count + 1):
            filled.append(points[first[chosen]] + step[chosen] * (index / (count + 1)))
    dense = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.vstack(filled)))
    # Finer than the module's own grid, so its downsampling sees every filled cell.
    return np.asarray(dense.voxel_down_sample(REFERENCE_SPACING_M * 0.6).points)


def _scaled(spacing: float, eps: float, min_points: int, min_region_points: int) -> dict[str, float | int]:
    """Settings that mean at ``spacing`` what the given ones mean at the reference spacing."""
    if not needs_filling(spacing):
        return {"eps": eps, "min_points": min_points, "min_region_points": min_region_points}
    reach = max(eps, SPACINGS_PER_EPS * spacing)
    share = min_points / (math.pi * eps**2 / REFERENCE_SPACING_M**2)
    per_area = (REFERENCE_SPACING_M / spacing) ** 2
    return {
        "eps": round(reach, 4),
        "min_points": max(5, round(share * math.pi * reach**2 / spacing**2)),
        "min_region_points": max(FEWEST_REGION_POINTS, round(min_region_points * per_area)),
    }


def structural_settings(spacing: float) -> dict[str, float | int]:
    return _scaled(spacing, REFERENCE_EPS_M, REFERENCE_MIN_POINTS, REFERENCE_MIN_REGION_POINTS)


def object_settings(spacing: float) -> dict[str, float | int]:
    return _scaled(spacing, **REFERENCE_OBJECT)
