"""
SiteTwin AI - Stage 3: Deviation Detection
Input : design model (.ply) + as-built scan ALREADY ALIGNED to the design (aligned_source.ply)
Output: deviation_report.json, deviation_clusters.csv, deviation_heatmap.html,
        deviation_heatmap_cloud.ply (the heatmap's points, coloured, with each point's signed deviation)
        and deviation_heatmap.png (a static 3D view + top view of the same heatmap, for reports)

Method
  1. crop the scan to the design bounding box (+margin) so other rooms are ignored
  2. KD-tree: nearest design point for every scan point -> distance
  3. sign the distance with the design normal (oriented toward the room centre):
       + = scan is INSIDE the room relative to the design surface (extra material / wall moved inward)
       - = scan is BEHIND the design surface (recess / wall moved outward)
  4. threshold < distance <= object_distance -> structural deviation; DBSCAN groups them into regions
  5. distance > object_distance -> object that is not in the design (furniture, equipment)
  6. reverse direction: design points with no scan point nearby -> "not observed" regions
     (could be missing construction OR just occlusion, so they are reported separately)
Every region gets a one-line description, e.g. "Wall moved about 20 cm inward into the room".
"""
import argparse, csv, json, os
import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree


# ----------------------------------------------------------------------------- helpers
def cluster(points, eps, min_points):
    if len(points) == 0:
        return np.array([], dtype=int)
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    return np.asarray(pc.cluster_dbscan(eps=eps, min_points=min_points))


def severity(max_abs, minor=0.10, major=0.25):
    return "minor" if max_abs < minor else ("moderate" if max_abs < major else "major")


def load_design(path, voxel=0.02):
    """Design points + normals oriented toward the room centre."""
    cloud = o3d.io.read_point_cloud(path).voxel_down_sample(voxel)
    cloud.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.15, max_nn=30))
    pts, nrm = np.asarray(cloud.points), np.asarray(cloud.normals).copy()
    flip = ((pts.mean(0) - pts) * nrm).sum(1) < 0
    nrm[flip] *= -1
    return pts, nrm


def crop_scan(scan_path, d_pts, voxel=0.02, margin=0.2):
    scan = o3d.io.read_point_cloud(scan_path).voxel_down_sample(voxel)
    s = np.asarray(scan.points)
    lo, hi = d_pts.min(0) - margin, d_pts.max(0) + margin
    return s[((s >= lo) & (s <= hi)).all(1)]


def measure(d_pts, d_nrm, s_pts):
    """Distance from every scan point to the design, plus a sign (+ = toward the room centre)."""
    dist, idx = cKDTree(d_pts).query(s_pts)
    signed = np.sign(((s_pts - d_pts[idx]) * d_nrm[idx]).sum(1)) * dist
    return dist, signed, idx


# ----------------------------------------------------------------------------- descriptions
def describe_structural(p, sd, n_mean, d_pts):
    cm = int(round(np.median(np.abs(sd)) * 100))
    n = n_mean / (np.linalg.norm(n_mean) + 1e-9)
    inward = sd.mean() > 0
    if abs(n[2]) > 0.7:                                   # floor / ceiling
        zmid = (d_pts[:, 2].min() + d_pts[:, 2].max()) / 2
        if p[:, 2].mean() > zmid:
            return f"Ceiling about {cm} cm {'lower' if inward else 'higher'} than the design"
        return f"Floor about {cm} cm {'higher' if inward else 'lower'} than the design"
    return f"Wall moved about {cm} cm {'inward into the room' if inward else 'outward'}"


