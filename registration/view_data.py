import open3d as o3d
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

design = o3d.io.read_point_cloud("data/livingbim/design_processed.ply")

scan = o3d.io.read_point_cloud("data/livingbim/processed_voxel_0.01.ply")

print("Design points:", len(design.points))
print("Scan points:", len(scan.points))

fig = make_subplots(rows=1,cols=2,specs=[[{"type": "scene"}, {"type": "scene"}]],subplot_titles=["As-designed", "As-built"])

for i, (cloud, color) in enumerate([(design, "royalblue"),(scan, "orange")]):
    # Reduce points for visualization only
    points = np.asarray(cloud.points)
    step = max(1, int(np.ceil(len(points) / 50000)))
    points = points[::step]

    fig.add_trace( go.Scatter3d(x=points[:, 0],y=points[:, 1],z=points[:, 2], mode="markers",marker=dict(size=1.5, color=color) ),row=1, col=i + 1)

fig.update_scenes(aspectmode="data")

fig.update_layout( title="SiteTwin AI - LivingBIM Data",template="plotly_dark",height=750, showlegend=False)

fig.write_html("livingbim_view.html")

print("Visualization ready!")