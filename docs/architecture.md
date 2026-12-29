# Architecture

## Components

- `frontend/src/routes/`: route-level pages and shared root shell. The dashboard is `/`; the project workspace is `/projects/:projectId`; New Project, Reports / History, and Settings are sibling routes.
- `frontend/src/components/app/`: responsive sidebar, page header, notifications, profile menu, toast, and shared UI elements.
- `frontend/src/components/workspace/`: lazily loaded Three.js / React Three Fiber views that draw the real stored clouds — the before-and-after comparison on the preprocessing page, and the point-cloud viewer.
- `frontend/src/features/analysis/`: reading a project's saved analysis run (`project-analysis.ts`), and the PDF written from one completed run's own figures.
- `frontend/src/services/api.ts`: the REST client for the FastAPI backend, including the whole-pipeline analysis endpoint.
- `backend/`: FastAPI HTTP API with route, schema, and service modules. Each stage has an adapter that calls a student's Open3D module rather than reimplementing it: `app/services/preprocessing.py`, `app/services/registration.py` and `app/services/deviation_detection.py`. `app/services/firebase_sync.py` publishes a completed run to Firebase.
- `student1-data-preprocessing/`: the validated preprocessing package and its own tests; the backend imports it from there.
- `registration/`: FPFH, RANSAC and ICP alignment.
- `student3-deviation-detection/`: the deviation comparison (`stage3_deviation.py`) and the gravity-aware alignment (`registration_fix.py`), plus their experiments and results.
- `docs/`: local setup and API documentation.

## State and persistence

The dashboard ships with 12 **illustrative** sample projects. The browser demo stores newly created project metadata and report-history entries in `localStorage`; selected upload file contents are neither persisted nor sent. These demo records are separate from FastAPI. The backend keeps project state in process memory; the legacy `/api/projects/{id}/uploads/...` endpoints return metadata receipts and are not stored. Point-cloud datasets are the exception: they are written under `backend/data/pointcloud/{dataset_id}/` (gitignored) so every stage and the viewer read the same bytes. Restarting the backend clears in-memory state.

Completed runs outlive that workspace: `app/services/firebase_sync.py` writes each one to Firestore under `users/{uid}/projects/{projectId}/runs/{runId}`, and uploads the files it produced to Cloud Storage when `FIREBASE_STORAGE_BUCKET` is set. A single stage run is written once, after it succeeds. A whole-pipeline run (`POST /api/pointcloud/{dataset_id}/analysis`) is written twice under one document id: as `status: "running"` when it starts, then with its measurements or the stage that stopped it. The project document carries a run's measured figures only when that run completed, so a failed attempt records that it failed and leaves the last successful run's numbers in place. The Reports page reads them back through `frontend/src/features/projects/firebase-runs.ts`, which is what makes a run visible on a machine other than the one it ran on. Publishing is optional and never fails a run: when it is not configured, or the request carries no session, the run still returns its measurements and its `firebase` status says why nothing was stored. `firestore.rules` scopes both the project documents and their `runs` subcollection to the owning user.

## Processing boundaries

Four stages are implemented end to end. `/api/pointcloud/...` stores the clouds and then:

1. **Preprocessing** runs voxel downsampling and statistical outlier removal through Student 1's
   module, reporting point counts, reduction percentages, bounds and timings.
2. **Registration** aligns the preprocessed scan onto the preprocessed design, reporting fitness
   and inlier RMSE before and after.
3. **Deviation detection** compares the aligned scan with the design and reports the regions that
   differ, each with the module's own description, plus a CSV table and an interactive heatmap.

The workspace under `/projects/:projectId/point-cloud` shows those values across five pages:
`` (Data input), `preprocessing`, `registration`, `deviation`, and `viewer`. All five share one
dataset state, which the layout route passes down through the router outlet.

Four cloud stages are viewable: the stored input, the cloud after voxel downsampling only, the
final cloud, and the aligned pair. `run_pipeline` keeps only the final cloud, so
`attach_voxel_stage` in `app/services/preprocessing.py` re-runs the module's own voxel functions
to write the intermediate and discards it unless its point count matches the run's reported
figure. A stage that cannot be produced is reported as unavailable; it is never substituted.

Each stage consumes the one before it, so changing an earlier stage drops every later result
rather than leaving it beside clouds it no longer describes.

### Reading a registration result

Two alignment methods are available. `gravity` (`registration_fix.py`) exploits the fact that
both clouds are Z-up: it tries the four yaw candidates, finds each one's translation by
cross-correlating occupancy grids, refines all of them with multi-scale ICP, and scores them in
both directions. `fpfh` (the `registration/` package) matches FPFH descriptors with global
RANSAC and refines with ICP.

`gravity` is the default because feature matching can settle on a confidently wrong orientation
where walls are near-symmetric — the failure the `registration_fix.py` docstring records, and it
reproduces on the bundled synthetic pair, where `fpfh` drops fitness from about 0.97 to about
0.33 while rotating the scan 23 degrees. Because of that, every run carries a `verdict` comparing
its own before-and-after fitness, and the registration page says plainly when an alignment fits
worse than no alignment. The deviation page repeats that warning, because regions measured
against a bad alignment describe the alignment rather than the building. No accuracy figure is
reported anywhere: a real scan has no known correct transformation to measure against, and the
synthetic self-test that does (`APPLY_TEST_TRANSFORMATION`) is deliberately not run by the API.

The deviation module was tuned on clouds with a point every 2 cm, and preprocessed clouds are
sparser. `app/services/deviation_sampling.py` therefore fills the design surface between
neighbouring coplanar points and scales the clustering settings to the scan's measured spacing;
at 2 cm it changes nothing. Each result reports both spacings, the settings used, and how many
points past tolerance ended up in a region.

Clustering is the deviation module's own DBSCAN pass over the points outside tolerance; it is
part of stage 4 rather than a stage of its own, and its output is `DeviationResult.regions`.

The analysis screen at `/projects/:projectId` shows one whole-pipeline run and nothing else. It
reads the saved run from Firestore, falling back to the backend's own copy, and distinguishes four
states: not analysed, running, completed and failed. A project with no run shows no figures, a run
that failed shows the stage that stopped it and the module's message, and neither substitutes a
figure of its own. The stage-by-stage pipeline remains at `/projects/:projectId/point-cloud`, and
the 12 sample projects on the dashboard stay illustrative placeholders, labelled as such; opening
one shows that it has not been analysed rather than inventing an analysis for it.

## Route and navigation conventions

The sidebar items are defined in `frontend/src/components/layout/nav.ts`. Keep the analysis workspace and the point-cloud pipeline pages out of primary navigation; both are per-project routes reached from the workspace. The point-cloud workspace carries its own stage navigation (Data input, Preprocessing, Registration, Deviation, 3D viewer) inside the page. Shared colors, typography, and layouts live in `frontend/src/index.css`; route components should use those design tokens.
