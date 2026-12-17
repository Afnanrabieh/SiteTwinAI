"""
Controlled threshold experiment for Stage 3 (the "ground truth" experiment from slide 8).

We take the DESIGN, build a simulated scan from it and inject deviations of KNOWN size:
    walls moved 5, 10, 15, 20 and 25 cm (2 patches of each size)
plus the things a real scan has: sensor noise (1 cm), a small registration error (~0.15 deg + ~1 cm),
25% random dropout, 3 occlusion holes and 2 pieces of furniture.
Then we run stage 3 with thresholds 5 / 10 / 15 / 20 cm and measure:
    Precision = detected regions that really are an injected deviation / all detected regions
    Recall    = injected deviations that were found / all injected deviations
    F1        = harmonic mean of the two (used to pick the best threshold)
    MAE       = mean |measured deviation - true deviation| over the found deviations (cm)
Optionally also sweeps the same thresholds on the REAL aligned scan (--real-aligned).
"""
import argparse, json, os, time
import numpy as np
from scipy.spatial import cKDTree
import stage3_deviation as s3


PATCH_RADIUS = 0.3


def flat_candidates(d_pts, d_nrm, tree):
    """Wall points that sit on a flat patch with enough points (computed once)."""
    out = []
    for i in np.flatnonzero(np.abs(d_nrm[:, 2]) < 0.3)[::6]:
        nb = np.array(tree.query_ball_point(d_pts[i], PATCH_RADIUS))
        a = nb[d_nrm[nb] @ d_nrm[i] > 0.9]
        if len(a) >= 250 and len(a) >= 0.85 * len(nb):
            out.append(i)
    return np.array(out)


def find_patch(d_pts, d_nrm, tree, rng, dm, used_centers, flat, min_sep=1.2, tries=600):
    """A flat wall patch that can be moved by `dm` (toward either side) without landing on another design surface."""
    for i in rng.permutation(flat)[:tries]:
        c, n = d_pts[i], d_nrm[i]
        if any(np.linalg.norm(c - u) < min_sep for u in used_centers):
            continue
        all_nb = np.array(tree.query_ball_point(c, PATCH_RADIUS))
        nb = all_nb[d_nrm[all_nb] @ n > 0.9]
        if len(nb) < 250 or len(nb) < 0.85 * len(all_nb):        # flat enough, enough points
            continue
        for sign in (1, -1):                                      # move toward whichever side is free
            free = tree.query(d_pts[nb] + sign * dm * n)[0] >= 0.85 * dm
            if free.mean() >= 0.85:
                return c, n, nb[free], sign
    return None


def simulate(d_pts, d_nrm, tree, rng, levels, per_level, flat, sigma=0.01, dropout=0.25, repeat=4):
    disp = list(np.repeat(levels, per_level).astype(float))
    rng.shuffle(disp)
    base, patch_id, truth, used = d_pts.copy(), -np.ones(len(d_pts), int), [], []
    for dm in disp:
        found = find_patch(d_pts, d_nrm, tree, rng, dm, used, flat)
        if found is None:
            continue
        c, n, nb, sign = found
        base[nb] += sign * dm * n                                 # the wall patch is moved by dm along its normal
        patch_id[nb] = len(truth)
        truth.append(dict(id=len(truth), displacement_m=float(dm), center=c.tolist()))
        used.append(c)
    pts, pid = finish_scan(d_pts, d_nrm, tree, rng, base, patch_id, used, sigma, dropout, repeat)
    return pts, pid, truth


