"""Run the real preprocessing pipeline and open an interactive, self-contained demo."""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import sys
import webbrowser

import numpy as np
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

from sitetwin import Config, DataError, load_cloud, run_pipeline

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'synthetic'
OUTPUT = ROOT / 'outputs' / 'demo'


def make_figure(before, after):
    fig = make_subplots(rows=1, cols=2, specs=[[{'type': 'scene'}, {'type': 'scene'}]],
                        horizontal_spacing=0.015)
    for index, (cloud, color) in enumerate(((before, '#6c85a3'), (after, '#12b8a6')), 1):
        points = np.asarray(cloud.points)
        fig.add_trace(go.Scatter3d(x=points[:, 0], y=points[:, 1], z=points[:, 2],
                                  mode='markers', marker={'size': 2, 'color': color, 'opacity': 0.8},
                                  hovertemplate='x %{x:.2f} m<br>y %{y:.2f} m<br>z %{z:.2f} m<extra></extra>'),
                      row=1, col=index)
    # Identical limits and camera give a fair visual starting point, even when
    # the outlier filter removes extreme points. Controls remain independent.
    both = np.vstack((np.asarray(before.points), np.asarray(after.points)))
    minimum, maximum = both.min(axis=0), both.max(axis=0)
    span = max(float(np.max(maximum - minimum)), 0.01)
    center = (minimum + maximum) / 2
    limits = [[float(c-span*0.55), float(c+span*0.55)] for c in center]
    axis = lambda i, name: {'title': f'{name} (m)', 'range': limits[i], 'backgroundcolor': '#f2f6fa',
                             'gridcolor': '#d8e3ed', 'zerolinecolor': '#c8d6e3', 'showbackground': True}
    scene = {'xaxis': axis(0, 'x'), 'yaxis': axis(1, 'y'), 'zaxis': axis(2, 'z'),
             'aspectmode': 'cube', 'camera': {'eye': {'x': 1.45, 'y': -1.65, 'z': 1.05}}}
    fig.update_layout(scene=scene, scene2=scene, paper_bgcolor='rgba(0,0,0,0)',
                      margin={'l': 0, 'r': 0, 't': 0, 'b': 0}, height=490, showlegend=False,
                      font={'family': 'Arial, sans-serif', 'color': '#334b63'})
    return fig


