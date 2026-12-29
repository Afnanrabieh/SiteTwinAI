// Stage 3 and Stage 4 pages: what they show, and what they refuse to show.
//
// The point of these checks is that the pages report the backend's measurements and
// nothing else: a run that made the alignment worse is called out rather than presented
// as a success, a stage with no run shows no figures, and a region keeps the wording the
// deviation module wrote for it.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { labelledRegions } from '../features/pointcloud/stages'
import type { DeviationResult, RegistrationResult } from '../types/project'

afterEach(cleanup)

vi.mock('../features/auth/auth', () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
  useAuth: () => ({
    session: { token: 't', user: { id: 'firebase:uid-1', name: 'Maya Levin', email: 'maya@example.com', initials: 'ML', provider: 'email' } },
    isLoading: false, login: vi.fn(), signup: vi.fn(), googleLogin: vi.fn(), logout: vi.fn(),
  }),
}))

vi.mock('../components/workspace/PointCloudViewer', () => ({
  default: ({ clouds, stages }: { clouds: unknown[]; stages: { stage: string; available: boolean }[] }) => (
    <div data-testid="viewer">
      {clouds.length} clouds
      {stages.map((option) => (
        <span key={option.stage} data-testid={`stage-${option.stage}`}>{option.available ? 'available' : 'unavailable'}</span>
      ))}
    </div>
  ),
}))

const { pointCloud } = vi.hoisted(() => ({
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
  },
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { status = 0 },
  api: { pointCloud },
  artifactUrl: {
    deviationHeatmap: (id: string) => `/api/pointcloud/${id}/deviation/heatmap`,
    deviationClusters: (id: string) => `/api/pointcloud/${id}/deviation/clusters`,
  },
}))

const bounds = { min: [0, 0, 0], max: [4, 3, 2.8], dimensions: [4, 3, 2.8] }
const input = {
  kind: 'design' as const, filename: 'design.ply', storedName: 'design.ply', sizeBytes: 480148,
  storedAt: '2026-12-15T10:29:33+00:00', source: 'sample' as const, valid: true, pointCount: 20000,
  bounds, hasColors: false, hasNormals: false, error: null,
}
const dataset = {
  kind: 'design' as const, sourceFile: 'design.ply', processedFile: 'design_processed.ply',
  downsampledFile: 'design_downsampled.ply', sourceUnit: 'm' as const, outputUnit: 'm' as const,
  originalPoints: 20000, downsampledPoints: 12783, finalPoints: 12328,
  downsamplingReductionPercent: 36.085, outliersRemoved: 455, outlierRemovalPercent: 3.5595,
  totalReductionPercent: 38.36, boundsBefore: bounds, boundsAfter: bounds,
  timingsSeconds: { voxel_downsample: 0.1976 }, hasColors: false, hasNormals: false, warnings: [],
}
const preprocessing = {
  datasetId: 'prj-001', status: 'completed' as const, completedAt: '2026-12-15T10:30:00+00:00',
  schemaVersion: '1.0', open3dVersion: '0.19.0', alignment: 'not performed', totalSeconds: 0.688,
  parameters: { voxelSize: 0.05, nbNeighbors: 20, stdRatio: 2, designUnit: 'm' as const, asBuiltUnit: 'm' as const, outputUnit: 'm' as const },
  datasets: [dataset, { ...dataset, kind: 'as-built' as const, sourceFile: 'as_built.ply', processedFile: 'as_built_processed.ply', finalPoints: 13479 }],
}

