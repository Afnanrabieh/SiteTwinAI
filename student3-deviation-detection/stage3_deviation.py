"""
SiteTwin AI - Stage 3: Deviation Detection
Input : design model (.ply) + as-built scan ALREADY ALIGNED to the design (aligned_source.ply)
Output: deviation_report.json, deviation_clusters.csv, deviation_heatmap.ply, deviation_heatmap.html

Method
  1. crop the scan to the design bounding box (+margin) so other rooms are ignored
  2. KD-tree: nearest design point for every scan point -> distance
  3. sign the distance with the design normal (oriented toward the room centre):
       + = scan is INSIDE the room relative to the design surface (extra material / furniture)
       - = scan is BEHIND the design surface (recess / missing material)
  4. |distance| > threshold  -> deviating point;  DBSCAN groups them into regions
  5. reverse direction: design points with no scan point nearby -> "not observed" regions
     (could be missing construction OR just occlusion, so they are reported separately)
"""
import argparse, csv, json, os
import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree


def colormap(values, vmax):
    """0 -> blue, 0.5 -> green/yellow, 1 -> red (by |deviation| / vmax)."""
    t = np.clip(values / vmax, 0, 1)
    r = np.clip(2 * t - 0.2, 0, 1)
    g = np.clip(1.5 - np.abs(2 * t - 1) * 1.5, 0, 1)
    b = np.clip(1 - 2 * t, 0, 1)
    return np.c_[r, g, b]


def cluster(points, eps, min_points):
    if len(points) == 0:
        return np.array([], dtype=int)
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    return np.asarray(pc.cluster_dbscan(eps=eps, min_points=min_points))


