# Validation

Checks with a known answer, run through the application's own services at their default settings.
Results are written to `results/`. Run from the repository root with the backend's environment.

| Script | Question it answers | Time |
|---|---|---|
| `ground_truth.py` | If a wall moves by a known amount, is it found, and is the size right? | 4–6 min |
| `registration_benchmark.py` | Which alignment method recovers a known movement? | 3 min |
| `registration_benchmark.py --design D --scan S --name NAME` | How do the methods behave on a real pair? | up to 1 h |
| `real_scan_check.py --design D --scan S` | Is the real alignment right, judged by labelled doors and walls? | 2 min |

`backend/tests/test_ground_truth.py` runs a two-minute subset on every backend test run.

**Real data.** The LivingBIM L3_C102 clouds are not in this branch. `design_processed.ply` and
`processed_voxel_0.01.ply` are in Git LFS on `iman-branch`, under
`student1-data-preprocessing/livingbim-delivery/`. `real_scan_check.py` also needs the extracted
LivingBIM archive; `student1-data-preprocessing/README.md` explains how to get it.

**Reading the results.** `two_opposite_walls` and `two_walls_sharing_a_corner` fail. They are
kept because they show real limits; `docs/final-report.md` explains both.