const registration: RegistrationResult = {
  datasetId: 'prj-001', status: 'completed', completedAt: '2026-12-15T10:35:00+00:00',
  method: 'gravity', open3dVersion: '0.19.0',
  parameters: { evaluationDistance: 0.05, coarseVoxel: 0.1, wallOffsetDegrees: 1, ambiguousMargin: 0.05 },
  source: { kind: 'as-built', file: 'as_built_processed.ply', points: 13479, downsampledPoints: 12944 },
  target: { kind: 'design', file: 'design_processed.ply', points: 12328, downsampledPoints: 11800 },
  before: { fitness: 0.8512, inlierRmse: 0.0241, correspondences: 11471 },
  after: { fitness: 0.9663, inlierRmse: 0.0173, correspondences: 13025 },
  steps: [
    { label: 'Yaw 0°', yawDegrees: 0, fitness: 0.9663, inlierRmse: 0.0173, correspondences: 13025, scanMatchedPercent: 96.6, designCoveredPercent: 100, selected: true },
    { label: 'Yaw 180°', yawDegrees: 180, fitness: 0.8851, inlierRmse: 0.029, correspondences: 11930, scanMatchedPercent: 88.5, designCoveredPercent: 92.5, selected: false },
    { label: 'Yaw 90°', yawDegrees: 90, fitness: 0.4451, inlierRmse: 0.0294, correspondences: 5999, scanMatchedPercent: 44.5, designCoveredPercent: 47.2, selected: false },
  ],
  verdict: { improved: true, fitnessChange: 0.1151, rmseChange: -0.0068, ambiguous: false, marginToSecond: 0.0812 },
  transformation: [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
  movement: { rotationDegrees: 0.4, translationMeters: 0.021 },
  alignedFile: 'aligned_source.ply', transformationFile: 'transformation.npy',
  timingsSeconds: { align: 4.21 }, totalSeconds: 4.26,
  firebase: {
    synced: false,
    reason: 'Not signed in with a Firebase account, so there is no Firebase user to store this run under.',
    documentPath: null, artifacts: [], syncedAt: null,
  },
}

const deviation: DeviationResult = {
  datasetId: 'prj-001', status: 'completed', completedAt: '2026-12-15T10:40:00+00:00',
  parameters: { thresholdM: 0.05, objectDistanceM: 0.3, missingDistanceM: 0.15, voxelSize: 0.02, eps: 0.1, minPoints: 30, minRegionPoints: 150 },
  summary: {
    scanPointsAnalyzed: 577887, designPoints: 286550, thresholdM: 0.05,
    withinTolerancePercent: 54.7558, structuralDeviationPercent: 10.4371, objectPointsPercent: 34.8069,
    meanAbsDeviationM: 0.2901, medianAbsDeviationM: 0.0315, p95AbsDeviationM: 1.0958,
    deviatingRegions: 16, objectRegions: 5, notObservedRegions: 8,
    designPointsInScannedArea: 166316, designPointsNotObservedPercent: 32.3901,
  },
  regions: [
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
  ],
  designFile: 'design_processed.ply', alignedFile: 'aligned_source.ply',
  reportFile: 'deviation_report.json', clustersFile: 'deviation_clusters.csv',
  heatmapFile: 'deviation_heatmap.html',
  timingsSeconds: { analysis: 3.1, outputs: 1.2 }, totalSeconds: 4.3,
  firebase: null,
}

const baseState = {
  datasetId: 'prj-001', moduleAvailable: true, ready: true,
  registrationAvailable: true, registrationMethods: ['gravity', 'fpfh'], deviationAvailable: true,
  inputs: { design: input, asBuilt: { ...input, kind: 'as-built' as const, filename: 'as_built.ply' } },
  preprocessing, registration: null, deviation: null,
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('registration page', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  it('reports the fitness the service measured before and after aligning', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration })
    renderAt('/projects/prj-001/point-cloud/registration')

    expect(await screen.findByText(/Completed/)).toBeInTheDocument()

    // These values repeat in the candidate table, so each is read from its own tile.
    const tile = (label: string) => {
      const article = screen.getAllByText(label)
        .map((node) => node.closest('article'))
        .find((node): node is HTMLElement => node !== null)
      return within(article as HTMLElement)
    }
    expect(tile('FITNESS BEFORE').getByText('85.1%')).toBeInTheDocument()
    expect(tile('FITNESS BEFORE').getByText(/11,471 points already matched/)).toBeInTheDocument()
    expect(tile('FITNESS AFTER').getByText('96.6%')).toBeInTheDocument()
    expect(tile('INLIER RMSE').getByText('0.017 m')).toBeInTheDocument()
    expect(tile('INLIER RMSE').getByText(/was 0\.024 m/)).toBeInTheDocument()
    expect(tile('SCAN MOVED').getByText('0.4°')).toBeInTheDocument()
    // The alignment helped, so no warning is shown.
    expect(screen.queryByText(/fits worse than no alignment/)).not.toBeInTheDocument()
  })

  it('shows every candidate orientation and marks the one it kept', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration })
    renderAt('/projects/prj-001/point-cloud/registration')

    // The page renders the candidates first, then the transformation matrix.
    const [candidates] = await screen.findAllByRole('table')
    const table = within(candidates)
    const kept = within(table.getByRole('row', { name: /Yaw 0°/ }))
    expect(kept.getByText('kept')).toBeInTheDocument()
    expect(kept.getByText('13,025')).toBeInTheDocument()
    expect(kept.getByText('100.0%')).toBeInTheDocument()

    const rejected = within(table.getByRole('row', { name: /Yaw 90°/ }))
    expect(rejected.getByText('5,999')).toBeInTheDocument()
    expect(rejected.getByText('47.2%')).toBeInTheDocument()
    expect(rejected.queryByText('kept')).not.toBeInTheDocument()
  })

  it('says plainly when the alignment fits worse than no alignment', async () => {
    pointCloud.state.mockResolvedValue({
      ...baseState,
      registration: {
        ...registration,
        method: 'fpfh' as const,
        before: { fitness: 0.9669, inlierRmse: 0.0171, correspondences: 13033 },
        after: { fitness: 0.3285, inlierRmse: 0.0295, correspondences: 4428 },
        verdict: { improved: false, fitnessChange: -0.6384, rmseChange: 0.0124, ambiguous: false, marginToSecond: null },
        movement: { rotationDegrees: 23.3, translationMeters: 0.71 },
      },
    })
    renderAt('/projects/prj-001/point-cloud/registration')

    expect(await screen.findByText(/fits worse than no alignment/)).toBeInTheDocument()
    expect(screen.getByText(/fitness fell from 96\.7% to 32\.9%/)).toBeInTheDocument()
  })

  it('warns when two orientations scored too close to separate', async () => {
    pointCloud.state.mockResolvedValue({
      ...baseState,
      registration: { ...registration, verdict: { ...registration.verdict, ambiguous: true, marginToSecond: 0.012 } },
    })
    renderAt('/projects/prj-001/point-cloud/registration')

    expect(await screen.findByText('Orientation is ambiguous')).toBeInTheDocument()
    expect(screen.getByText(/leads the runner-up by only 1\.2%/)).toBeInTheDocument()
  })

  it('reports that a run was not stored in Firebase, and why', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration })
    renderAt('/projects/prj-001/point-cloud/registration')

    expect(await screen.findByText('Not saved to Firebase')).toBeInTheDocument()
    expect(screen.getByText(/no Firebase user to store this run under/)).toBeInTheDocument()
  })

  it('asks for preprocessing before offering to align anything', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, preprocessing: null })
    renderAt('/projects/prj-001/point-cloud/registration')

    expect(await screen.findByText('Not run yet')).toBeInTheDocument()
    expect(screen.getByText(/Registration runs on the preprocessed clouds/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Run registration/ })).toBeDisabled()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})

