from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data" / "livingbim"

TARGET_PATH = DATA_DIR / "design_processed.ply"
SOURCE_PATH = DATA_DIR / "processed_voxel_0.01.ply"

OUTPUT_DIR = BASE_DIR / "outputs" / "livingbim_v2"

# Global Registration
VOXEL_SIZE = 0.10

NORMAL_RADIUS = VOXEL_SIZE * 2
FEATURE_RADIUS = VOXEL_SIZE * 5

RANSAC_DISTANCE = VOXEL_SIZE * 1.5
RANSAC_ATTEMPTS = 5
RANSAC_ITERATIONS = 300000

# Local Registration
ICP_DISTANCE = 0.05

ICP_SCALES = [
    (0.15, 0.30, 60),
    (0.10, 0.15, 50),
    (0.05, 0.08, 40),
    (0.02, 0.04, 30)
]

EVALUATION_DISTANCE = 0.05

APPLY_TEST_TRANSFORMATION = False

ROTATION_DEGREES = [10, 15, 25]
TRANSLATION = [0.5, 0.3, 0.2]

TARGET_COLOR = [0.1, 0.4, 1.0]
SOURCE_COLOR = [1.0, 0.5, 0.1]