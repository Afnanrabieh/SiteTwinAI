"""Known changes to a generated room must come back as regions of the right size, and nothing else.

A fast subset of ``validation/ground_truth.py``, which runs every scenario. Each case goes
through the real preprocessing, registration and deviation services at their defaults.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from app.services import deviation_detection, preprocessing, registration  # noqa: E402
from app.services import deviation_sampling as sampling  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (preprocessing.available() and registration.available("gravity") and deviation_detection.available()),
    reason="The Open3D processing modules are not installed",
)


def _load():
    spec = importlib.util.spec_from_file_location("ground_truth", REPO / "validation" / "ground_truth.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["ground_truth"] = module
    spec.loader.exec_module(module)
    return module


truth = _load()
SCENARIOS = {scenario.name: scenario for scenario in truth.SCENARIOS}


@pytest.mark.parametrize("name", ["unchanged", "wall_3cm"])
def test_a_room_within_tolerance_has_no_structural_region(name: str) -> None:
    result = truth.run(SCENARIOS[name])
    assert result["regions"] == 0
    assert result["within_tolerance_pct"] > 95


@pytest.mark.parametrize("name", ["wall_10cm", "wall_20cm", "wall_turned_3deg", "spacing_70mm"])
def test_a_moved_wall_is_found_and_measured(name: str) -> None:
    result = truth.run(SCENARIOS[name])
    assert result["false_negatives"] == 0
    assert result["false_positives"] == 0
    assert result["mean_error_cm"] <= 2.0


def test_separate_changes_stay_separate_regions() -> None:
    result = truth.run(SCENARIOS["three_patches"])
    assert result["regions"] == 3
    assert result["passed"]
    assert result["mean_error_cm"] <= 2.0


def test_at_the_reference_spacing_the_modules_own_settings_are_used() -> None:
    assert sampling.structural_settings(0.02) == {"eps": 0.10, "min_points": 30, "min_region_points": 150}
    assert sampling.object_settings(0.02) == sampling.REFERENCE_OBJECT
    assert not sampling.needs_filling(0.02)


def test_filling_a_surface_neither_grows_it_nor_closes_an_opening() -> None:
    rng = np.random.default_rng(0)
    wall = np.column_stack([rng.uniform(0, 3, 2400), np.zeros(2400), rng.uniform(0, 2, 2400)])
    doorway = (wall[:, 0] > 1.0) & (wall[:, 0] < 1.9)
    wall = wall[~doorway]
    filled = sampling.fill_surface(wall, sampling.surface_spacing(wall))

    assert len(filled) > 2 * len(wall)
    assert np.abs(filled[:, 1]).max() < 1e-6
    assert (filled.min(0) >= wall.min(0) - 1e-9).all() and (filled.max(0) <= wall.max(0) + 1e-9).all()
    assert not ((filled[:, 0] > 1.05) & (filled[:, 0] < 1.85)).any()


def test_settings_the_caller_gives_are_used_as_given(tmp_path) -> None:
    design, scan, _ = truth.build(SCENARIOS["spacing_50mm"])
    truth._save(tmp_path / "design.ply", design)
    truth._save(tmp_path / "scan.ply", scan)
    result = deviation_detection.run(
        tmp_path / "design.ply", tmp_path / "scan.ply", tmp_path / "out", eps=0.10, min_points=30, min_region_points=150
    )
    # The combination that used to be the default: it calls a wall moved by 15 cm noise.
    assert (result["parameters"]["eps"], result["parameters"]["minPoints"], result["parameters"]["minRegionPoints"]) == (0.10, 30, 150)
    assert result["summary"]["deviatingRegions"] == 0
    assert result["clustering"]["groupedPoints"] == 0
    assert result["clustering"]["ungroupedPoints"] == result["clustering"]["structuralPoints"] > 0