def make_page(report, clouds):
    cards = []
    for role, title, description in (
        ('as_built', 'Simulated as-built scan', 'Synthetic noise and isolated outliers'),
        ('design', 'Clean design reference', 'Synthetic room surface samples'),
    ):
        entry = report['datasets'][role]
        before, after = clouds[role]
        n0, n1 = entry['original_points'], entry['final_points']
        reduction = 100 * (n0 - n1) / n0
        # Sum only this dataset's measured pipeline stages, not plotting or the other cloud.
        elapsed = sum(entry['timings_seconds'].values())
        fig = make_figure(before, after)
        plot = fig.to_html(full_html=False, include_plotlyjs=False,
                           config={'displaylogo': False, 'responsive': True, 'scrollZoom': True})
        cards.append(f'''<section class="card"><div class="section-head"><div><span class="eyebrow">{html.escape(description)}</span>
          <h2>{html.escape(title)}</h2></div><span class="unit">COORDINATES IN METRES</span></div>
          <div class="stats"><div><span>Original points</span><strong>{n0:,}</strong></div>
          <div><span>Processed points</span><strong>{n1:,}</strong></div>
          <div><span>Total reduction</span><strong>{reduction:.2f}%</strong></div>
          <div><span>Processing time</span><strong>{elapsed * 1000:.1f} <small>ms</small></strong></div></div>
          <div class="plot-labels"><div><b class="dot before"></b> BEFORE <span>Original</span></div>
          <div><b class="dot after"></b> AFTER <span>Voxel + SOR</span></div></div>{plot}
          <div class="detail">Voxel: {entry['downsampling_reduction_percent']:.2f}% reduction · SOR: {entry['outlier_removal_percent']:.2f}% of downsampled points removed · Time: sum of this cloud’s measured load, conversion, filtering and save stages.</div></section>''')
    parameters = report['parameters']
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SiteTwin AI | Preprocessing demo</title><script>{get_plotlyjs()}</script>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#edf3f7;color:#102c46;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{max-width:1420px;margin:auto;padding:38px 34px 54px}} .top{{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;margin-bottom:22px}}
.brand{{color:#16877f;letter-spacing:.16em;font-weight:800;font-size:12px}} h1{{font-size:34px;letter-spacing:-.035em;line-height:1.14;margin:7px 0 8px}} .subtitle{{color:#5c7083;margin:0}}
.badge{{background:#d9f2ec;color:#176a61;border:1px solid #bfe7dc;border-radius:999px;padding:8px 13px;font-size:12px;font-weight:750;white-space:nowrap}}
.notice{{background:#e3edf6;border:1px solid #d2e1ee;border-radius:12px;padding:13px 17px;color:#395a74;margin-bottom:20px}}
.card{{background:white;border:1px solid #dce7ef;border-radius:18px;padding:24px 26px;margin:20px 0;box-shadow:0 8px 28px #17364b0b}}
.section-head{{display:flex;justify-content:space-between;align-items:center;gap:15px}} .eyebrow{{font-size:12px;color:#718599}} h2{{font-size:23px;margin:2px 0 16px;letter-spacing:-.02em}}
.unit{{font-size:10px;color:#7890a2;letter-spacing:.1em;font-weight:750}} .stats{{display:grid;grid-template-columns:repeat(4,1fr);background:#f5f8fa;border-radius:12px;padding:16px 18px;gap:12px}}
.stats div{{border-right:1px solid #dfe8ef;padding-left:12px}} .stats div:last-child{{border:0}} .stats span{{display:block;color:#6d8293;font-size:12px}} strong{{font-size:25px;letter-spacing:-.03em}} small{{font-size:14px;font-weight:600}}
.plot-labels{{display:grid;grid-template-columns:1fr 1fr;margin-top:23px;text-align:center;font-size:12px;letter-spacing:.1em;font-weight:800}} .plot-labels span{{letter-spacing:0;color:#8595a3;font-weight:500;margin-left:5px}} .dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}} .before{{background:#6c85a3}} .after{{background:#12b8a6}}
.detail{{border-top:1px solid #edf2f5;padding-top:13px;color:#6c8191;font-size:12px}} footer{{color:#718697;font-size:12px;text-align:center;padding:12px}}
@media(max-width:700px){{main{{padding:20px 12px}} .top{{display:block}} .badge{{display:inline-block;margin-top:15px}} .stats{{grid-template-columns:repeat(2,1fr)}} .stats div:nth-child(2){{border:0}} .unit{{display:none}}}}
</style></head><body><main><div class="top"><div><div class="brand">SITETWIN AI / PART 01</div><h1>Point cloud preprocessing</h1><p class="subtitle">From raw spatial data to registration-ready inputs.</p></div><div class="badge">● &nbsp; SYNTHETIC DATA</div></div>
<div class="notice"><b>Explore the geometry:</b> drag inside either 3D view to rotate; scroll or pinch to zoom. Each view has independent controls and starts at the same scale. This is a synthetic room, not a real LiDAR scan.</div>
{''.join(cards)}<footer>Voxel size {parameters['voxel_size']} m &nbsp;·&nbsp; SOR {parameters['nb_neighbors']} neighbors / {parameters['std_ratio']} std. ratio &nbsp;·&nbsp; No alignment performed<br>Values are measured from this run. Interactive rendering is excluded from processing time.</footer></main></body></html>'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-open', action='store_true', help='Generate the demo without opening a browser')
    args = parser.parse_args(argv)
    try:
        config = Config('m', 'm', voxel_size=0.05, nb_neighbors=20, std_ratio=2.0)
        report = run_pipeline(DATA/'design.ply', DATA/'as_built.ply', OUTPUT, config)
        clouds = {role: (load_cloud(DATA / ('design.ply' if role == 'design' else 'as_built.ply')),
                         load_cloud(entry['output_file']))
                  for role, entry in report['datasets'].items()}
        page = OUTPUT / 'index.html'
        page.write_text(make_page(report, clouds), encoding='utf-8')
        print(f'Demo: {page}\nReport: {OUTPUT / "report.json"}', flush=True)
        if not args.no_open and not webbrowser.open(page.as_uri()):
            print('Could not open a browser automatically; open the demo file above.', file=sys.stderr)
            return 1
        return 0
    except (DataError, OSError) as exc:
        print(f'Demo failed: {exc}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
