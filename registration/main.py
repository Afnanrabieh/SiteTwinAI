import copy
import json
import numpy as np
import open3d as o3d

from config import OUTPUT_DIR, APPLY_TEST_TRANSFORMATION
from loader import load_data
from transformation import apply_test_transformation
from features import prepare_point_cloud
from ransac import run_ransac
from icp import run_icp
from evaluation import evaluate, transformation_error
from visualization import visualize


def main():
    o3d.utility.random.seed(42)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=== SiteTwin AI Registration ===")

    source, target = load_data()

    expected = None

    if APPLY_TEST_TRANSFORMATION:
        source, expected = apply_test_transformation(source)

    source_before = copy.deepcopy(source)

    before_metrics = evaluate(
        source, target, np.eye(4), "Before Registration"
    )

    source_down, source_features = prepare_point_cloud(source)
    target_down, target_features = prepare_point_cloud(target)

    ransac_result = run_ransac(
        source_down,
        target_down,
        source_features,
        target_features
    )

    if ransac_result.fitness <= 0:
        raise RuntimeError("RANSAC found no alignment")

    source_ransac = copy.deepcopy(source)
    source_ransac.transform(ransac_result.transformation)

    ransac_metrics = evaluate(
        source,
        target,
        ransac_result.transformation,
        "After RANSAC"
    )

    icp_result = run_icp(
        source,
        target,
        ransac_result.transformation
    )

    if icp_result.fitness <= 0:
        raise RuntimeError("ICP found no correspondences")

    source_aligned = copy.deepcopy(source)
    source_aligned.transform(icp_result.transformation)

    icp_metrics = evaluate(
        source,
        target,
        icp_result.transformation,
        "After ICP"
    )

    report = {
        "dataset": "LivingBIM L3_C102",
        "scan_unit_verified": False,
        "assumed_scan_unit": "m",
        "validation_status": "experimental",
        "test_transformation_applied": APPLY_TEST_TRANSFORMATION,
        "before_registration": before_metrics,
        "after_ransac": ransac_metrics,
        "after_icp": icp_metrics,
        "ransac_transformation": ransac_result.transformation.tolist(),
        "final_transformation": icp_result.transformation.tolist()
    }

    if expected is not None:
        report["expected_transformation"] = expected.tolist()

        report["transformation_error"] = transformation_error(
            icp_result.transformation,
            expected
        )

    with open(OUTPUT_DIR / "registration_report.json", "w") as file:
        json.dump(report, file, indent=4)

    np.save(
        OUTPUT_DIR / "transformation.npy",
        icp_result.transformation
    )

    success = o3d.io.write_point_cloud(
        str(OUTPUT_DIR / "aligned_source.ply"),
        source_aligned
    )

    if not success:
        raise RuntimeError("Failed to save aligned cloud")

    visualize(
        target,
        source_before,
        source_ransac,
        source_aligned
    )

    print("\nRegistration completed.")
    print(json.dumps(report, indent=4))


if __name__ == "__main__":
    main()