# ----------------------------------------------------------------------------- region finders
def structural_regions(s_pts, dist, signed, idx, d_pts, d_nrm, threshold,
                       object_distance=0.30, eps=0.10, min_points=30, min_region_points=150,
                       object_fraction=0.30):
    """Deviations of walls / floor / ceiling.
    All points farther than `threshold` are clustered together. A cluster in which at least `object_fraction`
    of the points are farther than `object_distance` is an OBJECT (furniture standing on the floor leaves a
    'skirt' of points within 30 cm of the floor that must not be reported as a floor deviation)."""
    sel_all = np.flatnonzero(dist > threshold)
    labels = cluster(s_pts[sel_all], eps, min_points)
    regions = []
    for lab in sorted(set(labels) - {-1}):
        m = labels == lab
        far = dist[sel_all[m]] > object_distance
        if far.mean() >= object_fraction:
            continue                                   # object cluster -> reported by object_regions()
        pi = sel_all[m][~far]
        if len(pi) < min_region_points:
            continue
        p, sd = s_pts[pi], signed[pi]
        regions.append(dict(
            type="extra_or_displaced" if np.median(sd) > 0 else "recessed_or_missing_material",
            points=int(len(pi)), centroid=p.mean(0).round(3).tolist(),
            size_xyz_m=(p.max(0) - p.min(0)).round(3).tolist(),
            mean_deviation_m=float(sd.mean()), max_abs_deviation_m=float(np.abs(sd).max()),
            severity=severity(np.abs(sd).max()),
            description=describe_structural(p, sd, d_nrm[idx[pi]].mean(0), d_pts),
            _point_idx=pi))
    return regions


def object_regions(s_pts, dist, object_distance=0.30, eps=0.2, min_points=100, min_region_points=500):
    sel = np.flatnonzero(dist > object_distance)
    labels = cluster(s_pts[sel], eps, min_points)
    regions = []
    for lab in sorted(set(labels) - {-1}):
        m = labels == lab
        if m.sum() < min_region_points:
            continue
        p = s_pts[sel[m]]
        size = (p.max(0) - p.min(0)).round(3)
        regions.append(dict(
            type="object_not_in_design", points=int(m.sum()), centroid=p.mean(0).round(3).tolist(),
            size_xyz_m=size.tolist(), mean_deviation_m=float(dist[sel[m]].mean()),
            max_abs_deviation_m=float(dist[sel[m]].max()), severity="object",
            description=(f"Large area of objects not in the design (several connected items), size {size[0]:.1f}×{size[1]:.1f}×{size[2]:.1f} m"
                         if max(size[0], size[1]) > 3 else
                         f"Object not in the design (furniture or equipment), size {size[0]:.1f}×{size[1]:.1f}×{size[2]:.1f} m")))
    return regions


def unobserved_regions(d_pts, s_pts, missing_distance=0.15, eps=0.2, min_points=30, min_region_points=50):
    d_to_scan, _ = cKDTree(s_pts).query(d_pts)
    slo, shi = s_pts.min(0) + 0.1, s_pts.max(0) - 0.1
    core = ((d_pts >= slo) & (d_pts <= shi)).all(1)       # only the area the scan actually covers
    miss = core & (d_to_scan > missing_distance)
    labels = cluster(d_pts[miss], eps, min_points)
    regions = []
    for lab in sorted(set(labels) - {-1}):
        m = labels == lab
        if m.sum() < min_region_points:
            continue
        p = d_pts[miss][m]
        regions.append(dict(
            type="not_observed_in_scan", points=int(m.sum()), centroid=p.mean(0).round(3).tolist(),
            size_xyz_m=(p.max(0) - p.min(0)).round(3).tolist(),
            mean_deviation_m=float(d_to_scan[miss][m].mean()),
            max_abs_deviation_m=float(d_to_scan[miss][m].max()), severity="check_occlusion",
            description="Part of the design with no scan points (occlusion or missing construction)"))
    return regions, core, miss


