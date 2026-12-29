// Shared frontend contracts mirror the backend schemas.
export interface Project {
  id: string
  name: string
  site: string
  description: string
  createdAt: string
  hasDesignUpload: boolean
  hasAsBuiltUpload: boolean
}
export interface ProjectCreate {
  name: string
  site: string
  description?: string
}
export interface UploadReceipt {
  projectId: string
  kind: 'design' | 'as-built'
  filename: string
  sizeBytes: number
  stored: false
  note: string
}


// --- Point-cloud dataset workspace ------------------------------------------------
// Mirrors app/schemas/models.py. Every value here is measured by the backend
// preprocessing module from the stored files; none of it is demo data.
export type CloudKind = 'design' | 'as-built'
/**
 * The stages the backend can serve as drawable clouds: the stored file, the cloud after
 * the voxel grid, after both filters, and the pair as registration left them.
 */
export type CloudStage = 'input' | 'downsampled' | 'processed' | 'aligned'
/** Which alignment method ran. See backend/app/services/registration.py. */
export type RegistrationMethod = 'gravity' | 'fpfh'
export type LengthUnit = 'm' | 'cm' | 'mm' | 'ft'

export interface CloudBounds {
  min: number[]
  max: number[]
  dimensions: number[]
}

export interface CloudInput {
  kind: CloudKind
  filename: string
  storedName: string
  sizeBytes: number
  storedAt: string
  source: 'upload' | 'sample'
  valid: boolean
  pointCount: number | null
  bounds: CloudBounds | null
  hasColors: boolean | null
  hasNormals: boolean | null
  error: string | null
}

export interface DatasetInputs {
  design: CloudInput | null
  asBuilt: CloudInput | null
}

export interface PreprocessingParameters {
  voxelSize: number
  nbNeighbors: number
  stdRatio: number
  designUnit: LengthUnit
  asBuiltUnit: LengthUnit
  outputUnit: LengthUnit
}

export interface PreprocessingDataset {
  kind: CloudKind
  sourceFile: string
  processedFile: string
  /** Null when the voxel-only cloud could not be produced; its point count is still measured. */
  downsampledFile: string | null
  sourceUnit: LengthUnit
  outputUnit: LengthUnit
  originalPoints: number
  downsampledPoints: number
  finalPoints: number
  downsamplingReductionPercent: number
  outliersRemoved: number
  outlierRemovalPercent: number
  totalReductionPercent: number
  boundsBefore: CloudBounds
  boundsAfter: CloudBounds
  timingsSeconds: Record<string, number>
  hasColors: boolean
  hasNormals: boolean
  warnings: string[]
}

export interface PreprocessingResult {
  datasetId: string
  status: 'completed'
  completedAt: string
  schemaVersion: string
  open3dVersion: string
  alignment: string
  totalSeconds: number
  parameters: PreprocessingParameters
  datasets: PreprocessingDataset[]
}

export interface DatasetState {
  datasetId: string
  moduleAvailable: boolean
  registrationAvailable: boolean
  registrationMethods: RegistrationMethod[]
  deviationAvailable: boolean
  inputs: DatasetInputs
  ready: boolean
  preprocessing: PreprocessingResult | null
  registration: RegistrationResult | null
  deviation: DeviationResult | null
}

export interface PreprocessingOptions {
  voxelSize: number
  nbNeighbors: number
  stdRatio: number
  designUnit: LengthUnit
  asBuiltUnit: LengthUnit
}

// --- Stage 3: registration --------------------------------------------------------
// Measured by the registration service from the preprocessed clouds. Fitness is the
// fraction of scan points with a design point inside the evaluation distance; inlier
// RMSE is the root-mean-square distance across just those points. No accuracy figure
// appears here, because a real scan has no known correct transformation to compare to.

export interface RegistrationMetrics {
  fitness: number
  /** Null when nothing matched, because an RMSE over no points means nothing. */
  inlierRmse: number | null
  correspondences: number
}

export interface RegistrationParameters {
  evaluationDistance: number
  voxelSize?: number | null
  ransacDistance?: number | null
  icpDistance?: number | null
  coarseVoxel?: number | null
  wallOffsetDegrees?: number | null
  ambiguousMargin?: number | null
}

export interface RegistrationCloud {
  kind: CloudKind
  file: string
  points: number
  downsampledPoints: number
}

/** One stage or candidate orientation the method evaluated on the way to its answer. */
export interface RegistrationStep {
  label: string
  fitness: number
  inlierRmse: number | null
  correspondences: number
  yawDegrees?: number | null
  scanMatchedPercent?: number | null
  designCoveredPercent?: number | null
  selected: boolean
}

/**
 * Whether aligning helped, scored the same way before and after within one run.
 *
 * A method can return an alignment that fits worse than no alignment at all, so this is
 * reported rather than assumed. `ambiguous` means two candidate orientations scored too
 * close to separate, and the chosen one should be confirmed in the viewer.
 */
