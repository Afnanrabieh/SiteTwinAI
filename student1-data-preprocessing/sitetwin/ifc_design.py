"""Convert actual IFC element surfaces to a reproducible point cloud in project coordinates."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import math
import time
import numpy as np
import open3d as o3d
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.unit
import ifcopenshell.util.placement
from .core import DataError, bounds, downsample, save_cloud


def sample_triangles(vertices, faces, spacing, rng):
    """Uniform area-weighted independent samples; spacing is nominal, not a max gap."""
    if not math.isfinite(spacing) or spacing <= 0:
        raise DataError('sampling spacing must be positive')
    v=np.asarray(vertices,dtype=float); f=np.asarray(faces,dtype=np.int64)
    if v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or not len(f) or not np.isfinite(v).all() or np.any(f<0) or np.any(f>=len(v)):
        raise DataError('Invalid triangle mesh')
    tri=v[f]; area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2
    total=float(area.sum())
    if total<=0 or not math.isfinite(total): raise DataError('Mesh has no finite surface area')
    count=max(1,math.ceil(total/(spacing*spacing)))
    chosen=rng.choice(len(f),size=count,p=area/total)
    uv=rng.random((count,2)); root=np.sqrt(uv[:,0]); t=tri[chosen]
    points=(1-root)[:,None]*t[:,0]+(root*(1-uv[:,1]))[:,None]*t[:,1]+(root*uv[:,1])[:,None]*t[:,2]
    return points,total


def convert_ifc(path: Path, out: Path, spacing_m=.03, voxel_m=.03, seed=42):
    started=time.perf_counter(); out.mkdir(parents=True,exist_ok=True)
    (out/'design_report.json').unlink(missing_ok=True)
    if not math.isfinite(voxel_m) or voxel_m<=0: raise DataError('voxel_m must be positive')
    source_hash=hashlib.sha256(path.read_bytes()).hexdigest(); model=ifcopenshell.open(str(path))
    scale=ifcopenshell.util.unit.calculate_unit_scale(model)
    if not math.isclose(scale,.3048,abs_tol=1e-12): raise DataError(f'Unexpected IFC unit scale: {scale}')
    settings=ifcopenshell.geom.settings(); settings.set('use-world-coords',True); settings.set('convert-back-units',False)
    elements=sorted(model.by_type('IfcElement'),key=lambda e:e.id())
    selected=[e for e in elements if e.Representation is not None and not e.is_a('IfcOpeningElement')]
    selected_ids={e.id() for e in selected}
    excluded=[]
    for e in elements:
        if e.id() in selected_ids: continue
        children=[child for rel in getattr(e,'IsDecomposedBy',()) if rel.is_a('IfcRelAggregates') for child in rel.RelatedObjects]
        excluded.append({'id':e.id(),'guid':e.GlobalId,'type':e.is_a(),'reason':'opening is a void' if e.is_a('IfcOpeningElement') else 'no representation',
                         'aggregate_children':[{'id':child.id(),'guid':child.GlobalId,'type':child.is_a(),'included':child.id() in selected_ids} for child in children]})
    rng=np.random.default_rng(seed); samples=[]; records=[]; failures=[]
    for e in selected:
        try:
            shape=ifcopenshell.geom.create_shape(settings,e)
            verts=np.asarray(shape.geometry.verts,dtype=float).reshape((-1,3)); faces=np.asarray(shape.geometry.faces,dtype=np.int64).reshape((-1,3))
            points,area=sample_triangles(verts,faces,spacing_m,rng);samples.append(points)
            placement=ifcopenshell.util.placement.get_local_placement(e.ObjectPlacement).tolist() if e.ObjectPlacement else None
            records.append({'id':e.id(),'guid':e.GlobalId,'type':e.is_a(),'name':e.Name,'triangles':len(faces),'surface_area_m2':area,'sample_points':len(points),'local_placement_chain_resolved_ifc_feet':placement})
        except Exception as exc:
            failures.append({'id':e.id(),'guid':e.GlobalId,'type':e.is_a(),'error':str(exc)})
    if failures:
        (out/'design_failures.json').write_text(json.dumps(failures,indent=2)+'\n')
        raise DataError(f'{len(failures)} represented IFC elements failed geometry conversion; see design_failures.json')
    if not samples: raise DataError('No represented IFC element surfaces were converted')
    cloud=o3d.geometry.PointCloud(); cloud.points=o3d.utility.Vector3dVector(np.vstack(samples))
    raw=out/'design_sampled.ply'; processed=out/'design_processed.ply'
    save_cloud(raw,cloud); filtered=downsample(cloud,voxel_m);save_cloud(processed,filtered)
    report={'source_ifc':str(path.resolve()),'source_sha256':source_hash,'ifc_schema':model.schema,'ifcopenshell_version':ifcopenshell.version,
      'source_length_unit':'international foot','source_unit_to_meters':scale,'output_unit':'m',
      'coordinate_frame':'IFC project coordinates, element placement chains resolved; not georeferenced or scan aligned',
      'geometry_settings':{'use-world-coords':True,'convert-back-units':False},
      'transformation':'IFC element-local geometry -> element placement hierarchy in project coordinates -> scale feet to metres; no scan registration',
      'sampling':{'method':'independent random barycentric surface samples weighted by triangle area per element','nominal_spacing_m':spacing_m,'samples_per_m2':1/(spacing_m*spacing_m),'seed':seed,'max_spacing_guaranteed':False},
      'voxel_size_m':voxel_m,'sor':'not applied to noiseless model surface samples','included_types':dict(Counter(x['type'] for x in records)),
      'included_elements':records,'excluded_elements':excluded,'conversion_failures':failures,
      'raw_file':str(raw.resolve()),'raw_points':len(cloud.points),'raw_bounds_m':bounds(cloud),
      'processed_file':str(processed.resolve()),'processed_points':len(filtered.points),'processed_bounds_m':bounds(filtered),
      'elapsed_seconds':time.perf_counter()-started,
      'warnings':['PLY does not preserve IFC semantic or spatial hierarchy; use the original IFC and element manifest.', 'Overlapping faces, internal surfaces, and representation fidelity can affect sampling; nominal spacing is not a guaranteed maximum gap.', 'Do not assume IFC and scan coordinates or units are compatible.']}
    (out/'design_report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    return report