describe('deviation page', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  it('reports the measured summary for the run', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration, deviation })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText(/Completed/)).toBeInTheDocument()
    expect(screen.getByText('54.8%')).toBeInTheDocument()
    expect(screen.getByText('10.4%')).toBeInTheDocument()
    expect(screen.getByText('34.8%')).toBeInTheDocument()
    expect(screen.getByText('16')).toBeInTheDocument()
    expect(screen.getByText(/577,887 scan points compared/)).toBeInTheDocument()
  })

  it('keeps each region description exactly as the module wrote it', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration, deviation })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText('Wall moved about 23 cm inward into the room')).toBeInTheDocument()
    const row = within(screen.getByRole('row', { name: /Wall moved about/ }))
    expect(row.getByText('Major')).toBeInTheDocument()
    expect(row.getByText('Extra or displaced material')).toBeInTheDocument()
    expect(row.getByText(/9,331 points/)).toBeInTheDocument()
    // 0.195 m reported as centimetres, and described by direction rather than by sign.
    expect(row.getByText('19.5 cm')).toBeInTheDocument()
    expect(row.getByText('into the room')).toBeInTheDocument()
  })

  it('links to the heatmap and the region table the run wrote', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration, deviation })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByRole('link', { name: /Open deviation heatmap/ }))
      .toHaveAttribute('href', '/api/pointcloud/prj-001/deviation/heatmap')
    expect(screen.getByRole('link', { name: /Download region table/ }))
      .toHaveAttribute('href', '/api/pointcloud/prj-001/deviation/clusters')
  })

  it('warns that regions measured against a bad alignment describe the alignment', async () => {
    pointCloud.state.mockResolvedValue({
      ...baseState,
      registration: { ...registration, verdict: { ...registration.verdict, improved: false } },
      deviation,
    })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText(/describes that bad alignment, not the building/)).toBeInTheDocument()
  })

  it('asks for registration before comparing anything', async () => {
    pointCloud.state.mockResolvedValue(baseState)
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText('Not run yet')).toBeInTheDocument()
    expect(screen.getByText(/Run registration first/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Run deviation detection/ })).toBeDisabled()
  })

  it('does not read a close match as a missing result', async () => {
    pointCloud.state.mockResolvedValue({
      ...baseState,
      registration,
      deviation: {
        ...deviation,
        regions: [],
        summary: { ...deviation.summary, withinTolerancePercent: 96.7558, deviatingRegions: 0 },
      },
    })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText(/that is a close match rather than a missing result/)).toBeInTheDocument()
  })
})

