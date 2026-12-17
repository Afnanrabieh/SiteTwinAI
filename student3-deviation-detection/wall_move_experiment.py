"""
Whole-wall experiment: take ONE big wall of the design, move it 20 cm into the room, and check that stage 3
finds it, measures the size of the move, and does not report other things as a moved wall.

Output (in --out): wall_move_20cm.html (interactive, Hebrew+English label), wall_move_20cm.png (for slides),
                   wall_move_results.json
"""
import argparse, json, os
import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree
import stage3_deviation as s3
import threshold_experiment as ex

SHIFT = 0.20


def find_walls(d_pts, d_nrm, tree, shift=SHIFT, max_planes=8):
    """Large vertical planes of the design. Score = size x how much of it can move inward without hitting other design."""
    remaining = np.flatnonzero(np.abs(d_nrm[:, 2]) < 0.3)
    planes = []
    for _ in range(max_planes):
        if len(remaining) < 5000:
            break
        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(d_pts[remaining]))
        model, inl = pc.segment_plane(0.02, 3, 3000)
        inl = np.asarray(inl)
        idx = remaining[inl]
        n = np.array(model[:3]) / np.linalg.norm(model[:3])
        if abs(n[2]) < 0.1 and len(idx) >= 5000:
            if np.dot(d_pts.mean(0) - d_pts[idx].mean(0), n) < 0:
                n = -n                                           # pointing into the room
            free = float((tree.query(d_pts[idx] + shift * n)[0] >= 0.85 * shift).mean())
            planes.append(dict(idx=idx, n=n, free=free, score=len(idx) * free,
                               centroid=d_pts[idx].mean(0), area_m2=len(idx) * 0.02 ** 2))
        remaining = np.delete(remaining, inl)
    return planes


