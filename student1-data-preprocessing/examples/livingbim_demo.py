"""Generate a browser demo for the locally processed LivingBIM scan."""
from pathlib import Path
import argparse
import json
import logging
import sys
import webbrowser
import math
import numpy as np
import open3d as o3d
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from sitetwin.core import DataError, load_cloud
from sitetwin.livingbim import process_pts

ROOT=Path(__file__).resolve().parents[1]
INPUT=ROOT/'data/livingbim/extracted/L3_C102/L3_C102.pts'
OUT=ROOT/'outputs/livingbim'
MAX_POINTS=40_000


def page_for(report, before, processed):
    case=report['cases'][0]
    sor_applied=case.get('sor_applied',True)
    method='voxel + SOR' if sor_applied else 'voxel only'
    sor_description=f"SOR: {case['nb_neighbors']} neighbors, ratio {case['std_ratio']}" if sor_applied else 'SOR not applied: preserve uncertain sparse geometry'
    run_label='Full run, both voxel sizes' if len(report['cases']) == 2 else 'Full processing run'
    pass_description='Two voxel sizes were accumulated in the same pass' if len(report['cases']) == 2 else 'One voxel size was accumulated'
    work_description='validation, voxel accumulation, SOR and output saves' if sor_applied else 'validation, voxel accumulation and output saves'
    if len(processed.points)!=case['final_points']:
        raise DataError('Processed cloud count does not match report')
    before = before[::max(1, math.ceil(len(before)/MAX_POINTS))]
    xyz=np.asarray(processed.points); colors=np.asarray(processed.colors)
    stride=max(1,math.ceil(len(xyz)/MAX_POINTS)); after=np.column_stack((xyz[::stride],colors[::stride]*255))
    fig=make_subplots(rows=1,cols=2,specs=[[{'type':'scene'},{'type':'scene'}]],horizontal_spacing=.02)
    for col,points in enumerate((before,after),1):
        rgb=np.clip(np.rint(points[:,3:6]),0,255).astype(np.uint8)
        color=[f'rgb({r},{g},{b})' for r,g,b in rgb]
        fig.add_trace(go.Scatter3d(x=points[:,0],y=points[:,1],z=points[:,2],mode='markers',
            marker={'size':2,'color':color,'opacity':.85},hovertemplate='x %{x:.3f}<br>y %{y:.3f}<br>z %{z:.3f}<extra></extra>'),row=1,col=col)
    bb=report['bounds_before_native']; low=np.asarray(bb['min']); high=np.asarray(bb['max']); mid=(low+high)/2; extent=max(high-low)
    limits=[[float(v-extent*.55),float(v+extent*.55)] for v in mid]
    scene={f'{axis}axis':{'title':f'{axis} (native units)','range':limits[i],'backgroundcolor':'#eef3f7','showbackground':True} for i,axis in enumerate('xyz')}
    scene.update(aspectmode='cube',camera={'eye':{'x':1.6,'y':-1.6,'z':1.0}})
    fig.update_layout(scene=scene,scene2=scene,height=620,margin={'l':0,'r':0,'t':0,'b':0},paper_bgcolor='rgba(0,0,0,0)',showlegend=False)
    chart=fig.to_html(full_html=False,include_plotlyjs=True,config={'displaylogo':False,'responsive':True,'scrollZoom':True})
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>LivingBIM | SiteTwin AI</title>
<style>body{{font:16px -apple-system,BlinkMacSystemFont,sans-serif;background:#edf3f7;color:#102c46;margin:0}}main{{max-width:1400px;margin:auto;padding:30px}}h1{{font-size:34px;margin:6px 0}}.tag{{font-size:12px;letter-spacing:.12em;color:#12766c;font-weight:bold}}.note{{background:#e2ecf4;border-radius:12px;padding:16px;line-height:1.5}}.card{{background:white;border:1px solid #dce7ef;border-radius:18px;padding:24px;margin-top:20px}}.stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;background:#f4f8fa;padding:16px;border-radius:12px}}.stats span{{display:block;font-size:12px;color:#667f91}}.stats b{{font-size:25px}}.labels{{display:grid;grid-template-columns:1fr 1fr;text-align:center;font-weight:bold;margin-top:24px}}.small{{color:#566d80;font-size:13px;line-height:1.5}}</style>
<main><div class="tag">SITETWIN AI / ACTUAL LIVINGBIM L3_C102</div><h1>Point cloud preprocessing</h1><p>Real scan · Before and after</p><div class="note">The scan's units and coordinate reference system are unverified. Coordinates remain in native units and no alignment was applied. Drag to rotate; scroll to zoom. Each view has an independent camera.</div><div class="card"><div class="stats"><div><span>Original points</span><b>{report['original_points']:,}</b></div><div><span>Processed points</span><b>{case['final_points']:,}</b></div><div><span>Total reduction</span><b>{case['total_reduction_percent']:.2f}%</b></div><div><span>{run_label}</span><b>{report['total_seconds']:.2f} s</b></div></div><div class="labels"><div>BEFORE · original</div><div>AFTER · {method}</div></div>{chart}<p class="small">Displayed samples: {len(before):,} original and {len(after):,} processed points. All {report['original_points']:,} input points were used for preprocessing. Sampling is only for interactive rendering. Voxel size: {case['voxel_size_native']} native units; {sor_description}. {pass_description}; total run time covers {work_description}, excluding this visualization. See report.json for individual SOR and save times.</p></div></main></html>'''


def main():
    p=argparse.ArgumentParser();p.add_argument('--process',action='store_true',help='reprocess full input; may take several minutes');p.add_argument('--no-open',action='store_true');a=p.parse_args()
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    try:
        if a.process: process_pts(INPUT,OUT)
        report=json.loads((OUT/'report.json').read_text())
        before=np.load(OUT/'before_sample.npy',allow_pickle=False)
        after=load_cloud(report['cases'][0]['output_file'])
        page=OUT/'index.html'; page.write_text(page_for(report,before,after),encoding='utf8')
        print(f'Demo: {page}\nReport: {OUT / "report.json"}',flush=True)
        if not a.no_open and not webbrowser.open(page.as_uri()):
            print('Open the page manually in a browser.',file=sys.stderr);return 1
    except (DataError,OSError,ValueError,KeyError) as exc:
        print(f'LivingBIM demo error: {exc}',file=sys.stderr);return 1
    return 0
if __name__=='__main__': raise SystemExit(main())
