# Pydantic contracts shared by HTTP routes and API documentation.
from pydantic import BaseModel, Field
from typing import Literal

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1)
    site: str = Field(min_length=1)
    description: str = ""

class Project(BaseModel):
    id: str
    name: str
    site: str
    description: str
    createdAt: str
    hasDesignUpload: bool
    hasAsBuiltUpload: bool

class UploadReceipt(BaseModel):
    projectId: str
    kind: Literal["design", "as-built"]
    filename: str
    sizeBytes: int
    stored: Literal[False]
    note: str


# --- Point-cloud dataset workspace -------------------------------------------------
# These contracts carry measured facts only: every value is produced by the
# preprocessing module from the actual files on disk.

CloudKind = Literal["design", "as-built"]
LengthUnit = Literal["m", "cm", "mm", "ft"]
# The alignment methods the processing service can run; see app/services/registration.py.
RegistrationMethod = Literal["gravity", "fpfh"]


class CloudBounds(BaseModel):
    min: list[float]
    max: list[float]
    dimensions: list[float]


class CloudInput(BaseModel):
    kind: CloudKind
    filename: str
    storedName: str
    sizeBytes: int
    storedAt: str
    source: Literal["upload", "sample"]
    valid: bool
    pointCount: int | None = None
    bounds: CloudBounds | None = None
    hasColors: bool | None = None
    hasNormals: bool | None = None
    error: str | None = None


class DatasetInputs(BaseModel):
    design: CloudInput | None = None
    asBuilt: CloudInput | None = None


class PreprocessingParameters(BaseModel):
    voxelSize: float
    nbNeighbors: int
    stdRatio: float
    designUnit: LengthUnit
    asBuiltUnit: LengthUnit
    outputUnit: LengthUnit


class PreprocessingDataset(BaseModel):
    kind: CloudKind
    sourceFile: str
    processedFile: str
    # The voxel-only intermediate, when it could be written and matched the run's count.
    downsampledFile: str | None = None
    sourceUnit: LengthUnit
    outputUnit: LengthUnit
    originalPoints: int
    downsampledPoints: int
    finalPoints: int
    downsamplingReductionPercent: float
    outliersRemoved: int
    outlierRemovalPercent: float
    totalReductionPercent: float
    boundsBefore: CloudBounds
    boundsAfter: CloudBounds
    timingsSeconds: dict[str, float]
    hasColors: bool
    hasNormals: bool
    warnings: list[str]


class PreprocessingResult(BaseModel):
    datasetId: str
    status: Literal["completed"]
    completedAt: str
    schemaVersion: str
    open3dVersion: str
    alignment: str
    totalSeconds: float
    parameters: PreprocessingParameters
    datasets: list[PreprocessingDataset]


class DatasetState(BaseModel):
    datasetId: str
    moduleAvailable: bool
    registrationAvailable: bool
    registrationMethods: list[RegistrationMethod] = []
    deviationAvailable: bool
    inputs: DatasetInputs
    ready: bool
    preprocessing: PreprocessingResult | None = None
    registration: "RegistrationResult | None" = None
    deviation: "DeviationResult | None" = None


class PreprocessingRequest(BaseModel):
    voxelSize: float = Field(default=0.05, gt=0, le=10)
    nbNeighbors: int = Field(default=20, ge=2, le=500)
    stdRatio: float = Field(default=2.0, gt=0, le=20)
    designUnit: LengthUnit = "m"
    asBuiltUnit: LengthUnit = "m"
    outputUnit: LengthUnit = "m"


# --- Stage 3: registration ---------------------------------------------------------
# Produced by the repository's registration module (FPFH features, RANSAC, then ICP).
# Fitness is the fraction of scan points with a design point inside the evaluation
# distance; inlier RMSE is the root-mean-square distance over just those points. No
# accuracy figure appears here: a real scan has no known correct transformation to
# measure against.


class RegistrationMetrics(BaseModel):
    fitness: float
    # Null when nothing matched, because an RMSE over no points means nothing.
    inlierRmse: float | None = None
    correspondences: int


class RegistrationParameters(BaseModel):
    """Distances are in output units. Which apply depends on the method that ran."""

    evaluationDistance: float
    # FPFH method
    voxelSize: float | None = None
    ransacDistance: float | None = None
    icpDistance: float | None = None
    # Gravity-aware method
    coarseVoxel: float | None = None
    wallOffsetDegrees: float | None = None
    ambiguousMargin: float | None = None


class RegistrationCloud(BaseModel):
    kind: CloudKind
    file: str
    points: int
    downsampledPoints: int


class RegistrationStep(BaseModel):
    """One stage or candidate a method evaluated on its way to the final answer."""

    label: str
    fitness: float
    inlierRmse: float | None = None
    correspondences: int
    # The gravity-aware method scores four yaw candidates in both directions.
    yawDegrees: float | None = None
    scanMatchedPercent: float | None = None
    designCoveredPercent: float | None = None
    # True for the step whose transformation was kept.
    selected: bool = False


