// The project analysis page: what it shows, and what it refuses to show.
//
// The point of these checks is that the page only ever reports a run the backend
// measured. A project with no run says so, a run in flight says so, a run that failed
// shows the stage that stopped it and no figures, and a document that claims to carry
// figures without having completed is not believed.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { saveProject } from '../features/projects/projects-store'
import type { AnalysisMetrics, AnalysisRun, DeviationRegion } from '../types/project'

afterEach(cleanup)

vi.mock('../features/auth/auth', () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
  useAuth: () => ({
    session: {
      token: 'session-token',
      user: { id: 'firebase:uid-1', name: 'Maya Levin', email: 'maya@example.com', initials: 'ML', provider: 'email' },
    },
    isLoading: false, login: vi.fn(), signup: vi.fn(), googleLogin: vi.fn(), resetPassword: vi.fn(), logout: vi.fn(),
  }),
}))

const { pointCloud, ApiErrorMock } = vi.hoisted(() => {
  class ApiErrorMock extends Error {
    status: number
    constructor(message: string, status: number) {
      super(message)
      this.name = 'ApiError'
      this.status = status
    }
  }
  return {
    ApiErrorMock,
    pointCloud: {
      state: vi.fn(),
      loadSample: vi.fn(),
      uploadInput: vi.fn(),
      clear: vi.fn(),
      runPreprocessing: vi.fn(),
      cloud: vi.fn(async () => new ArrayBuffer(0)),
      registration: vi.fn(),
      runRegistration: vi.fn(),
      deviation: vi.fn(),
      runDeviation: vi.fn(),
      analysis: vi.fn(),
      runAnalysis: vi.fn(),
    },
  }
})

vi.mock('../services/api', () => ({
  ApiError: ApiErrorMock,
  api: { pointCloud },
  artifactUrl: {
    deviationHeatmap: (id: string) => `/api/pointcloud/${id}/deviation/heatmap`,
    deviationClusters: (id: string) => `/api/pointcloud/${id}/deviation/clusters`,
  },
}))

const { getProjectAnalysisRuns } = vi.hoisted(() => ({ getProjectAnalysisRuns: vi.fn() }))

vi.mock('../features/projects/firebase-runs', () => ({
  getProjectAnalysisRuns,
  getSyncedRuns: vi.fn(async () => []),
  runTime: (run: { completedAt?: string | null; startedAt?: string }) => run.completedAt ?? run.startedAt ?? '',
}))

// --- fixtures ---------------------------------------------------------------------
// These mirror what the services actually return; see backend/app/schemas/models.py.

const regions: DeviationRegion[] = [
  {
    id: 4, type: 'extra_or_displaced', severity: 'major', points: 9331,
    centroid: [7.232, 28.203, 179.781], sizeXyzM: [0.273, 0.675, 2.999],
    meanDeviationM: 0.195, maxAbsDeviationM: 0.2943,
    description: 'Wall moved about 23 cm inward into the room',
  },
  {
    id: 9, type: 'object_not_in_design', severity: 'object', points: 1176,
    centroid: [11.006, 28.872, 178.715], sizeXyzM: [0.39, 0.768, 0.524],
    meanDeviationM: 0.4211, maxAbsDeviationM: 0.6503,
    description: 'Object not in the design (furniture or equipment), size 0.4×0.8×0.5 m',
  },
]

const metrics: AnalysisMetrics = {
  toleranceM: 0.05,
  withinTolerancePercent: 54.7558,
  structuralDeviationPercent: 10.4371,
  meanDeviationMm: 290.1,
  medianDeviationMm: 31.5,
  p95DeviationMm: 1095.8,
  maxDeviationMm: 294.3,
  deviatingRegions: 16,
  objectRegions: 5,
  notObservedRegions: 8,
  scanPointsAnalyzed: 577887,
  designPoints: 286550,
  pointsCompared: 864437,
  registrationMethod: 'gravity',
  registrationFitnessBefore: 0.8512,
  registrationFitnessAfter: 0.9663,
  registrationRmseMm: 17.3,
  registrationImproved: true,
}