# ----------------------------------------------------------------------------- analysis
def analyze(design, aligned, threshold=0.05, object_distance=0.30, missing_distance=0.15,
            voxel=0.02, eps=0.10, min_points=30, min_region_points=150):
    """Run the whole comparison and return the summary, the regions and the raw arrays.

    The command line and the FastAPI service both call this, so a run started from the
    web reports exactly what `python stage3_deviation.py` reports for the same files.
    """
    d_pts, d_nrm = load_design(design, voxel)
    s_pts = crop_scan(aligned, d_pts, voxel)
    if len(s_pts) == 0:
        raise ValueError(
            "No scan points fall inside the design bounding box. The two clouds do not "
            "overlap, which usually means registration has not aligned them."
        )
    if len(d_pts) == 0:
        raise ValueError("The design cloud is empty after downsampling.")
    dist, signed, idx = measure(d_pts, d_nrm, s_pts)

    regions = structural_regions(s_pts, dist, signed, idx, d_pts, d_nrm, threshold,
                                 object_distance, eps, min_points, min_region_points)
    objs = object_regions(s_pts, dist, object_distance)
    miss_regions, core, miss = unobserved_regions(d_pts, s_pts, missing_distance)
    n_struct = len(regions)
    regions = sorted(regions + objs + miss_regions, key=lambda r: -r["points"])
    for i, r in enumerate(regions, 1):
        r["id"] = i

    within = dist <= threshold
    obj = dist > object_distance
    summary = dict(
        scan_points_analyzed=int(len(s_pts)), design_points=int(len(d_pts)), threshold_m=threshold,
        within_tolerance_pct=float(within.mean() * 100),                 # distance <= threshold
        structural_deviation_pct=float((~within & ~obj).mean() * 100),   # threshold < distance <= object_distance
        scan_points_object_pct=float(obj.mean() * 100),                  # furniture / things not in the design
        mean_abs_deviation_m=float(dist.mean()), median_abs_deviation_m=float(np.median(dist)),
        p95_abs_deviation_m=float(np.percentile(dist, 95)),
        deviating_regions=n_struct, object_regions=len(objs), not_observed_regions=len(miss_regions),
        design_points_in_scanned_area=int(core.sum()),
        design_points_not_observed_pct=float(miss.sum() / max(core.sum(), 1) * 100))

    clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in regions]
    return dict(summary=summary, regions=clean,
                design_points=d_pts, scan_points=s_pts, signed=signed)


# ----------------------------------------------------------------------------- outputs
def write_heatmap(result, out, vmax=0.30):
    """Interactive Plotly view of the scan coloured by deviation. Returns the file path."""
    import plotly.graph_objects as go
    d_pts, s_pts, signed, clean = (result["design_points"], result["scan_points"],
                                   result["signed"], result["regions"])
    sel, dsel = heatmap_sample(result)
    fig = go.Figure()
    fig.add_trace(go.Scatter3d(x=d_pts[dsel, 0], y=d_pts[dsel, 1], z=d_pts[dsel, 2], mode="markers",
                               marker=dict(size=1, color="lightgray", opacity=0.25), name="Design (gray)"))
    fig.add_trace(go.Scatter3d(x=s_pts[sel, 0], y=s_pts[sel, 1], z=s_pts[sel, 2], mode="markers",
                               marker=dict(size=2, color=np.abs(signed[sel]), colorscale="Turbo", cmin=0, cmax=vmax,
                                           colorbar=dict(title="|deviation| (m)", x=1.0, len=0.75)),
                               name="As-built, colored by deviation"))
    top = clean[:15]
    fig.add_trace(go.Scatter3d(x=[r["centroid"][0] for r in top], y=[r["centroid"][1] for r in top],
                               z=[r["centroid"][2] for r in top], mode="text",
                               text=[f"#{r['id']}" for r in top], textfont=dict(size=14, color="black"),
                               name="Region IDs", customdata=[r["description"] for r in top]))
    fig.update_scenes(aspectmode="data", xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)")
    fig.update_layout(title="SiteTwin AI - Deviation Heatmap", height=700, template="plotly_white",
                      legend=dict(x=0.01, y=0.9, bgcolor="rgba(255,255,255,0.8)"), margin=dict(t=90, r=120))
    target = os.path.join(out, "deviation_heatmap.html")
    fig.write_html(target, include_plotlyjs=True)
    return target


def heatmap_sample(result):
    """The scan and design points the heatmap draws: the same seeded sample every time,
    so the interactive page, the coloured cloud and the static image show identical points."""
    rng = np.random.default_rng(0)
    sel = rng.choice(len(result["scan_points"]), min(120000, len(result["scan_points"])), replace=False)
    dsel = rng.choice(len(result["design_points"]), min(40000, len(result["design_points"])), replace=False)
    return sel, dsel


