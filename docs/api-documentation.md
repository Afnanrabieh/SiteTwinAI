# API documentation

The backend runs independently at `http://127.0.0.1:8001`. Interactive documentation is available at `/docs`.

## Projects and legacy uploads

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/health` | Service availability |
| GET | `/api/projects` | List development-only in-memory projects |
| POST | `/api/projects` | Create a project |
| POST | `/api/projects/{project_id}/uploads/design` | Receive a design multipart upload without persistence |
| POST | `/api/projects/{project_id}/uploads/as-built` | Receive an as-built multipart upload without persistence |
| POST | `/api/projects/{project_id}/analysis` | Return `501 Not Implemented` |
| GET | `/api/projects/{project_id}/analysis` | Return `501` until real results exist |

## Point-cloud datasets

These endpoints store clouds on disk and run the real processing modules, so the values
they return are measured, not illustrative. Four stages are implemented: preprocessing,
registration, deviation detection, and the viewer bytes for each. Reporting beyond the
deviation module's own CSV and heatmap is still unimplemented.

`{dataset_id}` is 1-64 characters of letters, digits, dot, dash or underscore; anything
else is rejected with `400`. The frontend derives it from the project id.

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/pointcloud/{dataset_id}` | Stored inputs, readiness, which modules are importable, and the last result of every stage |
| DELETE | `/api/pointcloud/{dataset_id}` | Remove the dataset's inputs and outputs |
| POST | `/api/pointcloud/{dataset_id}/inputs/sample` | Copy the bundled synthetic `design.ply` and `as_built.ply` from `sample-data/synthetic/` into the dataset |
| POST | `/api/pointcloud/{dataset_id}/inputs/{design\|as-built}` | Store an uploaded `.ply` or `.pcd` and report what decoding it showed |
| POST | `/api/pointcloud/{dataset_id}/preprocessing` | Run voxel downsampling and statistical outlier removal; return the measured report |
| GET | `/api/pointcloud/{dataset_id}/preprocessing` | The last completed report, or `404` |
| POST | `/api/pointcloud/{dataset_id}/registration` | Align the preprocessed scan onto the preprocessed design; return the measured report |
| GET | `/api/pointcloud/{dataset_id}/registration` | The last completed alignment, or `404` |
| POST | `/api/pointcloud/{dataset_id}/deviation` | Compare the aligned scan with the design; return the measured regions |
| GET | `/api/pointcloud/{dataset_id}/deviation` | The last completed comparison, or `404` |
| GET | `/api/pointcloud/{dataset_id}/deviation/heatmap` | The module's interactive heatmap, as a self-contained HTML page |
| GET | `/api/pointcloud/{dataset_id}/deviation/clusters` | The region table as CSV, exactly as the module wrote it |
| GET | `/api/pointcloud/{dataset_id}/clouds/{design\|as-built}?stage=input\|downsampled\|processed\|aligned` | The cloud as PLY, for the browser viewer |

The four `stage` values are the pipeline's states: `input` is the stored file as
uploaded, `downsampled` the cloud after voxel downsampling only, `processed` the
cloud after outlier removal as well, and `aligned` the pair as registration left them —
the scan moved into the design's frame, the design unchanged, because registration holds
it fixed. `run_pipeline` saves only the final cloud, so the backend re-runs the module's
own voxel stage to produce the intermediate; it is kept only when its point count equals
the count the run reported, and `downsampledFile` is otherwise `null` and the stage
returns `404`.

### Stage order and staleness

Each stage consumes the one before it, so changing an earlier stage drops every later
result rather than leaving it beside clouds it no longer describes. Storing or replacing
an input clears all three results; re-running preprocessing clears the alignment and the
deviation result; re-running registration clears the deviation result. A stage whose
input is missing is refused with `409` and a message naming the stage to run first.

### Registration

`method` selects the algorithm: `gravity` (the default) tries the four yaw candidates,
finds each one's translation by cross-correlating occupancy grids, refines all of them
with multi-scale ICP and scores them in both directions; `fpfh` matches FPFH descriptors
with global RANSAC and refines with ICP.

Every run reports `before` and `after` fitness, scored the same way within that run, and
a `verdict` holding `improved`, `fitnessChange` and — for `gravity` — whether the top two
orientations were too close to separate. This matters: a method can return an alignment
that fits *worse* than no alignment at all, and on near-symmetric rooms `fpfh` does
exactly that. `verdict.improved` is false in that case, and no accuracy figure is
reported anywhere, because a real scan has no known correct transformation to measure
against.

### Firebase publishing

A completed registration or deviation run is published to the signed-in user's Firebase
project: the measurements to Firestore at `users/{uid}/projects/{projectId}/runs/{runId}`,
and the files it produced to Cloud Storage when `FIREBASE_STORAGE_BUCKET` is set. Send the
session token as `Authorization: Bearer <token>` and the project id in the request body
as `projectId`.

Publishing is optional and never fails a run. The response's `firebase` field says
whether anything was stored, what the document path is, which artifacts were uploaded
with their signed URLs, and otherwise why nothing was written — a request with no
session, an account that is not a Firebase account, or Firebase not being reachable.

Status codes beyond the usual: `409` when a stage's input is missing or unreadable, `413`
when an upload or a requested cloud exceeds its limit, `415` for an unsupported
format, `422` when a processing module rejects the data, and `503` when a module cannot
be imported.

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | CORS origins |
| `AUTH_DB_PATH` | `backend/data/auth.db` | SQLite account database (gitignored, recreated on first run) |
| `SITETWIN_DATA_DIR` | `backend/data` | Parent of the `pointcloud/` dataset workspace |
| `SITETWIN_PREPROCESSING_DIR` | `student1-data-preprocessing/` | Directory holding the `sitetwin` package |
| `SITETWIN_REGISTRATION_DIR` | `registration/` | Directory holding the FPFH registration module |
| `SITETWIN_GRAVITY_REGISTRATION_DIR` | `student3-deviation-detection/` | Directory holding `registration_fix.py` |
| `SITETWIN_DEVIATION_DIR` | `student3-deviation-detection/` | Directory holding `stage3_deviation.py` |
| `FIREBASE_STORAGE_BUCKET` | unset | Cloud Storage bucket for run artifacts; unset uploads nothing |
| `SITETWIN_MAX_UPLOAD_BYTES` | `536870912` | Largest accepted cloud upload |
| `SITETWIN_VIEWER_MAX_POINTS` | `3000000` | Largest cloud the viewer endpoint will serve |

The frontend uses `VITE_API_BASE_URL`, defaulting to `http://127.0.0.1:8001`.