const completedRun: AnalysisRun = {
  runId: 'f1e2d3c4b5a6978877665544332211aa',
  datasetId: 'prj-1042',
  projectId: 'prj-1042',
  status: 'completed',
  startedAt: '2026-12-15T10:29:00+00:00',
  completedAt: '2026-12-15T10:40:00+00:00',
  totalSeconds: 9.25,
  stages: [
    { stage: 'preprocessing', status: 'completed', startedAt: '2026-12-15T10:29:00+00:00', completedAt: '2026-12-15T10:29:40+00:00', seconds: 0.688, error: null },
    { stage: 'registration', status: 'completed', startedAt: '2026-12-15T10:29:40+00:00', completedAt: '2026-12-15T10:35:00+00:00', seconds: 4.26, error: null },
    { stage: 'deviation', status: 'completed', startedAt: '2026-12-15T10:35:00+00:00', completedAt: '2026-12-15T10:40:00+00:00', seconds: 4.3, error: null },
  ],
  failedStage: null,
  error: null,
  preprocessing: null,
  registration: null,
  deviation: {
    datasetId: 'prj-1042', status: 'completed', completedAt: '2026-12-15T10:40:00+00:00',
    parameters: { thresholdM: 0.05, objectDistanceM: 0.3, missingDistanceM: 0.15, voxelSize: 0.02, eps: 0.1, minPoints: 30, minRegionPoints: 150 },
    summary: {
      scanPointsAnalyzed: 577887, designPoints: 286550, thresholdM: 0.05,
      withinTolerancePercent: 54.7558, structuralDeviationPercent: 10.4371, objectPointsPercent: 34.8069,
      meanAbsDeviationM: 0.2901, medianAbsDeviationM: 0.0315, p95AbsDeviationM: 1.0958,
      deviatingRegions: 16, objectRegions: 5, notObservedRegions: 8,
      designPointsInScannedArea: 166316, designPointsNotObservedPercent: 32.3901,
    },
    regions,
    designFile: 'design_processed.ply', alignedFile: 'aligned_source.ply',
    reportFile: 'deviation_report.json', clustersFile: 'deviation_clusters.csv',
    heatmapFile: 'deviation_heatmap.html',
    timingsSeconds: { analysis: 3.1 }, totalSeconds: 4.3, firebase: null,
  },
  metrics,
  artifacts: [{ name: 'heatmap', filename: 'deviation_heatmap.html', sizeBytes: 5972094, stage: 'deviation' }],
  firebase: {
    synced: true, reason: null,
    documentPath: 'users/uid-1/projects/prj-1042/runs/f1e2d3c4b5a6978877665544332211aa',
    artifacts: [], syncedAt: '2026-12-15T10:40:02+00:00',
  },
}

const readyState = {
  datasetId: 'prj-1042', moduleAvailable: true, ready: true,
  registrationAvailable: true, registrationMethods: ['gravity', 'fpfh'], deviationAvailable: true,
  inputs: {
    design: {
      kind: 'design' as const, filename: 'design.ply', storedName: 'design.ply', sizeBytes: 480148,
      storedAt: '2026-12-15T10:29:33+00:00', source: 'upload' as const, valid: true, pointCount: 20000,
      bounds: { min: [0, 0, 0], max: [4, 3, 2.8], dimensions: [4, 3, 2.8] },
      hasColors: false, hasNormals: false, error: null,
    },
    asBuilt: {
      kind: 'as-built' as const, filename: 'as_built.ply', storedName: 'as_built.ply', sizeBytes: 520148,
      storedAt: '2026-12-15T10:29:40+00:00', source: 'upload' as const, valid: true, pointCount: 22000,
      bounds: { min: [0, 0, 0], max: [4, 3, 2.8], dimensions: [4, 3, 2.8] },
      hasColors: false, hasNormals: false, error: null,
    },
  },
  preprocessing: null, registration: null, deviation: null,
}

const notFound = () => new ApiErrorMock('No analysis has been started for this dataset.', 404)

/**
 * One run as the published document carries it.
 *
 * The regions sit at the top level and the stage results are not embedded, which is what
 * `analysis_document` in backend/app/services/firebase_sync.py writes.
 */
function asSaved(run: AnalysisRun, id: string) {
  return {
    id,
    runId: id,
    stage: 'analysis' as const,
    projectId: run.projectId,
    datasetId: run.datasetId,
    status: run.status,
    startedAt: run.startedAt,
    completedAt: run.completedAt,
    totalSeconds: run.totalSeconds,
    stages: run.stages,
    failedStage: run.failedStage,
    error: run.error,
    metrics: run.status === 'completed' ? run.metrics : null,
    regions: run.deviation?.regions ?? [],
    parameters: run.deviation?.parameters ?? null,
    references: run.artifacts,
    artifacts: [],
    regionsTruncated: false,
    syncedAt: null,
  }
}

function renderProject() {
  return render(
    <MemoryRouter initialEntries={['/projects/prj-1042']}>
      <App />
    </MemoryRouter>,
  )
}

