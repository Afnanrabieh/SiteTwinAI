"""Check the real alignment against things registration never saw: labelled doors and windows.

    python validation/real_scan_check.py --design design_processed.ply --scan processed_voxel_0.01.ply

LivingBIM L3_C102 ships two independent descriptions of the same room. The scan comes cut into
parts that the dataset's authors labelled (door_1, window_2, wall_7, floor_1, ...), and the IFC
model names every element (IfcDoor, IfcPlate for glazing, IfcWallStandardCase, IfcSlab,
IfcCovering for ceilings). Registration uses neither set of labels; it sees bare points.

So for each orientation registration considered, this moves the labelled scan parts with that
orientation's transformation and measures how far they land from the IFC element of the same
kind. In the right orientation the scanned door is at the modelled door. In a wrong one that
merely fits the walls, it is not.

With --benchmark, the poses that registration_benchmark.py recorded for the same room are graded
the same way. A pose counts as correct when the scanned door's middle is within 5 cm of the
modelled door's middle, measured along the wall and in height. Across the wall the two are not
comparable: the scanner sees the door leaf's surface, the model holds the whole frame.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
ROOM = ROOT / "student1-data-preprocessing" / "data" / "livingbim" / "extracted" / "L3_C102"
KINDS = {"door": ("IfcDoor",), "window": ("IfcPlate", "IfcMember", "IfcDoor"), "wall": ("IfcWallStandardCase", "IfcColumn"),
         "floor": ("IfcSlab",), "ceiling": ("IfcCovering",)}


def ifc_points(path: Path) -> dict[str, np.ndarray]:
    import ifcopenshell
    import ifcopenshell.geom

    sys.path.insert(0, str(ROOT / "student1-data-preprocessing"))
    from sitetwin.ifc_design import sample_triangles

    model, settings, rng = ifcopenshell.open(str(path)), ifcopenshell.geom.settings(), np.random.default_rng(0)
    settings.set("use-world-coords", True)
    out: dict[str, list] = {}
    for kind in sorted({k for kinds in KINDS.values() for k in kinds}):
        for element in model.by_type(kind):
            if element.Representation is None:
                continue
            shape = ifcopenshell.geom.create_shape(settings, element)
            vertices = np.asarray(shape.geometry.verts).reshape(-1, 3)
            faces = np.asarray(shape.geometry.faces).reshape(-1, 3)
            out.setdefault(kind, []).append(sample_triangles(vertices, faces, 0.02, rng)[0])
    return {kind: np.vstack(parts) for kind, parts in out.items()}


def labelled_scan(limit: int = 4000) -> dict[str, dict[str, np.ndarray]]:
    parts: dict[str, dict[str, np.ndarray]] = {kind: {} for kind in KINDS}
    for file in sorted((ROOM / "L3_C102_Slices").glob("S*/*.txt")):
        kind = file.stem.split("_")[0]
        if kind not in KINDS:
            continue
        # Read an even sample: some parts hold millions of rows.
        with open(file, "rb") as f:
            rows = sum(chunk.count(b"\n") for chunk in iter(lambda: f.read(1 << 22), b""))
        step = max(1, rows // limit)
        with open(file) as f:
            points = [line.split()[:3] for index, line in enumerate(f) if index % step == 0 and line.strip()]
        parts[kind][f"{file.parent.name}/{file.stem}"] = np.asarray(points, float)
    return parts


def door_offset(door: np.ndarray, model: np.ndarray) -> float:
    """Distance in metres between the two doors' middles, in the plane of the door when they share it."""
    ours, theirs = np.percentile(door, [1, 99], axis=0), np.percentile(model, [0, 100], axis=0)
    gap = ours.mean(0) - theirs.mean(0)
    across = int(np.argmin((theirs[1] - theirs[0])))
    # The leaf and the frame differ by a few centimetres across the wall; more is a real miss.
    return float(np.linalg.norm(gap if abs(gap[across]) > 0.20 else np.delete(gap, across)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", type=Path, required=True)
    ap.add_argument("--scan", type=Path, required=True)
    ap.add_argument("--benchmark", type=Path, help="registration_<room>.json to grade as well")
    args = ap.parse_args()
    if not ROOM.is_dir():
        sys.exit(f"The extracted LivingBIM room is missing: {ROOM}. See student1-data-preprocessing/README.md.")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.schemas.models import PreprocessingRequest
    from app.services import preprocessing, registration

    options = PreprocessingRequest()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, contextlib.redirect_stdout(io.StringIO()):
        report = preprocessing.run(args.design.resolve(), args.scan.resolve(), Path(folder), voxel_size=options.voxelSize,
                                   nb_neighbors=options.nbNeighbors, std_ratio=options.stdRatio)["datasets"]
        aligned = registration._gravity_module().align(report["design"]["output_file"], report["as_built"]["output_file"])

    model, scan, rows = ifc_points(ROOM / "L3_HW_C102.ifc"), labelled_scan(), []
    trees = {kind: cKDTree(np.vstack([model[t] for t in types if t in model])) for kind, types in KINDS.items()}
    chosen = aligned["best"]["yaw"]
    for candidate in sorted(aligned["candidates"], key=lambda c: -c["fitness"]):
        t = np.asarray(candidate["transformation"])
        row = {"yaw_candidate_deg": candidate["yaw"], "chosen": candidate["yaw"] == chosen, "fitness": round(candidate["fitness"], 4),
               "door_offset_cm": round(100 * door_offset(scan["door"]["S4/door_1"] @ t[:3, :3].T + t[:3, 3], model["IfcDoor"]), 1),
               "transformation": t.tolist(), "median_distance_cm": {}, "within_10cm_pct": {}, "parts": {}}
        for kind, parts in scan.items():
            distances = {name: trees[kind].query(p @ t[:3, :3].T + t[:3, 3])[0] for name, p in parts.items()}
            if not distances:
                continue
            every = np.concatenate(list(distances.values()))
            row["median_distance_cm"][kind] = round(float(np.median(every)) * 100, 1)
            row["within_10cm_pct"][kind] = round(float((every < 0.10).mean()) * 100, 1)
            row["parts"].update({name: round(float(np.median(d)) * 100, 1) for name, d in distances.items()})
        rows.append(row)
        print(row["yaw_candidate_deg"], "CHOSEN" if row["chosen"] else "", "fitness", row["fitness"], "door offset cm", row["door_offset_cm"], "median cm", row["median_distance_cm"], "within 10 cm %", row["within_10cm_pct"])
        if row["chosen"]:
            print("   parts (median cm):", row["parts"])
    graded = []
    for entry in json.loads(args.benchmark.read_text()) if args.benchmark else []:
        row = {key: entry.get(key) for key in ("method", "case", "status", "fitness", "inlier_rmse_m", "seconds")}
        if entry["status"] == "completed":
            t = np.asarray(entry["final_transformation"])
            offset = door_offset(scan["door"]["S4/door_1"] @ t[:3, :3].T + t[:3, 3], model["IfcDoor"])
            row |= {"final_yaw_deg": entry["final_yaw_deg"], "door_offset_cm": round(offset * 100, 1), "correct": offset <= 0.05}
        graded.append(row)
        print(row)
    target = Path(__file__).resolve().parent / "results" / "real_scan_check.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps({"room": "LivingBIM L3_C102", "fitness_margin_to_second": aligned["fitness_margin_to_second"], "candidates": rows, "benchmark_poses": graded}, indent=1))


if __name__ == "__main__":
    main()
