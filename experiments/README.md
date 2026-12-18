# Experiments

Scratch space for exploratory runs that are not part of the application or the
preprocessing module.

- `archive/`: superseded experiment outputs and one-off scripts kept for reference.
  Nothing here is imported by `backend/`, `frontend/`, or
  `student1-data-preprocessing/`, and nothing here is a measured result.

Reproducible experiment code stays with the module it belongs to:
`student1-data-preprocessing/examples/` holds the sensitivity and demo generators,
and `student1-data-preprocessing/validation/` holds the labeled validation run.
Their generated output is written to `student1-data-preprocessing/outputs/` and is
excluded from Git.