describe('project analysis page', () => {
  beforeEach(() => {
    localStorage.clear()
    // The store has no seed records, so the project under test is created here, as the
    // New Project form would after uploading both clouds.
    saveProject({
      id: 'prj-1042', name: 'Test Survey Block', code: 'ST-104', client: 'Test client',
      location: 'Test site', level: 'Level 01', updatedAt: '2026-12-15T10:00:00Z', status: 'Pending',
      deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0,
      datasetId: 'prj-1042', uploadStatus: 'uploaded',
      files: [
        { kind: 'Design model', name: 'design.ply', size: '469 KB', storedName: 'design.ply', sizeBytes: 480148 },
        { kind: 'As-built scan', name: 'as_built.ply', size: '508 KB', storedName: 'as_built.ply', sizeBytes: 520148 },
      ],
    })
    pointCloud.state.mockReset().mockResolvedValue(readyState)
    pointCloud.analysis.mockReset().mockRejectedValue(notFound())
    pointCloud.runAnalysis.mockReset()
    getProjectAnalysisRuns.mockReset().mockResolvedValue([])
  })

  it('says a project has not been analysed instead of showing figures for it', async () => {
    renderProject()

    expect(await screen.findByText('NOT ANALYSED YET')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'No analysis has run for this project.' })).toBeInTheDocument()
    // No metric tile, no region table, and nothing claiming a conformance figure.
    expect(screen.queryByText('WITHIN TOLERANCE')).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText(/SIMULATED/i)).not.toBeInTheDocument()
  })

  it('shows the figures a completed run measured, read back from Firebase', async () => {
    getProjectAnalysisRuns.mockResolvedValue([asSaved(completedRun, completedRun.runId)])
    renderProject()

    const tile = async (label: string) => {
      const node = await screen.findByText(label)
      return within(node.closest('article') as HTMLElement)
    }
    expect((await tile('WITHIN TOLERANCE')).getByText('54.8%')).toBeInTheDocument()
    expect((await tile('WITHIN TOLERANCE')).getByText('tolerance ± 50 mm')).toBeInTheDocument()
    expect((await tile('DEVIATING REGIONS')).getByText('16')).toBeInTheDocument()
    expect((await tile('MAX DEVIATION')).getByText('294.3 mm')).toBeInTheDocument()
    expect((await tile('POINTS COMPARED')).getByText('864,437')).toBeInTheDocument()
    expect((await tile('REGISTRATION RMS')).getByText('17.3 mm')).toBeInTheDocument()

    // The region keeps the wording the deviation module wrote for it.
    expect(screen.getByText('Wall moved about 23 cm inward into the room')).toBeInTheDocument()
    expect(screen.getByText('FROM FIREBASE')).toBeInTheDocument()
    // The alignment improved, so no warning about it.
    expect(screen.queryByText(/fits worse than no alignment/)).not.toBeInTheDocument()
  })

  it('reports no maximum when the run classified no structural deviation', async () => {
    pointCloud.analysis.mockResolvedValue({
      ...completedRun,
      metrics: { ...metrics, maxDeviationMm: null, deviatingRegions: 0 },
    })
    renderProject()

    const node = await screen.findByText('MAX DEVIATION')
    const tile = within(node.closest('article') as HTMLElement)
    expect(tile.getByText('None reported')).toBeInTheDocument()
    expect(tile.getByText('no structural deviation region was found')).toBeInTheDocument()
  })

  it('calls out a run whose alignment fits worse than no alignment', async () => {
    pointCloud.analysis.mockResolvedValue({
      ...completedRun,
      metrics: {
        ...metrics,
        registrationFitnessBefore: 0.9669,
        registrationFitnessAfter: 0.4455,
        registrationImproved: false,
      },
    })
    renderProject()

    expect(await screen.findByText(/fits worse than no alignment/)).toBeInTheDocument()
  })

  it('shows the stage that failed and no figures for a failed run', async () => {
    pointCloud.analysis.mockResolvedValue({
      ...completedRun,
      status: 'failed' as const,
      completedAt: '2026-12-15T10:36:00+00:00',
      failedStage: 'deviation' as const,
      error: 'Deviation detection failed: the aligned cloud contains no points.',
      metrics: null,
      deviation: null,
    })
    renderProject()

    expect(await screen.findByText('ANALYSIS FAILED')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Deviation detection did not complete.' })).toBeInTheDocument()
    expect(screen.getByText(/the aligned cloud contains no points/)).toBeInTheDocument()
    expect(screen.queryByText('WITHIN TOLERANCE')).not.toBeInTheDocument()
  })

  it('does not believe figures on a run that did not complete', async () => {
    // A document that says it failed but carries metrics anyway: the metrics are ignored
    // rather than shown, so a half-written run can never read as a success.
    pointCloud.analysis.mockResolvedValue({
      ...completedRun,
      status: 'failed' as const,
      failedStage: 'registration' as const,
      error: 'Registration failed.',
      metrics,
    })
    renderProject()

    expect(await screen.findByText('ANALYSIS FAILED')).toBeInTheDocument()
    expect(screen.queryByText('54.8%')).not.toBeInTheDocument()
    expect(screen.queryByText('WITHIN TOLERANCE')).not.toBeInTheDocument()
  })

  it('runs the real pipeline when the analysis button is pressed', async () => {
    pointCloud.runAnalysis.mockResolvedValue(completedRun)
    renderProject()

    const button = await screen.findByRole('button', { name: /Run the analysis$/ })
    fireEvent.click(button)

    await waitFor(() => expect(pointCloud.runAnalysis).toHaveBeenCalledTimes(1))
    expect(pointCloud.runAnalysis).toHaveBeenCalledWith(
      'prj-1042', { projectId: 'prj-1042' }, 'session-token',
    )
    expect(await screen.findByText('WITHIN TOLERANCE')).toBeInTheDocument()
  })

  it('refuses a second run while one is in flight', async () => {
    let release: (run: AnalysisRun) => void = () => undefined
    pointCloud.runAnalysis.mockReturnValue(new Promise<AnalysisRun>((resolve) => { release = resolve }))
    renderProject()

    fireEvent.click(await screen.findByRole('button', { name: /Run the analysis$/ }))
    const running = await screen.findByRole('button', { name: /Analysing…/ })
    expect(running).toBeDisabled()
    fireEvent.click(running)
    expect(pointCloud.runAnalysis).toHaveBeenCalledTimes(1)

    release(completedRun)
    expect(await screen.findByText('WITHIN TOLERANCE')).toBeInTheDocument()
  })

  it('will not start an analysis for a project whose clouds are not stored', async () => {
    pointCloud.state.mockResolvedValue({ ...readyState, ready: false, inputs: { design: null, asBuilt: null } })
    renderProject()

    expect(await screen.findByText(/have to be stored for this project/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Run the analysis$/ })).toBeDisabled()
    expect(pointCloud.runAnalysis).not.toHaveBeenCalled()
  })

  it('says why a run could not be started and shows no result for it', async () => {
    pointCloud.runAnalysis.mockRejectedValue(
      new ApiErrorMock('An analysis is already running for this project.', 409),
    )
    renderProject()

    fireEvent.click(await screen.findByRole('button', { name: /Run the analysis$/ }))

    expect(await screen.findByText('An analysis is already running for this project.')).toBeInTheDocument()
    expect(screen.queryByText('WITHIN TOLERANCE')).not.toBeInTheDocument()
  })

  it('shows nothing rather than an empty result when neither source can be read', async () => {
    pointCloud.analysis.mockRejectedValue(new ApiErrorMock('Could not reach the SiteTwin API.', 0))
    getProjectAnalysisRuns.mockRejectedValue(new Error('Missing or insufficient permissions.'))
    renderProject()

    expect(await screen.findByText('RESULTS UNAVAILABLE')).toBeInTheDocument()
    expect(screen.getByText(/Missing or insufficient permissions/)).toBeInTheDocument()
    expect(screen.queryByText('WITHIN TOLERANCE')).not.toBeInTheDocument()
  })

  it('keeps the last completed run reachable after a later run fails', async () => {
    // Firebase holds both: the failed attempt, and the run that did measure something.
    getProjectAnalysisRuns.mockResolvedValue([
      asSaved({
        ...completedRun,
        status: 'failed',
        startedAt: '2026-12-16T09:00:00+00:00',
        completedAt: '2026-12-16T09:02:00+00:00',
        failedStage: 'deviation',
        error: 'Deviation detection failed: the aligned cloud contains no points.',
        metrics: null,
      }, 'failed-run'),
      asSaved(completedRun, 'good-run'),
    ])
    renderProject()

    expect(await screen.findByText('ANALYSIS FAILED')).toBeInTheDocument()
    expect(screen.getByText(/last run that did complete/)).toBeInTheDocument()
    // The failure is not showing figures of its own.
    expect(screen.queryByText('WITHIN TOLERANCE')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Show the last completed analysis/ }))

    expect(await screen.findByText('EARLIER RUN')).toBeInTheDocument()
    const node = await screen.findByText('WITHIN TOLERANCE')
    expect(within(node.closest('article') as HTMLElement).getByText('54.8%')).toBeInTheDocument()
    // Still plainly a failed run, with the earlier figures labelled as earlier.
    expect(screen.getByText('ANALYSIS FAILED')).toBeInTheDocument()
  })

  it('prefers the newer of the saved copies and says which it used', async () => {
    // The API holds a newer run than Firebase: the page shows the newer one.
    getProjectAnalysisRuns.mockResolvedValue([asSaved({
      ...completedRun,
      startedAt: '2026-12-01T09:00:00+00:00', completedAt: '2026-12-01T09:10:00+00:00',
      metrics: { ...metrics, deviatingRegions: 2 },
    }, 'older')])
    pointCloud.analysis.mockResolvedValue(completedRun)
    renderProject()

    const node = await screen.findByText('DEVIATING REGIONS')
    expect(within(node.closest('article') as HTMLElement).getByText('16')).toBeInTheDocument()
    expect(screen.getByText('FROM THE API')).toBeInTheDocument()
  })
})