class RegistrationVerdict(BaseModel):
    """Whether aligning actually helped, measured the same way before and after.

    A method can return an alignment that fits worse than no alignment at all, so this
    is reported rather than assumed. ``ambiguous`` means two candidate orientations
    scored too close to tell apart, and the chosen one should be confirmed visually.
    """

    improved: bool
    fitnessChange: float
    rmseChange: float | None = None
    ambiguous: bool = False
    marginToSecond: float | None = None


class TransformationMagnitude(BaseModel):
    """How far the alignment moves the scan. A description of it, not an error."""

    rotationDegrees: float
    translationMeters: float


class FirebaseArtifact(BaseModel):
    name: str
    filename: str
    objectPath: str
    sizeBytes: int
    url: str | None = None


class FirebaseSyncStatus(BaseModel):
    """Whether this run reached the user's Firebase project, and what was written."""

    synced: bool
    reason: str | None = None
    documentPath: str | None = None
    artifacts: list[FirebaseArtifact] = []
    syncedAt: str | None = None


class RegistrationResult(BaseModel):
    datasetId: str
    status: Literal["completed"]
    completedAt: str
    method: RegistrationMethod
    open3dVersion: str
    parameters: RegistrationParameters
    source: RegistrationCloud
    target: RegistrationCloud
    before: RegistrationMetrics
    after: RegistrationMetrics
    steps: list[RegistrationStep]
    verdict: RegistrationVerdict
    transformation: list[list[float]]
    movement: TransformationMagnitude
    alignedFile: str
    transformationFile: str
    timingsSeconds: dict[str, float]
    totalSeconds: float
    firebase: FirebaseSyncStatus | None = None


class RegistrationRequest(BaseModel):
    """Omitted values fall back to each module's own configuration."""

    method: RegistrationMethod = "gravity"
    evaluationDistance: float | None = Field(default=None, gt=0, le=10)
    # FPFH method
    voxelSize: float | None = Field(default=None, gt=0, le=10)
    ransacDistance: float | None = Field(default=None, gt=0, le=10)
    icpDistance: float | None = Field(default=None, gt=0, le=10)
    # Gravity-aware method
    coarseVoxel: float = Field(default=0.1, gt=0, le=10)
    wallOffsetDegrees: float = Field(default=1.0, ge=-45, le=45)
    ambiguousMargin: float = Field(default=0.05, ge=0, le=1)
    projectId: str | None = Field(default=None, max_length=128)


# --- Stage 4: deviation detection --------------------------------------------------
# Produced by the deviation module from the aligned scan and the design model. Region
# descriptions are the module's own wording and are carried through unchanged.


class DeviationParameters(BaseModel):
    thresholdM: float
    objectDistanceM: float
    missingDistanceM: float
    voxelSize: float
    eps: float
    minPoints: int
    minRegionPoints: int


class DeviationSampling(BaseModel):
    """How closely spaced the compared points were, and what was adapted because of it."""

    designSpacingM: float
    scanSpacingM: float
    designFilled: bool
    objectsAdapted: bool


class DeviationClustering(BaseModel):
    """Scan points past tolerance: those in a structural region, and those in none."""

    structuralPoints: int
    groupedPoints: int
    ungroupedPoints: int


class DeviationSummary(BaseModel):
    scanPointsAnalyzed: int
    designPoints: int
    thresholdM: float
    withinTolerancePercent: float
    structuralDeviationPercent: float
    objectPointsPercent: float
    meanAbsDeviationM: float
    medianAbsDeviationM: float
    p95AbsDeviationM: float
    deviatingRegions: int
    objectRegions: int
    notObservedRegions: int
    designPointsInScannedArea: int
    designPointsNotObservedPercent: float


class DeviationRegion(BaseModel):
    id: int
    type: Literal[
        "extra_or_displaced",
        "recessed_or_missing_material",
        "object_not_in_design",
        "not_observed_in_scan",
    ]
    severity: Literal["minor", "moderate", "major", "object", "check_occlusion"]
    points: int
    centroid: list[float]
    sizeXyzM: list[float]
    meanDeviationM: float
    maxAbsDeviationM: float
    description: str


class HeatmapStop(BaseModel):
    position: float
    color: str


class HeatmapLegend(BaseModel):
    """The colour scale the deviation module drew the heatmap with."""

    colorscale: str
    vmaxM: float
    valueKind: Literal["absolute"]
    stops: list[HeatmapStop]
    cloudPoints: int | None = None


