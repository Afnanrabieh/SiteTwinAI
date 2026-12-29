"""Compare every registration method on identical inputs with a known answer.

    python validation/registration_benchmark.py                    # controlled cases
    python validation/registration_benchmark.py --design D.ply --scan S.ply --name real

Methods
  gravity  student3-deviation-detection/registration_fix.py, through the API's own adapter
  fpfh     registration/ (FPFH + RANSAC + ICP), through the API's own adapter
  dana     the newer FPFH + multi-attempt RANSAC + multi-scale ICP on origin/dana-branch,
           read from git into a temporary folder; nothing on that branch is changed

Every method receives the same two files. In the controlled cases the as-built cloud is the
bundled synthetic scan, which was generated in the design's own frame, so moving it by a known
matrix M makes inverse(M) the correct answer. A supplied real pair has no known answer: its
rows carry no error and no pass mark, only the scores and the pose each start led to.

Each method runs in its own process with a time limit, two at a time, and every result is
scored by one function here rather than by each method's own report.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
RESULTS = Path(__file__).resolve().parent / "results"
METHODS = ("gravity", "fpfh", "dana")
SHIFT = (1.5, -0.8, 0.3)
#: name -> (yaw in degrees, translation in metres)
CASES = {
    "rotation_0": (0, (0, 0, 0)),
    "rotation_30": (30, (0, 0, 0)),
    "rotation_90": (90, (0, 0, 0)),
    "rotation_180": (180, (0, 0, 0)),
    "translation": (0, SHIFT),
    "rotation_30_translation": (30, SHIFT),
    "rotation_90_translation": (90, SHIFT),
    "rotation_180_translation": (180, SHIFT),
}
MAX_ROTATION_DEG, MAX_TRANSLATION_M, DISTANCE = 2.0, 0.05, 0.05


def movement(yaw: float, shift, centre: np.ndarray) -> np.ndarray:
    """Rotate about the scan's own centre, then translate."""
    m = np.eye(4)
    m[:3, :3] = Rotation.from_euler("z", yaw, degrees=True).as_matrix()
    m[:3, 3] = centre - m[:3, :3] @ centre + np.asarray(shift, float)
    return m


def pose_error(recovered: np.ndarray, applied: np.ndarray, centre: np.ndarray) -> tuple[float, float]:
    """Rotation (deg) and displacement of the scan centre (m) left after undoing `applied`."""
    left = recovered @ applied
    angle = np.degrees(np.arccos(np.clip((np.trace(left[:3, :3]) - 1) / 2, -1, 1)))
    return float(angle), float(np.linalg.norm(left[:3, :3] @ centre + left[:3, 3] - centre))


def score(scan: np.ndarray, design: np.ndarray, transform: np.ndarray) -> dict:
    moved = scan @ transform[:3, :3].T + transform[:3, 3]
    distance, _ = cKDTree(design).query(moved)
    inside = distance <= DISTANCE
    return {
        "fitness": float(inside.mean()),
        "inlier_rmse_m": float(np.sqrt((distance[inside] ** 2).mean())) if inside.any() else None,
    }


def worker(method: str, design: str, scan: str, out: str, dana: str) -> None:
    """Run one method in this process and save the transformation it returned."""
    with contextlib.redirect_stdout(io.StringIO()):
        started = time.perf_counter()
        if method == "dana":
            sys.path.insert(0, dana)
            import features, icp, ransac  # noqa: E401
            source, target = o3d.io.read_point_cloud(scan), o3d.io.read_point_cloud(design)
            s, sf = features.prepare_point_cloud(source)
            t, tf = features.prepare_point_cloud(target)
            first = ransac.run_ransac(s, t, sf, tf)
            transform = np.asarray(icp.run_icp(source, target, first.transformation).transformation)
        else:
            sys.path.insert(0, str(ROOT / "backend"))
            from app.services import registration
            with tempfile.TemporaryDirectory() as folder:
                transform = np.asarray(
                    registration.run(Path(design), Path(scan), Path(folder), method=method)["transformation"])
        seconds = time.perf_counter() - started
    Path(out).write_text(json.dumps({"transformation": transform.tolist(), "seconds": seconds}))


