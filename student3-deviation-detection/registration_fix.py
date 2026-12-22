"""
Gravity-aware registration for SiteTwin AI (replacement / addition for the FPFH+RANSAC step).

Why: both clouds are Z-up and their walls are almost parallel, but their coordinates are far apart
(~180 m in Z). Feature-based RANSAC fails there (fitness ~3%). Instead:
  1. try the 4 yaw candidates (0/90/180/270 deg, +1 deg wall-angle offset)
  2. for each, find the best translation with an FFT cross-correlation of occupancy grids
  3. refine with multi-scale point-to-plane ICP
  4. score in BOTH directions and warn if the best two candidates are too close
"""
import argparse, json, time
import numpy as np
import open3d as o3d
from scipy.signal import fftconvolve
from scipy.ndimage import binary_dilation
from scipy.spatial import cKDTree

reg = o3d.pipelines.registration


def rot_z(deg):
    a = np.radians(deg)
    m = np.eye(4)
    m[:2, :2] = [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]
    return m


def occupancy(pts, mn, shape, v):
    g = np.floor((pts - mn) / v).astype(int)
    ok = (g >= 0).all(1) & (g < shape).all(1)
    o = np.zeros(shape, bool)
    o[tuple(g[ok].T)] = True
    return o


def prep(cloud, voxel):
    d = cloud.voxel_down_sample(voxel)
    d.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=voxel * 3, max_nn=30))
    return d


def coarse_candidates(design, asbuilt, v=0.1, wall_offset_deg=1.0):
    t_pts = np.asarray(design.voxel_down_sample(v).points)
    s_pts = np.asarray(asbuilt.voxel_down_sample(v).points)
    centroid = s_pts.mean(0)
    dmin = t_pts.min(0) - 0.5
    dshape = np.ceil((t_pts.max(0) + 0.5 - dmin) / v).astype(int) + 1
    D = binary_dilation(occupancy(t_pts, dmin, dshape, v), iterations=1).astype(np.float32)
    out = []
    for k in range(4):
        to_o, back = np.eye(4), np.eye(4)
        to_o[:3, 3], back[:3, 3] = -centroid, centroid
        Mr = back @ rot_z(k * 90 + wall_offset_deg) @ to_o
        q = (Mr[:3, :3] @ s_pts.T).T + Mr[:3, 3]
        amin = q.min(0) - 0.5
        ashape = np.ceil((q.max(0) + 0.5 - amin) / v).astype(int) + 1
        A = occupancy(q, amin, ashape, v).astype(np.float32)
        C = fftconvolve(D, A[::-1, ::-1, ::-1], mode="full")
        n = np.unravel_index(C.argmax(), C.shape)
        shift = np.array(n) - (np.array(A.shape) - 1)
        X = np.eye(4)
        X[:3, 3] = dmin - amin + shift * v
        out.append((k * 90, float(C.max()), X @ Mr))
    return out


def two_way_fitness(asbuilt_pts, design_pts, T, dist=0.05):
    a = (T[:3, :3] @ asbuilt_pts.T).T + T[:3, 3]
    d_a, _ = cKDTree(design_pts).query(a)
    d_d, _ = cKDTree(a).query(design_pts)
    return float((d_a < dist).mean()), float((d_d < dist).mean())