class DeviationResult(BaseModel):
    datasetId: str
    status: Literal["completed"]
    completedAt: str
    parameters: DeviationParameters
    # Null on runs recorded before these were measured.
    sampling: DeviationSampling | None = None
    clustering: DeviationClustering | None = None
    summary: DeviationSummary
    regions: list[DeviationRegion]
    designFile: str
    alignedFile: str
    reportFile: str
    clustersFile: str
    # Null when the interactive heatmap could not be written; the numbers still stand.
    heatmapFile: str | None = None
    # The heatmap's points with their colours and signed deviations, and a static image of
    # the same heatmap. Null when that file could not be written for this run.
    heatmapCloudFile: str | None = None
    heatmapImageFile: str | None = None
    heatmap: HeatmapLegend | None = None
    # Names this run: its archive folder and its Firestore document. Null on runs recorded
    # before runs had their own id.
    runId: str | None = None
    timingsSeconds: dict[str, float]
    totalSeconds: float
    firebase: FirebaseSyncStatus | None = None


class DeviationRequest(BaseModel):
    threshold: float = Field(default=0.05, gt=0, le=5)
    objectDistance: float = Field(default=0.30, gt=0, le=20)
    missingDistance: float = Field(default=0.15, gt=0, le=20)
    voxelSize: float = Field(default=0.02, gt=0, le=10)
    # Left out, these three are chosen from the scan's measured point spacing.
    eps: float | None = Field(default=None, gt=0, le=10)
    minPoints: int | None = Field(default=None, ge=2, le=10000)
    minRegionPoints: int | None = Field(default=None, ge=1, le=1000000)
    heatmapVmax: float = Field(default=0.30, gt=0, le=20)
    projectId: str | None = Field(default=None, max_length=128)


# --- A whole-pipeline analysis run -------------------------------------------------
# One run of preprocessing, then registration, then deviation detection, over the two
# clouds a project uploaded. Nothing new is measured here: every figure below is either
# carried through from one of those three stages unchanged or converted into another
# unit, and the conversion is named where it happens.

AnalysisStatus = Literal["running", "completed", "failed"]
AnalysisStageName = Literal["preprocessing", "registration", "deviation"]


class AnalysisStageOutcome(BaseModel):
    """What happened to one stage of a run, whether or not it finished."""

    stage: AnalysisStageName
    status: Literal["completed", "failed", "skipped"]
    startedAt: str
    completedAt: str | None = None
    seconds: float | None = None
    # The module's own diagnosis when the stage failed, and why a stage was skipped.
    # Null when the stage completed.
    error: str | None = None


class AnalysisArtifact(BaseModel):
    """A file one of the stages wrote, named by where it sits in the workspace.

    Point clouds, heatmaps and cluster tables stay on the backend's disk; only this
    reference travels, so no large binary is ever written to Firestore.
    """

    name: str
    filename: str
    sizeBytes: int
    stage: AnalysisStageName


class AnalysisMetrics(BaseModel):
    """The headline figures of a completed run.

    Each is read straight from the deviation summary or the registration result, with
    the unit conversions named: metres become millimetres by a factor of 1000, and
    ``maxDeviationMm`` is the largest ``maxAbsDeviationM`` among the regions the module
    classified as structural deviations, so furniture and unobserved surfaces do not set
    it. It is null when the run found no structural deviation at all, because the
    largest of nothing is not zero.
    """

    toleranceM: float
    withinTolerancePercent: float
    structuralDeviationPercent: float
    meanDeviationMm: float
    medianDeviationMm: float
    p95DeviationMm: float
    maxDeviationMm: float | None = None
    deviatingRegions: int
    objectRegions: int
    notObservedRegions: int
    scanPointsAnalyzed: int
    designPoints: int
    pointsCompared: int
    registrationMethod: RegistrationMethod
    registrationFitnessBefore: float
    registrationFitnessAfter: float
    registrationRmseMm: float | None = None
    # Surfaced so a run whose alignment fits worse than no alignment is never read as a
    # success. See RegistrationVerdict.
    registrationImproved: bool


class AnalysisRun(BaseModel):
    runId: str
    datasetId: str
    projectId: str
    status: AnalysisStatus
    startedAt: str
    completedAt: str | None = None
    totalSeconds: float | None = None
    stages: list[AnalysisStageOutcome] = []
    # The stage that stopped the run, and the error it raised, on a failed run only.
    failedStage: AnalysisStageName | None = None
    error: str | None = None
    preprocessing: PreprocessingResult | None = None
    registration: RegistrationResult | None = None
    deviation: DeviationResult | None = None
    metrics: AnalysisMetrics | None = None
    artifacts: list[AnalysisArtifact] = []
    firebase: FirebaseSyncStatus | None = None


class AnalysisRequest(BaseModel):
    """Options for a whole-pipeline run; each stage keeps its own existing contract."""

    projectId: str | None = Field(default=None, max_length=128)
    preprocessing: PreprocessingRequest = Field(default_factory=PreprocessingRequest)
    registration: RegistrationRequest = Field(default_factory=RegistrationRequest)
    deviation: DeviationRequest = Field(default_factory=DeviationRequest)


DatasetState.model_rebuild()