describe('deviation clustering', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  const clustered: DeviationResult = {
    ...deviation,
    sampling: { designSpacingM: 0.047, scanSpacingM: 0.045, designFilled: true, objectsAdapted: true },
    clustering: { structuralPoints: 12438, groupedPoints: 2262, ungroupedPoints: 10176 },
  }

  it('separates the points in regions from the scattered ones', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration, deviation: clustered })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText(/2,262 of 12,438 points/)).toHaveTextContent(/other 10,176 are scattered/)
  })

  it('does not call a poor match with no regions a close one', async () => {
    pointCloud.state.mockResolvedValue({
      ...baseState,
      registration,
      deviation: { ...clustered, regions: [], summary: { ...deviation.summary, withinTolerancePercent: 51.9, deviatingRegions: 0 } },
    })
    renderAt('/projects/prj-001/point-cloud/deviation')

    expect(await screen.findByText(/This is not a close match/)).toBeInTheDocument()
    expect(screen.queryByText(/that is a close match/)).not.toBeInTheDocument()
  })

  it('leaves the minimum region size to the backend unless one is typed', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration, deviation: clustered })
    renderAt('/projects/prj-001/point-cloud/deviation')

    const field = await screen.findByPlaceholderText('Auto')
    expect(field).toHaveValue(null)
    fireEvent.change(field, { target: { value: '80' } })
    expect(field).toHaveValue(80)
    fireEvent.change(field, { target: { value: '' } })
    expect(field).toHaveValue(null)
  })

  it('labels structural deviations before larger regions of other kinds', () => {
    const unseen = Array.from({ length: 20 }, (_, index) => ({
      ...deviation.regions[1], id: 100 + index, type: 'not_observed_in_scan' as const, points: 90000 - index,
    }))
    const labels = labelledRegions([...unseen, deviation.regions[0]])
    expect(labels).toHaveLength(15)
    expect(labels[0].id).toBe(4)
  })
})

describe('3D viewer with an alignment', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  it('offers the aligned stage once registration has produced it', async () => {
    pointCloud.state.mockResolvedValue({ ...baseState, registration })
    renderAt('/projects/prj-001/point-cloud/viewer')

    expect(await screen.findByTestId('stage-aligned')).toHaveTextContent('available')
  })
})