export interface RegistrationVerdict {
  improved: boolean
  fitnessChange: number
  rmseChange: number | null
  ambiguous: boolean
  marginToSecond: number | null
}

/** How far the alignment moves the scan: a description of it, not an error. */
export interface TransformationMagnitude {
  rotationDegrees: number
  translationMeters: number
}

export interface FirebaseArtifact {
  name: string
  filename: string
  objectPath: string
  sizeBytes: number
  url: string | null
}

/** Whether this run reached the signed-in user's Firebase project, and what was stored. */
export interface FirebaseSyncStatus {
  synced: boolean
  reason: string | null
  documentPath: string | null
  artifacts: FirebaseArtifact[]
  syncedAt: string | null
}

export interface RegistrationResult {
  datasetId: string
  status: 'completed'
  completedAt: string
  method: RegistrationMethod
  open3dVersion: string
  parameters: RegistrationParameters
  source: RegistrationCloud
  target: RegistrationCloud
  before: RegistrationMetrics
  after: RegistrationMetrics
  steps: RegistrationStep[]
  verdict: RegistrationVerdict
  transformation: number[][]
  movement: TransformationMagnitude
  alignedFile: string
  transformationFile: string
  timingsSeconds: Record<string, number>
  totalSeconds: number
  firebase: FirebaseSyncStatus | null
}

export interface RegistrationOptions {
  method: RegistrationMethod
  coarseVoxel: number
  wallOffsetDegrees: number
  ambiguousMargin: number
  projectId?: string
}

// --- Stage 4: deviation detection -------------------------------------------------
// Measured by the deviation service from the aligned scan and the design model. Region
// descriptions are the module's own wording and are carried through unchanged.

export type DeviationRegionType =
  | 'extra_or_displaced'
  | 'recessed_or_missing_material'
  | 'object_not_in_design'
  | 'not_observed_in_scan'

export type DeviationRegionSeverity = 'minor' | 'moderate' | 'major' | 'object' | 'check_occlusion'

export interface DeviationParameters {
  thresholdM: number
  objectDistanceM: number
  missingDistanceM: number
  voxelSize: number
  eps: number
  minPoints: number
  minRegionPoints: number
}

/** How closely spaced the compared points were, and what was adapted because of it. */
export interface DeviationSampling {
  designSpacingM: number
  scanSpacingM: number
  designFilled: boolean
  objectsAdapted: boolean
}

/** Scan points past tolerance: those in a structural region, and those in none. */
export interface DeviationClustering {
  structuralPoints: number
  groupedPoints: number
  ungroupedPoints: number
}

export interface DeviationSummary {
  scanPointsAnalyzed: number
  designPoints: number
  thresholdM: number
  withinTolerancePercent: number
  structuralDeviationPercent: number
  objectPointsPercent: number
  meanAbsDeviationM: number
  medianAbsDeviationM: number
  p95AbsDeviationM: number
  deviatingRegions: number
  objectRegions: number
  notObservedRegions: number
  designPointsInScannedArea: number
  designPointsNotObservedPercent: number
}

export interface DeviationRegion {
  id: number
  type: DeviationRegionType
  severity: DeviationRegionSeverity
  points: number
  centroid: number[]
  sizeXyzM: number[]
  meanDeviationM: number
  maxAbsDeviationM: number
  /** The module's own description of the region, in its own wording. */
  description: string
}

export interface DeviationResult {
  datasetId: string
  status: 'completed'
  completedAt: string
  parameters: DeviationParameters
  /** Absent on runs recorded before these were measured. */
  sampling?: DeviationSampling | null
  clustering?: DeviationClustering | null
  summary: DeviationSummary
  regions: DeviationRegion[]
  designFile: string
  alignedFile: string
  reportFile: string
  clustersFile: string
  /** Null when the interactive heatmap could not be written; the numbers still stand. */
  heatmapFile: string | null
  /** The heatmap's points with colours and signed deviations; null when not written. */
  heatmapCloudFile?: string | null
  /** A static image of the same heatmap; null when not written. */
  heatmapImageFile?: string | null
  /** The colour scale the module drew the heatmap with. */
  heatmap?: HeatmapLegend | null
  /** Names the run's archive folder and its Firestore document. Absent on older runs. */
  runId?: string | null
  timingsSeconds: Record<string, number>
  totalSeconds: number
  firebase: FirebaseSyncStatus | null
}

// --- The deviation heatmap and archived runs -------------------------------------------
// A heatmap is the Student 3 module's own output: its colour scale (Plotly "Turbo" on
// |deviation| from 0 to vmaxM) and a PLY of the points it drew, each with its colour and
// signed deviation. A completed run keeps its files under its own id, so a run's heatmap
// and reports stay available after later runs replace the workspace's output.

