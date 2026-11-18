"""Separate design and scan before/after views, without overlay or alignment."""
from pathlib import Path
import argparse,json,math,sys,webbrowser
import numpy as np
import open3d as o3d
from sitetwin import load_cloud
from examples.livingbim_demo import OUT,page_for
from examples.demo import make_figure


def sampled(cloud,limit=40000):
    pts=np.asarray(cloud.points); result=o3d.geometry.PointCloud()
    result.points=o3d.utility.Vector3dVector(pts[::max(1,math.ceil(len(pts)/limit))])
    return result

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--no-open',action='store_true');a=p.parse_args(argv)
    design_dir=OUT/'design';scan_dir=OUT/'handoff_scan'
    try:
        dr=json.loads((design_dir/'design_report.json').read_text());sr=json.loads((scan_dir/'report.json').read_text());case=sr['cases'][0]
        scan=load_cloud(scan_dir/Path(case['output_file']).name)
        before=np.load(scan_dir/'before_sample.npy',allow_pickle=False)
        page=page_for(sr,before,scan)
        raw=load_cloud(design_dir/Path(dr['raw_file']).name);filtered=load_cloud(design_dir/Path(dr['processed_file']).name)
        if len(raw.points)!=dr['raw_points'] or len(filtered.points)!=dr['processed_points']:raise ValueError('Design point counts do not match report')
        raw_view,final_view=sampled(raw),sampled(filtered)
        figure=make_figure(raw_view,final_view).to_html(full_html=False,include_plotlyjs=False,config={'displaylogo':False,'responsive':True,'scrollZoom':True})
        section=f'''<div class="card"><h2>IFC-derived design · separate project frame</h2><p class="note">Design is in metres after IFC project placement and foot-to-metre conversion. Scan units and frame are unknown. The two clouds are not overlaid or aligned.</p><div class="stats"><div><span>Sampled design points</span><b>{dr['raw_points']:,}</b></div><div><span>Processed design points</span><b>{dr['processed_points']:,}</b></div><div><span>Design voxel</span><b>{dr['voxel_size_m']} m</b></div><div><span>IFC conversion and processing</span><b>{dr['elapsed_seconds']:.2f} s</b></div></div><div class="labels"><div>BEFORE · sampled IFC surfaces</div><div>AFTER · design voxel</div></div>{figure}<p class="small">Display subsamples: {len(raw_view.points):,} and {len(final_view.points):,}; counts above are full point clouds. Design is a sampled model, not a scan. SOR was not applied to the modeled surfaces.</p></div>'''
        page=page.replace('</main></html>',section+'</main></html>')
        out=OUT/'handoff_demo.html';out.write_text(page,encoding='utf8');print(f'Handoff demo: {out}')
        if not a.no_open and not webbrowser.open(out.as_uri()): return 1
        return 0
    except (OSError,ValueError,KeyError) as exc:print(f'Handoff demo error: {exc}',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
