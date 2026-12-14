import numpy as np
import plotly.graph_objects as go

from plotly.subplots import make_subplots
from config import OUTPUT_DIR


def create_trace(cloud, name, color):
    points = np.asarray(cloud.points)

    return go.Scatter3d(
        x=points[:, 0],
        y=points[:, 1],
        z=points[:, 2],
        mode="markers",
        marker=dict(
            size=2,
            color=color,
            opacity=0.75
        ),
        name=name
    )


def visualize(target, before, after_ransac, after_icp):
    fig = make_subplots(
        rows=1,
        cols=3,
        specs=[[
            {"type": "scene"},
            {"type": "scene"},
            {"type": "scene"}
        ]],
        subplot_titles=[
            "Before Registration",
            "After RANSAC",
            "After ICP"
        ]
    )

    clouds = [before, after_ransac, after_icp]

    for index, source in enumerate(clouds, start=1):
        fig.add_trace(
            create_trace(target, "Design", "royalblue"),
            row=1,
            col=index
        )

        fig.add_trace(
            create_trace(source, "As-built", "darkorange"),
            row=1,
            col=index
        )

    fig.update_scenes(
        aspectmode="data",
        xaxis_title="X (m)",
        yaxis_title="Y (m)",
        zaxis_title="Z (m)"
    )

    fig.update_layout(
        title="SiteTwin AI - Registration Results",
        template="plotly_dark",
        height=650,
        showlegend=False
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    path = OUTPUT_DIR / "index.html"

    fig.write_html(str(path), include_plotlyjs=True)

    print("Visualization saved:", path)