def finish_scan(d_pts, d_nrm, tree, rng, base, patch_id, centers, sigma=0.01, dropout=0.25, repeat=4):
    """Make the simulated scan look real: density, dropout, occlusion holes, furniture, noise, registration error."""
    base, patch_id = np.repeat(base, repeat, axis=0), np.repeat(patch_id, repeat)   # real scan density
    keep = rng.random(len(base)) > dropout
    for _ in range(3):                                      # occlusion holes away from the patches
        hc = d_pts[rng.integers(len(d_pts))]
        if all(np.linalg.norm(hc - u) > 1.0 for u in centers):
            keep[np.linalg.norm(base - hc, axis=1) < 0.5] = False
    pts, pid = base[keep], patch_id[keep]
    boxes = []
    zmid = (d_pts[:, 2].min() + d_pts[:, 2].max()) / 2
    floor_z = np.median(d_pts[(d_nrm[:, 2] > 0.9) & (d_pts[:, 2] < zmid), 2])   # the actual floor level
    while len(boxes) < 2:                                   # furniture: boxes standing on the floor
        c = d_pts.mean(0) + rng.uniform(-1.5, 1.5, 3) * [1, 1, 0]
        c[2] = floor_z + 0.4
        if tree.query(c + [0, 0, 0.8])[0] > 0.6:
            f = rng.uniform(-0.5, 0.5, (6000, 3)) * [0.6, 0.6, 0.8]
            ax = rng.integers(0, 3, 6000)
            f[np.arange(6000), ax] = np.sign(rng.uniform(-1, 1, 6000)) * np.array([0.3, 0.3, 0.4])[ax]
            boxes.append(f + c)
    furniture = np.vstack(boxes)
    pts = np.vstack([pts, furniture])
    pid = np.concatenate([pid, -2 * np.ones(len(furniture), int)])
    pts = pts + rng.normal(0, sigma, pts.shape)             # sensor noise
    a, centre = np.radians(rng.normal(0, 0.15)), pts.mean(0)   # registration error
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    pts = (pts - centre) @ R.T + centre + rng.normal(0, 0.008, 3)
    return pts, pid