def heatmap_colorscale():
    """The heatmap's colour scale as [(position 0..1, '#rrggbb'), ...]: Plotly's "Turbo",
    exactly the stops write_heatmap() hands to Plotly. Position 0 is a deviation of 0 m and
    position 1 is `vmax` and above."""
    from plotly.colors import get_colorscale
    return [(float(t), str(c)) for t, c in get_colorscale("Turbo")]


def heatmap_colors(abs_dev, vmax=0.30):
    """RGB (0-255) for each |deviation|, interpolated linearly between the Turbo stops the way
    Plotly does, with cmin=0 and cmax=vmax as in write_heatmap()."""
    stops = heatmap_colorscale()
    pos = np.array([t for t, _ in stops])
    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c in stops], dtype=float)
    t = np.clip(np.nan_to_num(np.asarray(abs_dev, dtype=float), nan=0.0) / vmax, 0, 1)
    return np.stack([np.interp(t, pos, rgb[:, k]) for k in range(3)], axis=1).round().astype(np.uint8)


def write_heatmap_cloud(result, out, vmax=0.30):
    """The heatmap's scan points as a binary PLY: x, y, z, the heatmap colour, and the signed
    deviation in metres (+ toward the room, - behind the design surface). Returns the path."""
    sel, _ = heatmap_sample(result)
    pts = result["scan_points"][sel].astype("<f4")
    signed = result["signed"][sel].astype("<f4")
    rgb = heatmap_colors(np.abs(signed), vmax)
    vertex = np.empty(len(sel), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
                                         ("red", "u1"), ("green", "u1"), ("blue", "u1"), ("deviation", "<f4")])
    vertex["x"], vertex["y"], vertex["z"] = pts[:, 0], pts[:, 1], pts[:, 2]
    vertex["red"], vertex["green"], vertex["blue"] = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    vertex["deviation"] = signed
    header = ("ply\nformat binary_little_endian 1.0\n"
              f"comment SiteTwin AI deviation heatmap, Turbo 0..{vmax} m on |deviation|\n"
              f"element vertex {len(sel)}\n"
              "property float x\nproperty float y\nproperty float z\n"
              "property uchar red\nproperty uchar green\nproperty uchar blue\n"
              "property float deviation\nend_header\n")
    target = os.path.join(out, "deviation_heatmap_cloud.ply")
    with open(target, "wb") as f:
        f.write(header.encode("ascii"))
        f.write(vertex.tobytes())
    return target


