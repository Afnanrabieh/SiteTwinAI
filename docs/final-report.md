# SiteTwin AI: technical status report

29 December 2026, branch `feature/presentation-readiness`.

SiteTwin AI finds a wall that moved by 7 to 25 cm and measures the move to within about 2.5 cm, on
controlled scenes. On a real room, its default alignment places the scanned door within 3 cm of
the door in the building model. It does not yet read IFC files directly, and two kinds of
multi-wall change defeat it.

| Component | Status | Evidence |
|---|---|---|
| Data Input | PARTIAL | PLY and PCD uploads work and bad files are refused. IFC is refused (415); it must be converted first. |
| Preprocessing | PASS | Backend tests; two real scans processed. |
| Registration | PARTIAL | Default method: 8 of 8 controlled movements, 3 of 4 starts on the real scan. |
| Deviation Detection | PASS | Every single-wall, density and noise scenario passes. |
| Clustering | PARTIAL | 24 of 26 scenarios pass; the two failures are explained below. |
| 3D Visualization | PARTIAL | Component tests and build pass. Not checked by eye in a browser for this report. |
| PDF Reports | PASS | Backend tests; reports generated from both real runs. |
| Firebase History | PARTIAL | Four earlier runs read back from Firestore. No new signed-in run was made. |

## 1. What was fixed

**Zero regions on real data.** An earlier real run marked 35% of points as deviations and listed
no structural region. There were two causes, both from point spacing. The deviation module was
tuned for a point every 2 cm, and the clouds reaching it had one every 6 to 7 cm.

- *Clustering.* It asks for 30 points within 10 cm. At that spacing no wall can supply them, so
  every point was noise. The settings now scale with the measured spacing.
- *Distance.* It is measured to the nearest design point. With points 7 cm apart, a scan point
  lying on a wall could count as a deviation. Measured straight out from the surface, 78% of that
  35% was within tolerance. Flat design surfaces are now filled in before measuring.

Loosening DBSCAN alone would have reported 113 regions on that scan, mostly false.

**Smaller fixes.** An aligned pair is no longer called "worse than no alignment" over a change of
a few hundredths of a percent. The 3D view labels structural deviations first. A poor match with
no regions is no longer described as a close match.

The students' modules were not changed. The fixes are in the backend adapter and the web app.

## 2. Registration comparison

All methods received the same preprocessed files and were scored by the same function. Correct
means within 2° and 5 cm of the known answer.

| Method | Controlled: correct | Real room: correct | Time on the real room |
|---|---|---|---|
| Gravity-aware (default) | 8 of 8 | 3 of 4 | 61–157 s |
| FPFH + RANSAC + ICP | 2 of 8 | 0 of 4 | 188–207 s |
| Newer version on `dana-branch` | 4 of 8 | 0 of 4 | 105–126 s |

- Controlled movements were 0°, 30°, 90° and 180°, each with and without a shift.
- A high score does not prove the direction. FPFH scored 89% while turned by 180°.
- The `dana-branch` version was developed on the full-resolution scan, where its author reports
  48.5% fitness. Here it ran on the app's 5 cm clouds, so this is not a test of that result. It was
  not merged, because on the app's inputs it is less reliable than the default.

## 3. Ground-truth results

Rooms were generated, changed by a known amount, rotated, shifted and run through the whole
pipeline.

| Scenarios | Passed | Notes |
|---|---|---|
| Unchanged rooms (6) | 6 | No false regions, up to 20 mm noise and 70 mm spacing |
| One wall or ceiling moved, 3–25 cm (8) | 8 | 3 cm is below the 5 cm tolerance and is correctly not reported |
| Wall turned by 2° and 3° (2) | 2 | |
| Point spacing 20–70 mm (4) | 4 | 15 cm move measured as 13.7–14.4 cm |
| Noise 0–20 mm (3) | 3 | |
| Several changes at once (3) | 1 | Three separate patches found; both two-wall cases fail |

In total 19 of 23 changes were found. All 4 missed changes and all 5 false regions come from the
two failing scenarios.

## 4. Real-data results

**Alignment (LivingBIM L3_C102).** The dataset's authors labelled parts of the scan as door,
window and wall, and the IFC model names its elements. Registration uses neither, so they are an
independent check.

| Orientation considered | Fitness | Scanned door to modelled door |
|---|---|---|
| **180° (chosen)** | **53.7%** | **2.6 cm** |
| 0° | 47.4% | 8.0 m |
| 90° | 43.0% | 6.7 m |
| 270° | 41.9% | 4.8 m |

**Deviations.** The application reports 9 structural regions, 5 object regions and 9 unobserved
areas. The two largest object areas match those in Student 3's separate full-resolution result in
size. No independent list of true deviations exists for this room, so the regions themselves are
not verified.

A second real scan, the one that used to give 0 regions, now gives 44. Many are small, its data is
sparser, and its alignment has not been checked independently.

## 5. Tests

| Suite | Result |
|---|---|
| Backend | 69 passed |
| Frontend | 74 passed |
| Student 1 module | 49 passed, 1 skipped |
| Build, lint, Python compilation | Pass; lint gives warnings only |

## 6. Remaining limitations

1. **Two facing walls that both move.** Alignment cannot tell which wall moved. It slid 9.9 cm to
   fit one of them, and the reported regions were wrong.
2. **Two moved walls that share a corner.** They are detected but reported as one region.
3. **Starting angle.** On the real scan, starting from 30° gave the right direction but a position
   20 cm off. Starts of 0°, 90° and 180° were correct.
4. **IFC upload is not supported.** Student 1's converter accepts models in feet only.
5. **Large moves read slightly low.** A 25 cm move is measured as 22.6 cm.
6. **Moves over 30 cm** are treated as objects rather than moved walls.
7. **The real scan's units** are not documented by the dataset. Metres are assumed, and the door
   check supports that.

## 7. Running the application

From the repository root, in two PowerShell windows:

```powershell
.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --app-dir backend --port 8001
```

```powershell
Set-Location frontend
npm run dev
```

Open `http://localhost:5173`.

## 8. Recommended demonstration

Create the two demo files first:

```powershell
python validation/ground_truth.py --export wall_20cm validation/demo
```

1. Sign in and create a project with `validation/demo/design.ply` and `scan_wall_20cm.ply`.
2. Run the analysis. Expect one structural region: "Wall moved about 20 cm inward into the room".
3. Open the 3D heatmap and point to the moved wall.
4. Generate the PDF report, then show the run in Reports.
5. Open a real-room run prepared beforehand. A real scan takes about three minutes, so do not run
   it live.
6. Show the door table from section 4 as evidence that the real alignment is right.