def evaluate(regions, pid, signed, truth):
    flagged = np.zeros(len(pid), bool)
    tp = fp = 0
    for r in regions:
        pi = r["_point_idx"]
        flagged[pi] = True
        if (pid[pi] >= 0).mean() >= 0.5:
            tp += 1
        else:
            fp += 1
    found, errs, per = 0, [], []
    for t in truth:
        m = pid == t["id"]
        ok = bool(m.any() and flagged[m].mean() >= 0.5)
        if ok:
            found += 1
            errs.append(abs(np.abs(signed[m & flagged]).mean() - t["displacement_m"]))
        per.append((t["displacement_m"], ok))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = found / len(truth)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return dict(tp=tp, fp=fp, found=found, total=len(truth), errs=[float(e) for e in errs], false_regions=fp, per_patch=per)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--real-aligned", default=None, help="aligned_source.ply, to sweep the same thresholds on real data")
    ap.add_argument("--thresholds", default="0.05,0.10,0.15,0.20")
    ap.add_argument("--seeds", type=int, default=8)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    thresholds = [float(x) for x in args.thresholds.split(",")]
    levels, per_level = [0.05, 0.10, 0.15, 0.20, 0.25], 2

    t0 = time.time()
    d_pts, d_nrm = s3.load_design(args.design)
    tree = cKDTree(d_pts)
    flat = flat_candidates(d_pts, d_nrm, tree)
    print('flat wall candidates:', len(flat), f'({time.time()-t0:.0f}s)', flush=True)
    runs = {t: [] for t in thresholds}
    for seed in range(args.seeds):
        rng = np.random.default_rng(seed)
        pts, pid, truth = simulate(d_pts, d_nrm, tree, rng, levels, per_level, flat)
        dist, signed, idx = s3.measure(d_pts, d_nrm, pts)
        for t in thresholds:
            regs = s3.structural_regions(pts, dist, signed, idx, d_pts, d_nrm, t)
            runs[t].append(evaluate(regs, pid, signed, truth))
        print(f"seed {seed}: {len(truth)} injected patches  ({time.time()-t0:.0f}s)", flush=True)

    rows = []
    for t in thresholds:
        rs = runs[t]
        tp, fp = sum(r["tp"] for r in rs), sum(r["fp"] for r in rs)
        found, total = sum(r["found"] for r in rs), sum(r["total"] for r in rs)
        errs = [e for r in rs for e in r["errs"]]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = found / total
        row = dict(threshold_cm=round(t * 100), precision=precision, recall=recall,
                   f1=(2 * precision * recall / (precision + recall) if precision + recall else 0.0),
                   mae_cm=float(np.mean(errs) * 100) if errs else None,
                   false_regions_per_run=fp / len(rs), injected_patches=total)
        for lv in levels:
            hits = [ok for r in rs for d, ok in r["per_patch"] if abs(d - lv) < 1e-9]
            row[f"recall_{round(lv*100)}cm"] = float(np.mean(hits)) if hits else None
        rows.append(row)
    best = max(rows, key=lambda r: (round(r["f1"], 4), -(r["mae_cm"] if r["mae_cm"] is not None else 99)))
    print("\nthreshold  precision  recall  F1     MAE(cm)  false regions/run")
    for r in rows:
        print(f"{r['threshold_cm']:>6} cm   {r['precision']:.2f}      {r['recall']:.2f}    {r['f1']:.2f}   "
              f"{(r['mae_cm'] if r['mae_cm'] is not None else float('nan')):.2f}     {r['false_regions_per_run']:.1f}")
    print("BEST by F1:", best["threshold_cm"], "cm")

    real = []
    if args.real_aligned:
        s_pts = s3.crop_scan(args.real_aligned, d_pts)
        dist, signed, idx = s3.measure(d_pts, d_nrm, s_pts)
        for t in thresholds:
            regs = s3.structural_regions(s_pts, dist, signed, idx, d_pts, d_nrm, t)
            real.append(dict(threshold_cm=round(t * 100), within_tolerance_pct=float((dist <= t).mean() * 100),
                             structural_deviation_pct=float(((dist > t) & (dist <= 0.30)).mean() * 100),
                             structural_regions=len(regs),
                             largest_region_points=max([r["points"] for r in regs], default=0)))
        print("\nREAL data:")
        for r in real:
            print(r)

    import csv
    with open(os.path.join(args.out, "threshold_comparison.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    with open(os.path.join(args.out, "threshold_experiment.json"), "w", encoding="utf-8") as f:
        json.dump(dict(seeds=args.seeds, injected_levels_cm=[round(l * 100) for l in levels], patches_per_level=per_level,
                       simulated=dict(noise_cm=1.0, registration_error="~0.15 deg + ~1 cm", dropout=0.25,
                                      holes=3, furniture_boxes=2),
                       results=rows, best_threshold_cm=best["threshold_cm"], real_data_sweep=real), f, indent=2)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    x = np.arange(len(rows)); w = 0.25
    ax[0].bar(x - w, [r["precision"] for r in rows], w, label="Precision")
    ax[0].bar(x, [r["recall"] for r in rows], w, label="Recall")
    ax[0].bar(x + w, [r["f1"] for r in rows], w, label="F1")
    ax[0].set_xticks(x); ax[0].set_xticklabels([f"{r['threshold_cm']} cm" for r in rows])
    ax[0].set_ylim(0, 1.05); ax[0].set_title("Metrics by threshold"); ax[0].legend()
    for r in rows:
        ax[1].plot([round(l * 100) for l in levels], [r[f"recall_{round(l*100)}cm"] for l in levels], marker="o",
                   label=f"threshold {r['threshold_cm']} cm")
    ax[1].set_xlabel("true wall displacement (cm)"); ax[1].set_ylabel("recall"); ax[1].set_ylim(-0.05, 1.05)
    ax[1].set_title("Which displacements are found"); ax[1].legend()
    plt.tight_layout(); plt.savefig(os.path.join(args.out, "threshold_comparison.png"), dpi=110)


if __name__ == "__main__":
    main()
    