def extract_dana(folder: Path) -> str | None:
    for ref in ("origin/dana-branch", "dana-branch"):
        done = subprocess.run(["git", "archive", ref, "registration"], cwd=ROOT, capture_output=True)
        if done.returncode == 0:
            with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
                archive.extractall(folder, filter="data")
            return str(folder / "registration")
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", type=Path)
    ap.add_argument("--scan", type=Path)
    ap.add_argument("--name", default="controlled")
    ap.add_argument("--methods", nargs="+", default=list(METHODS), choices=METHODS)
    ap.add_argument("--cases", nargs="+", default=None, choices=list(CASES))
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--worker", nargs=5, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.worker:
        return worker(*args.worker)

    real = args.design is not None
    if real and args.scan is None:
        ap.error("--design and --scan go together")
    samples = ROOT / "sample-data" / "synthetic"
    design_path, scan_path = (args.design, args.scan) if real else (samples / "design.ply", samples / "as_built.ply")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name)
        dana = extract_dana(folder) if "dana" in args.methods else None
        design_file = folder / "design.ply"
        # One preprocessing for every method: the app's own first stage at its defaults.
        sys.path.insert(0, str(ROOT / "backend"))
        from app.schemas.models import PreprocessingRequest
        from app.services import preprocessing
        options = PreprocessingRequest()
        with contextlib.redirect_stdout(io.StringIO()):
            report = preprocessing.run(design_path.resolve(), scan_path.resolve(), folder / "pre", voxel_size=options.voxelSize,
                                       nb_neighbors=options.nbNeighbors, std_ratio=options.stdRatio)
        design = o3d.io.read_point_cloud(report["datasets"]["design"]["output_file"])
        scan = o3d.io.read_point_cloud(report["datasets"]["as_built"]["output_file"])
        o3d.io.write_point_cloud(str(design_file), design)
        d_pts, s_pts = np.asarray(design.points), np.asarray(scan.points)
        centre = s_pts.mean(0)
        print(f"{args.name}: design {len(d_pts)} points, scan {len(s_pts)} points", flush=True)

        def one(job: tuple[str, str]) -> dict:
            case, method = job
            yaw, shift = CASES[case]
            applied = movement(yaw, shift, centre)
            moved = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(s_pts @ applied[:3, :3].T + applied[:3, 3]))
            stem = folder / f"{case}_{method}"
            o3d.io.write_point_cloud(f"{stem}.ply", moved)
            row = {"data": args.name, "case": case, "method": method, "applied_yaw_deg": yaw,
                   "applied_translation_m": list(shift), "applied_transformation": applied.tolist()}
            env = {**os.environ, "OMP_NUM_THREADS": str(max(1, (os.cpu_count() or 4) // (2 * args.jobs)))}
            try:
                done = subprocess.run(
                    [sys.executable, __file__, "--worker", method, str(design_file), f"{stem}.ply", f"{stem}.json", dana or "-"],
                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=args.timeout)
            except subprocess.TimeoutExpired:
                return {**row, "status": f"no result in {args.timeout:.0f} s"}
            if done.returncode:
                return {**row, "status": "failed: " + (done.stderr.strip().splitlines() or ["?"])[-1][:200]}
            answer = json.loads(Path(f"{stem}.json").read_text())
            recovered = np.asarray(answer["transformation"])
            final = recovered @ applied
            row |= {"status": "completed", "seconds": round(answer["seconds"], 1), "recovered_transformation": recovered.tolist(),
                    **score(s_pts, d_pts, final), "final_transformation": final.tolist(),
                    "final_yaw_deg": round(float(np.degrees(np.arctan2(final[1, 0], final[0, 0]))), 2),
                    "final_centre_m": (final[:3, :3] @ centre + final[:3, 3]).round(3).tolist()}
            if not real:
                rotation, translation = pose_error(recovered, applied, centre)
                row |= {"rotation_error_deg": rotation, "translation_error_m": translation,
                        "correct": rotation <= MAX_ROTATION_DEG and translation <= MAX_TRANSLATION_M}
            return row

        jobs = [(c, m) for m in args.methods for c in (args.cases or CASES)]
        rows = []
        with ThreadPoolExecutor(args.jobs) as pool:
            for row in pool.map(one, jobs):
                rows.append(row)
                shown = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items() if "transformation" not in k and not k.startswith("applied")}
                print(shown, flush=True)
                RESULTS.mkdir(exist_ok=True)
                target = RESULTS / f"registration_{args.name}"
                target.with_suffix(".json").write_text(json.dumps(rows, indent=1))
                fields = ["data", "case", "method", "status", "correct", "rotation_error_deg", "translation_error_m",
                          "fitness", "inlier_rmse_m", "seconds", "final_yaw_deg", "final_centre_m"]
                with open(target.with_suffix(".csv"), "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)


if __name__ == "__main__":
    main()
