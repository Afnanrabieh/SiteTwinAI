import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import type { CloudInput, PreprocessingDataset, PreprocessingResult } from '../types/project'

afterEach(cleanup)

vi.mock('../features/auth/auth', () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
  useAuth: () => ({
    session: { token: 't', user: { id: 'u', name: 'Maya Levin', email: 'maya@example.com', initials: 'ML', provider: 'email' } },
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

vi.mock('../components/workspace/CloudComparison', () => ({
  default: ({ panes }: { panes: { stage: string; caption: string; unavailable?: string }[] }) => (
    <div data-testid="comparison">
      {panes.map((pane) => (
        <div key={pane.stage} data-testid={`pane-${pane.stage}`}>{pane.unavailable ?? pane.caption}</div>
      ))}
    </div>
  ),
}))

const bounds = { min: [0, 0, 0], max: [4, 3, 2.8], dimensions: [4, 3, 2.8] }
const designInput: CloudInput = {
  kind: 'design', filename: 'design.ply', storedName: 'design.ply', sizeBytes: 480148,
  storedAt: '2026-12-15T10:29:33+00:00', source: 'sample', valid: true, pointCount: 20000,
  bounds, hasColors: false, hasNormals: false, error: null,
}
const designDataset: PreprocessingDataset = {
  kind: 'design', sourceFile: 'design.ply', processedFile: 'design_processed.ply',
  downsampledFile: 'design_downsampled.ply',
  sourceUnit: 'm', outputUnit: 'm', originalPoints: 20000, downsampledPoints: 12783, finalPoints: 12328,
  downsamplingReductionPercent: 36.085, outliersRemoved: 455, outlierRemovalPercent: 3.5595,
  totalReductionPercent: 38.36, boundsBefore: bounds, boundsAfter: bounds,
  timingsSeconds: { voxel_downsample: 0.1976 }, hasColors: false, hasNormals: false,
  warnings: ['Units are explicitly supplied by the user and cannot be verified from coordinates.'],
}
const asBuiltDataset: PreprocessingDataset = {
  ...designDataset,
  kind: 'as-built', sourceFile: 'as_built.ply', processedFile: 'as_built_processed.ply',
  downsampledFile: 'as_built_downsampled.ply',
  originalPoints: 20300, downsampledPoints: 13719, finalPoints: 13479,
  downsamplingReductionPercent: 32.4187, outliersRemoved: 240, outlierRemovalPercent: 1.7494,
  totalReductionPercent: 33.6059,
}
const result: PreprocessingResult = {
  datasetId: 'prj-001', status: 'completed', completedAt: '2026-12-15T10:30:00+00:00',
  schemaVersion: '1.0', open3dVersion: '0.19.0', alignment: 'not performed', totalSeconds: 0.688,
  parameters: { voxelSize: 0.05, nbNeighbors: 20, stdRatio: 2, designUnit: 'm', asBuiltUnit: 'm', outputUnit: 'm' },
  datasets: [designDataset, asBuiltDataset],
}

const loadedState = {
  datasetId: 'prj-001', moduleAvailable: true, ready: true,
  registrationAvailable: true, registrationMethods: ['gravity', 'fpfh'], deviationAvailable: true,
  inputs: { design: designInput, asBuilt: { ...designInput, kind: 'as-built' as const, filename: 'as_built.ply', pointCount: 20300 } },
  preprocessing: result, registration: null, deviation: null,
}

// Hoisted so the module factory below can reach the same spies the tests configure.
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

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('point cloud data input page', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  it('reports an empty dataset instead of inventing results', async () => {
    pointCloud.state.mockResolvedValue({
      ...loadedState, ready: false,
      inputs: { design: null, asBuilt: null }, preprocessing: null,
    })
    renderAt('/projects/prj-001/point-cloud')

    expect(await screen.findByText('Waiting for a readable pair')).toBeInTheDocument()
    expect(screen.getAllByText('Not loaded')).toHaveLength(2)
    expect(screen.queryByTestId('viewer')).not.toBeInTheDocument()
  })

  it('shows which input failed to decode', async () => {
    pointCloud.state.mockResolvedValue({
      ...loadedState, ready: false,
      inputs: {
        design: { ...designInput, valid: false, pointCount: null, bounds: null, error: 'broken.ply: Point cloud is empty or could not be decoded' },
        asBuilt: null,
      },
      preprocessing: null,
    })
    renderAt('/projects/prj-001/point-cloud')

    expect(await screen.findByText('Unreadable')).toBeInTheDocument()
    expect(screen.getByText(/Point cloud is empty or could not be decoded/)).toBeInTheDocument()
  })

  it('continues to preprocessing from the data input page', async () => {
    pointCloud.state.mockResolvedValue(loadedState)
    renderAt('/projects/prj-001/point-cloud')

    const next = await screen.findByRole('link', { name: /Continue to preprocessing/ })
    expect(next).toHaveAttribute('href', '/projects/prj-001/point-cloud/preprocessing')
    fireEvent.click(next)
    expect(await screen.findByRole('button', { name: /Run preprocessing/i })).toBeInTheDocument()
    expect(screen.queryByText(/404/)).not.toBeInTheDocument()
  })

  it('offers every pipeline stage as navigation', async () => {
    pointCloud.state.mockResolvedValue(loadedState)
    renderAt('/projects/prj-001/point-cloud')

    const nav = within(await screen.findByRole('navigation', { name: 'Pipeline stages' }))
    expect(nav.getByText('Data input')).toBeInTheDocument()
    expect(nav.getByText('Preprocessing')).toBeInTheDocument()
    expect(nav.getByText('Registration')).toBeInTheDocument()
    expect(nav.getByText('Deviation')).toBeInTheDocument()
    expect(nav.getByText('3D viewer')).toBeInTheDocument()
  })
})

describe('point cloud preprocessing page', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  it('renders the measured preprocessing result', async () => {
    pointCloud.state.mockResolvedValue(loadedState)
    renderAt('/projects/prj-001/point-cloud/preprocessing')

    expect(await screen.findByText(/Completed/)).toBeInTheDocument()
    // Counts and percentages come straight from the backend report.
    const table = within(screen.getByRole('table'))
    const designRow = within(table.getByRole('row', { name: /design\.ply/ }))
    expect(designRow.getByText('20,000')).toBeInTheDocument()
    expect(designRow.getByText('12,328')).toBeInTheDocument()
    expect(designRow.getByText(/455 outliers · 3\.56%/)).toBeInTheDocument()
    expect(designRow.getByText('−36.09%')).toBeInTheDocument()
    expect(designRow.getByText('38.36%')).toBeInTheDocument()

    const scanRow = within(table.getByRole('row', { name: /as_built\.ply/ }))
    expect(scanRow.getByText('13,479')).toBeInTheDocument()
    expect(scanRow.getByText('33.61%')).toBeInTheDocument()
    expect(screen.getByText(/registration not performed/)).toBeInTheDocument()
  })

  it('shows the before/after ladder and explains both operations', async () => {
    pointCloud.state.mockResolvedValue(loadedState)
    renderAt('/projects/prj-001/point-cloud/preprocessing')

    const heading = await screen.findByText('design.ply → design_processed.ply')
    const card = heading.closest('article')
    expect(card).not.toBeNull()
    const ladder = within(card as HTMLElement)
    // The intermediate count the module reported, between the two filters.
    expect(ladder.getByText('12,783')).toBeInTheDocument()
    expect(ladder.getByText(/7,217 points removed/)).toBeInTheDocument()
    expect(ladder.getByText(/455 points removed/)).toBeInTheDocument()
    expect(ladder.getByText('38.36%')).toBeInTheDocument()

    expect(screen.getByText('Voxel downsampling')).toBeInTheDocument()
    expect(screen.getByText('Statistical outlier removal')).toBeInTheDocument()
  })

  it('compares the stored cloud against the processed one', async () => {
    pointCloud.state.mockResolvedValue(loadedState)
    renderAt('/projects/prj-001/point-cloud/preprocessing')

    const comparison = within(await screen.findByTestId('comparison'))
    expect(comparison.getByTestId('pane-input')).toHaveTextContent('20,300 points · as_built.ply')
    expect(comparison.getByTestId('pane-processed')).toHaveTextContent('13,479 points · as_built_processed.ply')
  })

  it('waits for a run rather than drawing a comparison without one', async () => {
    pointCloud.state.mockResolvedValue({ ...loadedState, preprocessing: null })
    renderAt('/projects/prj-001/point-cloud/preprocessing')

    expect(await screen.findByText('Not run yet')).toBeInTheDocument()
    expect(screen.queryByTestId('comparison')).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})

describe('point cloud 3D viewer page', () => {
  beforeEach(() => { pointCloud.state.mockReset() })

  it('enables every stage once preprocessing has produced them', async () => {
    pointCloud.state.mockResolvedValue(loadedState)
    renderAt('/projects/prj-001/point-cloud/viewer')

    expect(await screen.findByTestId('stage-input')).toHaveTextContent('available')
    expect(screen.getByTestId('stage-downsampled')).toHaveTextContent('available')
    expect(screen.getByTestId('stage-processed')).toHaveTextContent('available')
    // Nothing has aligned the clouds yet, so that stage has no bytes to draw.
    expect(screen.getByTestId('stage-aligned')).toHaveTextContent('unavailable')
  })

  it('marks processed stages unavailable before a run', async () => {
    pointCloud.state.mockResolvedValue({ ...loadedState, preprocessing: null })
    renderAt('/projects/prj-001/point-cloud/viewer')

    expect(await screen.findByTestId('stage-input')).toHaveTextContent('available')
    expect(screen.getByTestId('stage-downsampled')).toHaveTextContent('unavailable')
    expect(screen.getByTestId('stage-processed')).toHaveTextContent('unavailable')
  })

  it('reports an unavailable voxel-only cloud instead of substituting another', async () => {
    pointCloud.state.mockResolvedValue({
      ...loadedState,
      preprocessing: {
        ...result,
        datasets: [{ ...designDataset, downsampledFile: null }, asBuiltDataset],
      },
    })
    renderAt('/projects/prj-001/point-cloud/viewer')

    expect(await screen.findByTestId('stage-downsampled')).toHaveTextContent('unavailable')
    expect(screen.getByTestId('stage-processed')).toHaveTextContent('available')
  })
})