def run_once(d_pts, d_nrm, tree, wall, seed):
    rng = np.random.default_rng(seed)
    base, pid0 = d_pts.copy(), -np.ones(len(d_pts), int)
    base[wall["idx"]] += SHIFT * wall["n"]                         # the whole wall moves 20 cm into the room
    pid0[wall["idx"]] = 0
    keep_away = d_pts[wall["idx"]][::200]
    pts, pid = ex.finish_scan(d_pts, d_nrm, tree, rng, base, pid0, keep_away)
    dist, signed, idx = s3.measure(d_pts, d_nrm, pts)
    regs = s3.structural_regions(pts, dist, signed, idx, d_pts, d_nrm, 0.05)
    wall_regs = [r for r in regs if (pid[r["_point_idx"]] == 0).mean() >= 0.5]
    other = [r for r in regs if r not in wall_regs]
    flagged = np.zeros(len(pts), bool)
    for r in wall_regs:
        flagged[r["_point_idx"]] = True
    on_wall = pid == 0
    wall_pts_idx = np.concatenate([r["_point_idx"] for r in wall_regs]) if wall_regs else np.array([], int)
    res = dict(seed=seed, wall_points_in_scan=int(on_wall.sum()), wall_points_found_pct=float(flagged[on_wall].mean() * 100),
               regions_on_wall=len(wall_regs), false_regions=len(other),
               measured_median_cm=float(np.median(np.abs(signed[wall_pts_idx])) * 100) if len(wall_pts_idx) else None,
               measured_mean_cm=float(np.mean(np.abs(signed[wall_pts_idx])) * 100) if len(wall_pts_idx) else None,
               description=wall_regs[0]["description"] if wall_regs else None)
    return res, (pts, pid, dist, signed, wall_regs, other)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, default=5)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    d_pts, d_nrm = s3.load_design(args.design)
    tree = cKDTree(d_pts)
    walls = find_walls(d_pts, d_nrm, tree)
    wall = max(walls, key=lambda w: w["score"])
    print(f"chosen wall: {len(wall['idx'])} points (~{wall['area_m2']:.0f} m2), centre {wall['centroid'].round(2)}, "
          f"normal {wall['n'].round(2)}, free space {wall['free']:.0%}")

    results, first = [], None
    for seed in range(args.seeds):
        res, data = run_once(d_pts, d_nrm, tree, wall, seed)
        results.append(res)
        first = first or data
        print(res)
    med = [r["measured_median_cm"] for r in results if r["measured_median_cm"] is not None]
    summary = dict(true_shift_cm=SHIFT * 100, wall_area_m2=round(wall["area_m2"], 1),
                   runs=len(results), found_pct_mean=float(np.mean([r["wall_points_found_pct"] for r in results])),
                   measured_cm_mean=float(np.mean(med)) if med else None,
                   measured_cm_min=float(np.min(med)) if med else None, measured_cm_max=float(np.max(med)) if med else None,
                   false_regions_mean=float(np.mean([r["false_regions"] for r in results])))
    print(json.dumps(summary, indent=2))
    with open(os.path.join(args.out, "wall_move_results.json"), "w", encoding="utf-8") as f:
        json.dump(dict(summary=summary, runs=results), f, indent=2, ensure_ascii=False)

    pts, pid, dist, signed, wall_regs, other = first
    label_he = f"קיר שהוזז {int(SHIFT*100)} ס״מ (נמדד כ-{results[0]['measured_median_cm']:.0f} ס״מ)"
    label_en = f"Wall moved ~{int(SHIFT*100)} cm (measured ~{results[0]['measured_median_cm']:.0f} cm)"
    colors = np.full(len(pts), 0, int)                       # 0 matches design, 1 moved wall, 2 other deviation, 3 object
    colors[dist > 0.30] = 3
    for r in other:
        colors[r["_point_idx"]] = 2
    for r in wall_regs:
        colors[r["_point_idx"]] = 1
    palette = {0: ("#9bb7d4", "Matches the design"), 1: ("#d62728", "Moved wall (detected)"),
               2: ("#ff9f1c", "Other deviation"), 3: ("#2ca02c", "Furniture / not in design")}
    rng = np.random.default_rng(1)
    cen = np.vstack([r["centroid"] for r in wall_regs]).mean(0)
    cen = cen + wall["n"] * 0.0

    import plotly.graph_objects as go
    fig = go.Figure()
    dsel = rng.choice(len(d_pts), min(30000, len(d_pts)), replace=False)
    fig.add_trace(go.Scatter3d(x=d_pts[dsel, 0], y=d_pts[dsel, 1], z=d_pts[dsel, 2], mode="markers",
                               marker=dict(size=1, color="lightgray", opacity=0.2), name="Design"))
    for k in (0, 3, 2, 1):
        sel = np.flatnonzero(colors == k)
        if len(sel) == 0:
            continue
        sel = rng.choice(sel, min(len(sel), 60000 if k == 0 else 80000), replace=False)
        fig.add_trace(go.Scatter3d(x=pts[sel, 0], y=pts[sel, 1], z=pts[sel, 2], mode="markers",
                                   marker=dict(size=2 if k != 1 else 3, color=palette[k][0], opacity=0.5 if k == 0 else 0.95),
                                   name=palette[k][1]))
    fig.add_trace(go.Scatter3d(x=[cen[0]], y=[cen[1]], z=[cen[2] + 0.9], mode="text", text=[label_he + "<br>" + label_en],
                               textfont=dict(size=16, color="#b01010"), name="Label"))
    fig.update_scenes(aspectmode="data", xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)")
    fig.update_layout(title="SiteTwin AI - whole wall moved 20 cm (controlled experiment)", template="plotly_white",
                      height=720, legend=dict(x=0.01, y=0.9, bgcolor="rgba(255,255,255,0.85)"))
    fig.write_html(os.path.join(args.out, "wall_move_20cm.html"), include_plotlyjs=True)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig2 = plt.figure(figsize=(14, 6))
    ax = fig2.add_subplot(1, 2, 1, projection="3d")
    sub = rng.choice(len(pts), min(90000, len(pts)), replace=False)
    for k in (0, 3, 2, 1):
        m = sub[colors[sub] == k]
        ax.scatter(pts[m, 0], pts[m, 1], pts[m, 2], s=0.4 if k != 1 else 1.2, c=palette[k][0], alpha=0.35 if k == 0 else 0.9,
                   label=palette[k][1], depthshade=False)
    ax.set_box_aspect(np.ptp(pts, axis=0)); ax.view_init(elev=22, azim=-60)
    ax.set_title("3D view"); ax.legend(loc="upper left", markerscale=8, fontsize=8)
    ax2 = fig2.add_subplot(1, 2, 2)
    ax2.scatter(d_pts[:, 0], d_pts[:, 1], s=0.2, c="lightgray")
    for k in (0, 3, 2, 1):
        m = sub[colors[sub] == k]
        ax2.scatter(pts[m, 0], pts[m, 1], s=0.5 if k != 1 else 1.5, c=palette[k][0], alpha=0.4 if k == 0 else 0.9)
    ax2.annotate(label_en, xy=(cen[0], cen[1]), xytext=(cen[0] + 1.2 * wall["n"][0] + 0.5, cen[1] + 1.2 * wall["n"][1] + 0.5),
                 fontsize=12, color="#b01010", arrowprops=dict(arrowstyle="->", color="#b01010", lw=2))
    ax2.set_aspect("equal"); ax2.set_title("Top view"); ax2.set_xlabel("X (m)"); ax2.set_ylabel("Y (m)")
    plt.suptitle("SiteTwin AI - controlled experiment: one whole wall moved 20 cm", fontsize=14)
    plt.tight_layout(); plt.savefig(os.path.join(args.out, "wall_move_20cm.png"), dpi=110)


if __name__ == "__main__":
    main()
    