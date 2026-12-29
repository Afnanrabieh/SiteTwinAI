# SiteTwin AI roadmap

## Current foundation

- [x] Add dashboard, project setup, project analysis workspace, report history, and settings screens.
- [x] Separate shared navigation/shell components from routes.
- [x] Keep sample projects and deterministic analysis values explicitly labeled as demo data.
- [x] Add local demo metadata/report history, PDF preview export, and route tests.
- [x] Keep FastAPI routes and processing-service placeholders independently runnable.

## Done since

- [x] Store design and scan clouds through the FastAPI client and report what decoding each file showed.
- [x] Implement the preprocessing service by adapting Student 1's validated Open3D module.
- [x] Add `/projects/:projectId/point-cloud`: input status, measured preprocessing results, and a viewer that draws both real clouds with per-model show/hide and colour controls.
- [x] Split that workspace into Data input, Preprocessing and 3D viewer pages behind one shared dataset state.
- [x] Serve the voxel-only intermediate cloud as a third viewable stage, verified against the run's own point count.
- [x] Add a side-by-side before/after comparison and a plain-language explanation of each preprocessing operation.
- [x] Implement registration by adapting both validated alignment modules, with `gravity` as the default and `fpfh` offered alongside it, and report fitness and inlier RMSE before and after every run.
- [x] Report a per-run verdict so an alignment that fits worse than no alignment is stated rather than presented as a success, and warn when two candidate orientations score too close to separate.
- [x] Serve the aligned pair as a fourth viewable stage, and drop every downstream result when an earlier stage is re-run.
- [x] Implement deviation detection by adapting Student 3's module, reporting each region with the module's own measurement and description, plus its CSV table and interactive heatmap.
- [x] Add `registration` and `deviation` pages to the point-cloud workspace behind the same shared dataset state.
- [x] Publish completed runs to the signed-in user's Firebase project — measurements to Firestore, files to Cloud Storage — without letting that step fail a run, and list them on the Reports page.

## Next integration work

- [x] Upload selected design and scan files from the New Project form through the same dataset endpoints.
- [x] Make deviation detection work at the pipeline's own point spacing, and validate it with known changes (`validation/`).
- [x] Compare the registration methods on identical inputs and check the real alignment against labelled doors, windows and walls.
- [ ] Convert an uploaded IFC model in the app; today it is converted beforehand with Student 1's module.
- [ ] Report walls that meet at a corner as separate regions, and detect two facing walls that both moved.
- [ ] Make the gravity alignment independent of the scan's starting angle on real scans.
- [ ] Replace browser demo projects with persisted backend project records.
- [x] Validate registration and deviation detection against a real LivingBIM scan pair.
- [x] Translate the deviation module's region descriptions.
- [ ] Replace the illustrative values on the `/projects/:projectId` analysis screen and its PDF export with the measured registration and deviation results.
- [ ] Define and return validated analysis/result schemas; replace illustrative UI values only when real responses are available.
- [ ] Add persistent project/file storage and access control.
- [ ] Generate production reports from saved, real analysis results.