def align(design_path, asbuilt_path, distance=0.05, voxel_coarse=0.1,
          wall_offset_deg=1.0, ambiguous_margin=0.05):
    """Find the transformation that puts the as-built scan onto the design.

    Tries the four yaw candidates, refines each with multi-scale ICP, scores them in both
    directions and returns them all, best first. The command line and the FastAPI service
    both call this, so a run started from the web reports what the script reports.
    """
    t0 = time.time()
    design = o3d.io.read_point_cloud(str(design_path))
    asbuilt = o3d.io.read_point_cloud(str(asbuilt_path))
    if design.is_empty() or asbuilt.is_empty():
        raise ValueError("One of the two clouds is empty.")

    S5, T5 = prep(asbuilt, 0.05), prep(design, 0.05)
    S3, T3 = prep(asbuilt, 0.03), prep(design, 0.03)
    s3_pts, t3_pts = np.asarray(S3.points), np.asarray(T3.points)

    results = []
    for yaw, score, X in coarse_candidates(design, asbuilt, voxel_coarse, wall_offset_deg):
        cur = X
        for s_, t_, thr in ((S5, T5, 0.3), (S5, T5, 0.1), (S3, T3, distance)):
            r = reg.registration_icp(
                s_, t_, thr, cur,
                reg.TransformationEstimationPointToPlane(),
                reg.ICPConvergenceCriteria(1e-7, 1e-7, 60))
            cur = r.transformation
        ev = reg.evaluate_registration(S3, T3, distance, cur)
        src_cov, dsg_cov = two_way_fitness(s3_pts, t3_pts, cur, distance)
        results.append(dict(yaw=yaw, coarse_score=score, transformation=np.asarray(cur),
                            fitness=float(ev.fitness), rmse=float(ev.inlier_rmse),
                            correspondences=int(len(ev.correspondence_set)),
                            asbuilt_matches_design=src_cov,
                            design_covered_by_asbuilt=dsg_cov))
        print(f"yaw {yaw:3d}: fitness={ev.fitness:.3f} rmse={ev.inlier_rmse:.4f} "
              f"design_covered={dsg_cov:.3f}")

    results.sort(key=lambda r: -r["fitness"])
    best, second = results[0], results[1]
    margin = best["fitness"] - second["fitness"]

    # Scored at the same distance and on the same clouds, so this is comparable with the
    # candidates above: it says whether aligning helped at all.
    identity = reg.evaluate_registration(S3, T3, distance, np.eye(4))

    return dict(
        best=best, candidates=results,
        before=dict(fitness=float(identity.fitness), rmse=float(identity.inlier_rmse),
                    correspondences=int(len(identity.correspondence_set))),
        fitness_margin_to_second=margin,
        ambiguous_with_second=bool(margin < ambiguous_margin),
        asbuilt_points=len(asbuilt.points), design_points=len(design.points),
        asbuilt_points_scored=len(s3_pts), design_points_scored=len(t3_pts),
        seconds=time.time() - t0)


def write_outputs(result, asbuilt_path, out):
    """Write the aligned cloud, the transformation and the report. Returns the paths."""
    import os
    os.makedirs(out, exist_ok=True)
    best = result["best"]

    aligned = o3d.io.read_point_cloud(str(asbuilt_path))
    aligned.transform(best["transformation"])
    aligned_path = os.path.join(out, "aligned_source.ply")
    if not o3d.io.write_point_cloud(aligned_path, aligned):
        raise RuntimeError("Could not write the aligned cloud.")

    transformation_path = os.path.join(out, "transformation.npy")
    np.save(transformation_path, best["transformation"])

    report = dict(best_yaw_deg=best["yaw"], ambiguous_with_second=result["ambiguous_with_second"],
                  fitness_margin_to_second=result["fitness_margin_to_second"],
                  before_registration=result["before"],
                  candidates=[{k: (v.tolist() if hasattr(v, "tolist") else v)
                               for k, v in r.items()} for r in result["candidates"]],
                  seconds=result["seconds"])
    report_path = os.path.join(out, "registration_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    return {"aligned": aligned_path, "transformation": transformation_path, "report": report_path}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True)
    ap.add_argument("--asbuilt", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    result = align(args.design, args.asbuilt)
    write_outputs(result, args.asbuilt, args.out)

    best = result["best"]
    print("BEST yaw", best["yaw"], "fitness", round(best["fitness"], 3), "rmse", round(best["rmse"], 4))
    if result["ambiguous_with_second"]:
        print("WARNING: the top two yaw candidates are very close - confirm orientation visually.")


if __name__ == "__main__":
    main()