export interface HeatmapStop {
  position: number
  color: string
}

export interface HeatmapLegend {
  colorscale: string
  vmaxM: number
  valueKind: 'absolute'
  stops: HeatmapStop[]
  cloudPoints: number | null
}

export type ArchivedFileRole = 'heatmapCloud' | 'heatmapImage' | 'heatmap' | 'clusters' | 'report'

export interface ReportEntry {
  reportId: string
  runId: string
  datasetId: string
  generatedAt: string | null
  sizeBytes: number
  filename: string
}

export interface ArchivedRun {
  runId: string
  datasetId: string
  projectId: string | null
  kind: 'analysis' | 'deviation'
  completedAt: string
  /** True for a run recorded before archiving and adopted from the files still on disk. */
  adopted: boolean
  files: Partial<Record<ArchivedFileRole, string | null>>
  summary: DeviationSummary | null
  parameters: DeviationParameters | null
  regions: DeviationRegion[]
  heatmap: HeatmapLegend | null
  registration: Pick<RegistrationResult, 'method' | 'before' | 'after' | 'verdict'> | null
  reports: ReportEntry[]
  /** Why the heatmap could not be reproduced for an adopted run, if it could not. */
  reproduction: string | null
}

export interface ArchivedRunListing {
  runId: string
  kind: 'analysis' | 'deviation' | null
  projectId: string | null
  completedAt: string | null
  files: Partial<Record<ArchivedFileRole, string | null>>
  reports: ReportEntry[]
}

export interface ReportProject {
  id?: string
  name?: string
  code?: string
  client?: string
  location?: string
  level?: string
}

export interface DeviationOptions {
  threshold: number
  objectDistance: number
  missingDistance: number
  voxelSize: number
  /** Null lets the backend choose from the scan's measured point spacing. */
  minRegionPoints: number | null
  projectId?: string
}

// --- A whole-pipeline analysis run --------------------------------------------------
// Mirrors the AnalysisRun contract in app/schemas/models.py. One run is preprocessing,
// then registration, then deviation detection, over the two clouds a project uploaded.
// Every figure is carried through from one of those three stages; the only arithmetic
// the backend does here is converting metres to millimetres and taking one maximum over
// the regions the deviation module itself classified as structural.

/** A run is announced before it finishes, so "running" is a state the UI can see. */
export type AnalysisStatus = 'running' | 'completed' | 'failed'
export type AnalysisStageName = 'preprocessing' | 'registration' | 'deviation'

export interface AnalysisStageOutcome {
  stage: AnalysisStageName
  status: 'completed' | 'failed' | 'skipped'
  startedAt: string
  completedAt: string | null
  seconds: number | null
  /** The module's own diagnosis when the stage failed; null when it completed. */
  error: string | null
}

/** A file a stage wrote. The bytes stay on the backend's disk; only this reference travels. */
export interface AnalysisArtifact {
  name: string
  filename: string
  sizeBytes: number
  stage: AnalysisStageName
}

export interface AnalysisMetrics {
  toleranceM: number
  withinTolerancePercent: number
  structuralDeviationPercent: number
  meanDeviationMm: number
  medianDeviationMm: number
  p95DeviationMm: number
  /**
   * The largest structural deviation, or null when the run classified none. Objects
   * standing in the room and surfaces the scan never saw do not set it, and null is not
   * zero: the largest of nothing is not a perfect build.
   */
  maxDeviationMm: number | null
  deviatingRegions: number
  objectRegions: number
  notObservedRegions: number
  scanPointsAnalyzed: number
  designPoints: number
  pointsCompared: number
  registrationMethod: RegistrationMethod
  registrationFitnessBefore: number
  registrationFitnessAfter: number
  registrationRmseMm: number | null
  /** False when the alignment fits worse than no alignment; never hidden. */
  registrationImproved: boolean
}

export interface AnalysisRun {
  runId: string
  datasetId: string
  projectId: string
  status: AnalysisStatus
  startedAt: string
  completedAt: string | null
  totalSeconds: number | null
  stages: AnalysisStageOutcome[]
  /** The stage that stopped the run, and its error. Both null unless the run failed. */
  failedStage: AnalysisStageName | null
  error: string | null
  preprocessing: PreprocessingResult | null
  registration: RegistrationResult | null
  deviation: DeviationResult | null
  /** Null on a run that did not complete: a failed run measured no headline figures. */
  metrics: AnalysisMetrics | null
  artifacts: AnalysisArtifact[]
  firebase: FirebaseSyncStatus | null
}

export interface AnalysisOptions {
  projectId?: string
  preprocessing?: Partial<PreprocessingOptions>
  registration?: Partial<RegistrationOptions>
  deviation?: Partial<DeviationOptions>
}
