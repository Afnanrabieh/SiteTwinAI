from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR.parent / "student1-data-preprocessing" / "outputs" / "demo"

TARGET_PATH = DATA_DIR / "design_processed.ply"
SOURCE_PATH = DATA_DIR / "as_built_processed.ply"

OUTPUT_DIR = BASE_DIR / "outputs"

VOXEL_SIZE = 0.05
NORMAL_RADIUS = VOXEL_SIZE * 2
FEATURE_RADIUS = VOXEL_SIZE * 5

RANSAC_DISTANCE = VOXEL_SIZE * 1.5
ICP_DISTANCE = VOXEL_SIZE * 0.8
EVALUATION_DISTANCE = 0.05

APPLY_TEST_TRANSFORMATION = True

ROTATION_DEGREES = [10, 15, 25]
TRANSLATION = [0.5, 0.3, 0.2]

TARGET_COLOR = [0.1, 0.4, 1.0]
SOURCE_COLOR = [1.0, 0.5, 0.1]