def severity(max_abs, minor, major):
    return "minor" if max_abs < minor else ("moderate" if max_abs < major else "major")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True)
    ap.add_argument("--aligned", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--threshold", type=float, default=0.05, help="deviation tolerance (m)")
    ap.add_argument("--missing-distance", type=float, default=0.15, help="design point is 'not observed' beyond this (m)")
    ap.add_argument("--voxel", type=float, default=0.02, help="analysis voxel size (m)")
    ap.add_argument("--eps", type=float, default=0.10, help="DBSCAN radius (m)")
    ap.add_argument("--min-points", type=int, default=30)
    ap.add_argument("--min-region-points", type=int, default=150, help="drop regions smaller than this")
    ap.add_argument("--margin", type=float, default=0.2)
    ap.add_argument("--object-distance", type=float, default=0.30,
                    help="scan points farther than this from any design surface are treated as objects (furniture), not structural deviations")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    design = o3d.io.read_point_cloud(args.design)
    scan = o3d.io.read_point_cloud(args.aligned).voxel_down_sample(args.voxel)
    design = design.voxel_down_sample(args.voxel)
    design.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.15, max_nn=30))
    d_pts, d_nrm = np.asarray(design.points), np.asarray(design.normals)

    # orient design normals toward the room centre
    centre = d_pts.mean(0)
    flip = ((centre - d_pts) * d_nrm).sum(1) < 0
    d_nrm[flip] *= -1

    # 1. crop scan to the design box
    lo, hi = d_pts.min(0) - args.margin, d_pts.max(0) + args.margin
    s_pts = np.asarray(scan.points)
    inside = ((s_pts >= lo) & (s_pts <= hi)).all(1)
    s_pts = s_pts[inside]

    # 2-3. signed distance scan -> design
    dist, idx = cKDTree(d_pts).query(s_pts)
    signed = ((s_pts - d_pts[idx]) * d_nrm[idx]).sum(1)
    signed = np.sign(signed) * dist
    dev_mask = (dist > args.threshold) & (dist <= args.object_distance)   # structural deviations
    obj_mask = dist > args.object_distance                                  # furniture / clutter not in the design

    # 4. cluster deviating scan points
    labels = cluster(s_pts[dev_mask], args.eps, args.min_points)
    regions = []
    dev_pts, dev_signed = s_pts[dev_mask], signed[dev_mask]
    for lab in sorted(set(labels) - {-1}):
        m = labels == lab
        if m.sum() < args.min_region_points:
            continue
        p, sd = dev_pts[m], dev_signed[m]
        regions.append(dict(
            type="extra_or_displaced" if np.median(sd) > 0 else "recessed_or_missing_material",
            points=int(m.sum()), centroid=p.mean(0).round(3).tolist(),
            size_xyz_m=(p.max(0) - p.min(0)).round(3).tolist(),
            mean_deviation_m=float(sd.mean()), max_abs_deviation_m=float(np.abs(sd).max()),
            severity=severity(np.abs(sd).max(), 0.10, 0.25)))

    # objects that exist in the scan but not in the design (furniture, equipment)
    olabels = cluster(s_pts[obj_mask], 0.2, 100)
    obj_pts = s_pts[obj_mask]
    for lab in sorted(set(olabels) - {-1}):
        m = olabels == lab
        if m.sum() < 500:
            continue
        p = obj_pts[m]
        regions.append(dict(
            type="object_not_in_design", points=int(m.sum()), centroid=p.mean(0).round(3).tolist(),
            size_xyz_m=(p.max(0) - p.min(0)).round(3).tolist(),
            mean_deviation_m=float(dist[obj_mask][m].mean()),
            max_abs_deviation_m=float(dist[obj_mask][m].max()), severity="object"))

    # 5. design points not observed by the scan (only inside the area the scan actually covers)
    d_to_scan, _ = cKDTree(s_pts).query(d_pts)
    slo, shi = s_pts.min(0) + 0.1, s_pts.max(0) - 0.1
    core = ((d_pts >= slo) & (d_pts <= shi)).all(1)
    miss_mask = core & (d_to_scan > args.missing_distance)
    mlabels = cluster(d_pts[miss_mask], args.eps * 2, args.min_points)
    for lab in sorted(set(mlabels) - {-1}):
        m = mlabels == lab
        if m.sum() < args.min_region_points // 3:
            continue
        p = d_pts[miss_mask][m]
        regions.append(dict(
            type="not_observed_in_scan", points=int(m.sum()), centroid=p.mean(0).round(3).tolist(),
            size_xyz_m=(p.max(0) - p.min(0)).round(3).tolist(),
            mean_deviation_m=float(d_to_scan[miss_mask][m].mean()),
            max_abs_deviation_m=float(d_to_scan[miss_mask][m].max()), severity="check_occlusion"))

    regions.sort(key=lambda r: -r["points"])
    for i, r in enumerate(regions, 1):
        r["id"] = i

    # outputs
    summary = dict(
        scan_points_analyzed=int(len(s_pts)), design_points=int(len(d_pts)),
        threshold_m=args.threshold,
        within_tolerance_pct=float((~dev_mask).mean() * 100),
        mean_abs_deviation_m=float(dist.mean()), median_abs_deviation_m=float(np.median(dist)),
        p95_abs_deviation_m=float(np.percentile(dist, 95)),
        deviating_regions=len([r for r in regions if r["type"] in ("extra_or_displaced", "recessed_or_missing_material")]),
        not_observed_regions=len([r for r in regions if r["type"] == "not_observed_in_scan"]),
        scan_points_object_pct=float(obj_mask.mean() * 100),
        object_regions=len([r for r in regions if r["type"] == "object_not_in_design"]),
        design_points_in_scanned_area=int(core.sum()),
        design_points_not_observed_pct=float(miss_mask.sum() / max(core.sum(), 1) * 100))
    with open(os.path.join(args.out, "deviation_report.json"), "w") as f:
        json.dump(dict(summary=summary, regions=regions), f, indent=2)
    with open(os.path.join(args.out, "deviation_clusters.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "type", "severity", "points", "cx", "cy", "cz", "size_x", "size_y", "size_z",
                    "mean_dev_m", "max_abs_dev_m"])
        for r in regions:
            w.writerow([r["id"], r["type"], r["severity"], r["points"], *r["centroid"], *r["size_xyz_m"],
                        round(r["mean_deviation_m"], 4), round(r["max_abs_deviation_m"], 4)])

    vmax = 0.30
    heat = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(s_pts))
    heat.colors = o3d.utility.Vector3dVector(colormap(np.abs(signed), vmax))
    o3d.io.write_point_cloud(os.path.join(args.out, "deviation_heatmap.ply"), heat)

    import plotly.graph_objects as go
    rng = np.random.default_rng(0)
    sel = rng.choice(len(s_pts), min(120000, len(s_pts)), replace=False)
    fig = go.Figure()
    dsel = rng.choice(len(d_pts), min(40000, len(d_pts)), replace=False)
    fig.add_trace(go.Scatter3d(x=d_pts[dsel, 0], y=d_pts[dsel, 1], z=d_pts[dsel, 2], mode="markers",
                               marker=dict(size=1, color="lightgray", opacity=0.25), name="Design"))
    fig.add_trace(go.Scatter3d(x=s_pts[sel, 0], y=s_pts[sel, 1], z=s_pts[sel, 2], mode="markers",
                               marker=dict(size=2, color=np.abs(signed[sel]), colorscale="Turbo", cmin=0, cmax=vmax,
                                           colorbar=dict(title="|deviation| (m)")), name="As-built deviation"))
    top = regions[:15]
    fig.add_trace(go.Scatter3d(x=[r["centroid"][0] for r in top], y=[r["centroid"][1] for r in top],
                               z=[r["centroid"][2] for r in top], mode="text",
                               text=[f"#{r['id']}" for r in top], textfont=dict(size=14, color="black"), name="Regions"))
    fig.update_scenes(aspectmode="data", xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)")
    fig.update_layout(title="SiteTwin AI - Deviation Heatmap", height=700, template="plotly_white")
    fig.write_html(os.path.join(args.out, "deviation_heatmap.html"), include_plotlyjs=True)
    print(json.dumps(summary, indent=2))
    for r in regions[:12]:
        print(r["id"], r["type"], r["severity"], r["points"], r["centroid"], "max", round(r["max_abs_deviation_m"], 3))


if __name__ == "__main__":
    main()
    