def write_heatmap_image(result, out, vmax=0.30):
    """Static figure of the same heatmap, laid out like wall_move_20cm.png: a 3D view and a top
    view side by side, the design in grey, the scan coloured by |deviation| with a colour bar,
    the tolerance marked on the bar and the largest regions labelled. Returns the path."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    from matplotlib.colors import LinearSegmentedColormap

    d_pts, s_pts, signed, clean = (result["design_points"], result["scan_points"],
                                   result["signed"], result["regions"])
    threshold = result["summary"]["threshold_m"]
    sel, dsel = heatmap_sample(result)
    cmap = LinearSegmentedColormap.from_list("plotly_turbo", heatmap_colorscale())
    p, v = s_pts[sel], np.abs(signed[sel])
    order = np.argsort(v)                                   # larger deviations drawn on top
    p, v = p[order], v[order]

    fig = plt.figure(figsize=(14, 6))
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    dsub = dsel[: min(len(dsel), 20000)]
    ax.scatter(d_pts[dsub, 0], d_pts[dsub, 1], d_pts[dsub, 2], s=0.2, c="lightgray", alpha=0.25, depthshade=False)
    ax.scatter(p[:, 0], p[:, 1], p[:, 2], s=0.5, c=v, cmap=cmap, vmin=0, vmax=vmax, depthshade=False)
    ax.set_box_aspect(np.ptp(s_pts, axis=0) + 1e-6); ax.view_init(elev=22, azim=-60)
    ax.set_title("3D view"); ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)"); ax.set_zlabel("Z (m)")
    ax.zaxis.set_major_locator(matplotlib.ticker.MaxNLocator(3))

    ax2 = fig.add_subplot(1, 2, 2)
    ax2.scatter(d_pts[dsel, 0], d_pts[dsel, 1], s=0.2, c="lightgray")
    sc = ax2.scatter(p[:, 0], p[:, 1], s=0.6, c=v, cmap=cmap, vmin=0, vmax=vmax)
    for r in clean[:15]:
        ax2.annotate(f"#{r['id']}", xy=(r["centroid"][0], r["centroid"][1]), fontsize=9, color="black",
                     ha="center", va="center", bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
    ax2.set_aspect("equal"); ax2.set_title("Top view"); ax2.set_xlabel("X (m)"); ax2.set_ylabel("Y (m)")
    bar = fig.colorbar(sc, ax=[ax, ax2], fraction=0.025, pad=0.02)
    marked = threshold <= vmax
    bar.set_label(f"|deviation| (m); dashed line = tolerance {threshold:g} m" if marked
                  else f"|deviation| (m); tolerance {threshold:g} m is above the scale")
    if marked:
        bar.ax.axhline(threshold, color="white", lw=2.4)
        bar.ax.axhline(threshold, color="black", lw=1, ls="--")
    fig.suptitle("SiteTwin AI - deviation heatmap (as-built coloured by distance to the design)", fontsize=14)
    target = os.path.join(out, "deviation_heatmap.png")
    fig.savefig(target, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return target


def write_outputs(result, out, vmax=0.30, heatmap=True, heatmap_cloud=True, heatmap_image=True):
    """Write the report, the cluster table and the heatmap outputs. Returns the paths written."""
    os.makedirs(out, exist_ok=True)
    summary, clean = result["summary"], result["regions"]

    report_path = os.path.join(out, "deviation_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(dict(summary=summary, regions=clean), f, indent=2, ensure_ascii=False)

    clusters_path = os.path.join(out, "deviation_clusters.csv")
    with open(clusters_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "type", "severity", "points", "cx", "cy", "cz", "size_x", "size_y", "size_z",
                    "mean_dev_m", "max_abs_dev_m", "description"])
        for r in clean:
            w.writerow([r["id"], r["type"], r["severity"], r["points"], *r["centroid"], *r["size_xyz_m"],
                        round(r["mean_deviation_m"], 4), round(r["max_abs_deviation_m"], 4), r["description"]])

    paths = {"report": report_path, "clusters": clusters_path}
    if heatmap:
        paths["heatmap"] = write_heatmap(result, out, vmax)
    if heatmap_cloud:
        paths["heatmap_cloud"] = write_heatmap_cloud(result, out, vmax)
    if heatmap_image:
        paths["heatmap_image"] = write_heatmap_image(result, out, vmax)
    return paths


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True)
    ap.add_argument("--aligned", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--threshold", type=float, default=0.05, help="deviation tolerance (m)")
    ap.add_argument("--object-distance", type=float, default=0.30)
    ap.add_argument("--missing-distance", type=float, default=0.15)
    ap.add_argument("--voxel", type=float, default=0.02)
    ap.add_argument("--eps", type=float, default=0.10)
    ap.add_argument("--min-points", type=int, default=30)
    ap.add_argument("--min-region-points", type=int, default=150)
    ap.add_argument("--vmax", type=float, default=0.30, help="deviation (m) shown as full red in the heatmap")
    args = ap.parse_args()

    result = analyze(args.design, args.aligned, threshold=args.threshold,
                     object_distance=args.object_distance, missing_distance=args.missing_distance,
                     voxel=args.voxel, eps=args.eps, min_points=args.min_points,
                     min_region_points=args.min_region_points)
    write_outputs(result, args.out, vmax=args.vmax)

    print(json.dumps(result["summary"], indent=2))
    for r in result["regions"][:10]:
        print(r["id"], r["severity"], r["points"], r["description"])


if __name__ == "__main__":
    main()
