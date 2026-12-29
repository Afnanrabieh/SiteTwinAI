"""Ground-truth scenarios: build a room, change it by a known amount, run the real pipeline.

    python validation/ground_truth.py            # every scenario, writes validation/results/
    python validation/ground_truth.py --only wall_20cm three_patches
    python validation/ground_truth.py --export wall_20cm validation/demo     # files to upload in the app

The design and the scan are sampled independently, so no scan point is a copy of a design
point, and the scan is noisy, rotated and shifted before it enters the pipeline. Each scenario
then goes through the application's own preprocessing, registration and deviation services with
their default settings. Nothing here tunes a setting per scenario.

A detected structural region counts for a change when its centre lies on that changed surface
(within 15 cm). A region on no changed surface is a false positive; a change larger than the
tolerance with no region is a false negative; a change within the tolerance must stay silent.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import open3d as o3d

ROOT = Path(__file__).resolve().parents[1]
RESULTS = Path(__file__).resolve().parent / "results"
sys.path.insert(0, str(ROOT / "backend"))

TOLERANCE_M = 0.05
MATCH_M = 0.15
LX, LY, LZ = 5.0, 4.0, 2.8

# A surface is (origin, edge u, edge v). The column and the partition are in the design and in
# every scan; without them the room looks the same turned by 180 degrees.
Surface = tuple[np.ndarray, np.ndarray, np.ndarray]


def _rect(o, u, v) -> Surface:
    return np.array(o, float), np.array(u, float), np.array(v, float)


def room() -> dict[str, Surface]:
    surfaces = {
        "floor": _rect((0, 0, 0), (LX, 0, 0), (0, LY, 0)),
        "ceiling": _rect((0, 0, LZ), (LX, 0, 0), (0, LY, 0)),
        "west": _rect((0, 0, 0), (0, LY, 0), (0, 0, LZ)),
        "east": _rect((LX, 0, 0), (0, LY, 0), (0, 0, LZ)),
        "south": _rect((0, 0, 0), (LX, 0, 0), (0, 0, LZ)),
        "north": _rect((0, LY, 0), (LX, 0, 0), (0, 0, LZ)),
        "partition": _rect((1.6, 0, 0), (0, 1.3, 0), (0, 0, LZ)),
    }
    x, y, s = 1.0, 2.6, 0.4
    for name, o, u in (("c1", (x, y), (s, 0)), ("c2", (x, y + s), (s, 0)), ("c3", (x, y), (0, s)), ("c4", (x + s, y), (0, s))):
        surfaces[name] = _rect((*o, 0), (*u, 0), (0, 0, LZ))
    return surfaces


@dataclass
class Change:
    """One surface, or a square metre of it, moved or turned by a known amount."""

    surface: str
    shift_m: float = 0.0        # toward the room's inside; negative is outward
    turn_deg: float = 0.0       # about the wall's own vertical edge, into the room
    patch: tuple[float, float] | None = None   # centre of a 1 m x 1 m patch, in metres along u and v


@dataclass
class Scenario:
    name: str
    group: str
    changes: list[Change] = field(default_factory=list)
    spacing_m: float = 0.03
    noise_m: float = 0.005


INWARD = {"west": (1, 0, 0), "east": (-1, 0, 0), "south": (0, 1, 0), "north": (0, -1, 0), "floor": (0, 0, 1), "ceiling": (0, 0, -1)}


def _many() -> list[Change]:
    return [Change("east", 0.12, patch=(2.0, 1.4)), Change("north", 0.15, patch=(3.5, 1.4)), Change("south", 0.20, patch=(3.6, 1.4))]


SCENARIOS = [
    Scenario("unchanged", "baseline"),
    *[Scenario(f"wall_{cm}cm", "magnitude", [Change("east", cm / 100)]) for cm in (3, 7, 10, 15, 20, 25)],
    Scenario("wall_10cm_outward", "translation", [Change("east", -0.10)]),
    Scenario("ceiling_10cm_lower", "translation", [Change("ceiling", 0.10)]),
    Scenario("wall_turned_2deg", "rotation", [Change("east", turn_deg=2)]),
    Scenario("wall_turned_3deg", "rotation", [Change("east", turn_deg=3)]),
    Scenario("two_opposite_walls", "multiple", [Change("east", 0.20), Change("west", 0.10)]),
    # Known limitation: registration cannot tell which of two facing walls moved, and slides.
    # Known limitation: walls that meet at a corner form one connected cluster.
    Scenario("two_walls_sharing_a_corner", "multiple", [Change("east", 0.20), Change("north", 0.10)]),
    Scenario("three_patches", "multiple", _many()),
    *[Scenario(f"spacing_{mm}mm", "density", [Change("east", 0.15)], spacing_m=mm / 1000) for mm in (20, 40, 50, 70)],
    *[Scenario(f"spacing_{mm}mm_unchanged", "density", spacing_m=mm / 1000) for mm in (20, 50, 70)],
    *[Scenario(f"noise_{mm}mm", "noise", [Change("east", 0.15)], noise_m=mm / 1000) for mm in (0, 10, 20)],
    *[Scenario(f"noise_{mm}mm_unchanged", "noise", noise_m=mm / 1000) for mm in (10, 20)],
]


def sample(surface: Surface, spacing: float, rng) -> tuple[np.ndarray, np.ndarray]:
    """Random points on a surface, one per spacing², with their (u, v) position in metres."""
    o, u, v = surface
    lu, lv = np.linalg.norm(u), np.linalg.norm(v)
    uv = rng.uniform(0, 1, (int(lu * lv / spacing**2), 2))
    return o + uv[:, :1] * u + uv[:, 1:] * v, uv * (lu, lv)


def _offset(change: Change, uv: np.ndarray) -> np.ndarray:
    """How far each point of the changed surface moves toward the inside."""
    move = np.full(len(uv), change.shift_m) + uv[:, 0] * np.tan(np.radians(change.turn_deg))
    if change.patch:
        move = np.where((np.abs(uv - np.array(change.patch)) <= 0.5).all(1), move, 0.0)
    return move


def build(scenario: Scenario, seed: int = 0):
    """The design, the scan in the design's frame, and each change's true surface points."""
    rng = np.random.default_rng(seed)
    design = np.vstack([sample(s, scenario.spacing_m, rng)[0] for s in room().values()])
    changes = {c.surface: c for c in scenario.changes}
    scan, truth = [], []
    for name, surface in room().items():
        points, uv = sample(surface, scenario.spacing_m, rng)
        if name in changes:
            move = _offset(changes[name], uv)
            points = points + move[:, None] * np.array(INWARD[name], float)
            truth.append((changes[name], points[np.abs(move) > 1e-9], move[np.abs(move) > 1e-9]))
        scan.append(points)
    scan = np.vstack(scan)
    # A scanner in the room does not see what lies behind a wall that moved inward.
    for name, change in changes.items():
        if change.shift_m > 0 and change.patch is None and name in ("east", "north"):
            axis, wall = (0, LX) if name == "east" else (1, LY)
            scan = scan[scan[:, axis] <= wall - change.shift_m + 1e-9]
    return design, scan + rng.normal(0, scenario.noise_m, scan.shape), truth


def _save(path: Path, points: np.ndarray) -> None:
    o3d.io.write_point_cloud(str(path), o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points)))


def run(scenario: Scenario) -> dict:
    """Run one scenario through the application's three services and score it."""
    from scipy.spatial import cKDTree
    from scipy.spatial.transform import Rotation

    from app.schemas.models import DeviationRequest, PreprocessingRequest, RegistrationRequest
    from app.services import deviation_detection, preprocessing, registration

    design, scan, truth = build(scenario)
    applied = np.eye(4)
    applied[:3, :3] = Rotation.from_euler("z", 90, degrees=True).as_matrix()
    applied[:3, 3] = (3.0, -2.0, 0.5)
    options, defaults = PreprocessingRequest(), DeviationRequest()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name, contextlib.redirect_stdout(io.StringIO()):
        folder = Path(name)
        _save(folder / "design.ply", design)
        _save(folder / "scan.ply", scan @ applied[:3, :3].T + applied[:3, 3])
        pre = preprocessing.run(folder / "design.ply", folder / "scan.ply", folder / "out", voxel_size=options.voxelSize,
                                nb_neighbors=options.nbNeighbors, std_ratio=options.stdRatio)["datasets"]
        aligned = registration.run(Path(pre["design"]["output_file"]), Path(pre["as_built"]["output_file"]),
                                   folder / "out", method=RegistrationRequest().method)
        result = deviation_detection.run(Path(pre["design"]["output_file"]), folder / "out" / aligned["alignedFile"],
                                         folder / "out", threshold=defaults.threshold, voxel=defaults.voxelSize)

    left = np.asarray(aligned["transformation"]) @ applied
    centre = scan.mean(0)
    regions = [r for r in result["regions"] if r["type"] in ("extra_or_displaced", "recessed_or_missing_material")]
    matched: dict[int, list[dict]] = {i: [] for i in range(len(truth))}
    false = []
    for region in regions:
        gaps = [cKDTree(points).query(region["centroid"])[0] for _, points, _ in truth]
        if gaps and min(gaps) <= MATCH_M:
            matched[int(np.argmin(gaps))].append(region)
        else:
            false.append(region)
    found = []
    for index, (change, _, move) in enumerate(truth):
        beyond = np.abs(move) > TOLERANCE_M
        expected = float(np.abs(move[beyond]).mean()) if beyond.any() else None
        own = matched[index]
        weight = sum(r["points"] for r in own)
        measured = sum(abs(r["meanDeviationM"]) * r["points"] for r in own) / weight if own else None
        found.append({"surface": change.surface, "expected_cm": round(expected * 100, 1) if expected else None,
                      "measured_cm": round(measured * 100, 1) if measured else None, "regions": len(own),
                      "description": max(own, key=lambda r: r["points"])["description"] if own else None})
    expected_changes = [f for f in found if f["expected_cm"] is not None]
    # A region on a surface that moved less than the tolerance is a false alarm too.
    false_positives = len(false) + sum(f["regions"] for f in found if f["expected_cm"] is None)
    missed = sum(1 for f in expected_changes if f["regions"] == 0)
    errors = [abs(f["measured_cm"] - f["expected_cm"]) for f in expected_changes if f["measured_cm"] is not None]
    return {
        "scenario": scenario.name, "group": scenario.group, "spacing_mm": round(scenario.spacing_m * 1000), "noise_mm": round(scenario.noise_m * 1000),
        "expected_changes": len(expected_changes), "found": len(expected_changes) - missed,
        "false_positives": false_positives, "false_negatives": missed,
        "expected_cm": [f["expected_cm"] for f in expected_changes], "measured_cm": [f["measured_cm"] for f in expected_changes],
        "mean_error_cm": round(float(np.mean(errors)), 2) if errors else None,
        "regions": len(regions), "within_tolerance_pct": round(result["summary"]["withinTolerancePercent"], 1),
        **{k: result["clustering"][k] for k in ("structuralPoints", "groupedPoints", "ungroupedPoints")},
        "registration_error_deg": round(float(np.degrees(np.arccos(np.clip((np.trace(left[:3, :3]) - 1) / 2, -1, 1)))), 3),
        "registration_error_cm": round(float(np.linalg.norm(left[:3, :3] @ centre + left[:3, 3] - centre)) * 100, 2),
        "passed": missed == 0 and false_positives == 0, "changes": found, "eps": result["parameters"]["eps"],
        "min_points": result["parameters"]["minPoints"], "min_region_points": result["parameters"]["minRegionPoints"],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", choices=[s.name for s in SCENARIOS])
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--export", nargs=2, metavar=("SCENARIO", "FOLDER"), help="write that scenario's two clouds and stop")
    args = ap.parse_args()
    if args.export:
        name, folder = args.export[0], Path(args.export[1])
        design, scan, _ = build(next(s for s in SCENARIOS if s.name == name))
        folder.mkdir(parents=True, exist_ok=True)
        _save(folder / "design.ply", design)
        _save(folder / f"scan_{name}.ply", scan)
        return print(f"Wrote {folder / 'design.ply'} and {folder / f'scan_{name}.ply'}")
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    chosen = [s for s in SCENARIOS if not args.only or s.name in args.only]
    rows = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, chosen):
            rows.append(row)
            print(f"{'PASS' if row['passed'] else 'FAIL'}  {row['scenario']:24} expected {row['expected_cm']} measured {row['measured_cm']} cm, "
                  f"regions {row['regions']}, false+ {row['false_positives']}, false- {row['false_negatives']}, "
                  f"ungrouped {row['ungroupedPoints']}/{row['structuralPoints']}, alignment {row['registration_error_deg']} deg {row['registration_error_cm']} cm", flush=True)
    expected, found, false = (sum(r[k] for r in rows) for k in ("expected_changes", "found", "false_positives"))
    summary = {"scenarios": len(rows), "passed": sum(r["passed"] for r in rows), "expected_changes": expected, "found": found,
               "false_positives": false, "recall": found / expected if expected else None}
    print(json.dumps(summary))
    if not args.only:
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "ground_truth.json").write_text(json.dumps({"summary": summary, "scenarios": rows}, indent=1))
        fields = [k for k in rows[0] if k != "changes"]
        with open(RESULTS / "ground_truth.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
