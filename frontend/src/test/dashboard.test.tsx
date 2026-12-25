// The dashboard shows only what the user's Firestore data holds.
//
// These checks pin down three things: no sample project, activity or figure can reach
// the page; every metric is calculated from run documents (latest completed run per
// project); and an empty or unreadable account says so instead of showing numbers.
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { summarizeDashboard } from '../features/projects/dashboard-summary'
import { getProjects } from '../features/projects/projects-store'
import type { FirebaseProjectRecord } from '../features/projects/firebase-projects'
import type { SyncedAnalysisRun, SyncedRun } from '../features/projects/firebase-runs'
import type { AnalysisMetrics, DatasetState, DeviationSummary } from '../types/project'

afterEach(cleanup)

vi.mock('../features/auth/auth', () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
  useAuth: () => ({
    session: {
      token: 'session-token',
      user: { id: 'firebase:uid-1', name: 'Test Engineer', email: 'test@example.com', initials: 'TE', provider: 'email' },
    },
    isLoading: false,
    login: vi.fn(),
    signup: vi.fn(),
    googleLogin: vi.fn(),
    logout: vi.fn(),
  }),
}))

const { getFirebaseOverview, pointCloud } = vi.hoisted(() => ({
  getFirebaseOverview: vi.fn(),
  pointCloud: { state: vi.fn() },
}))

vi.mock('../features/projects/firebase-runs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../features/projects/firebase-runs')>()),
  getFirebaseOverview,
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { status = 0 },
  api: { pointCloud },
  artifactUrl: {},
}))

function project(id: string, name: string, overrides: Partial<FirebaseProjectRecord> = {}): FirebaseProjectRecord {
  return {
    id, name, code: '', client: 'Client', location: 'Site', level: 'L1',
    updatedAt: '2026-12-01T09:00:00Z', createdAt: '2026-12-01T09:00:00Z',
    status: 'Pending', deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0,
    files: [
      { kind: 'Design model', name: 'design.ply', size: '1 MB', storedName: 'design.ply' },
      { kind: 'As-built scan', name: 'scan.ply', size: '1 MB', storedName: 'as_built.ply' },
    ],
    uploadStatus: 'uploaded', lastAnalysisStatus: null, lastAnalysisAt: null,
    ...overrides,
  }
}

const metrics = (deviatingRegions: number, withinTolerancePercent: number, registrationImproved = true): AnalysisMetrics => ({
  toleranceM: 0.03, withinTolerancePercent, structuralDeviationPercent: 100 - withinTolerancePercent,
  meanDeviationMm: 9, medianDeviationMm: 6, p95DeviationMm: 25, maxDeviationMm: 60,
  deviatingRegions, objectRegions: 2, notObservedRegions: 1,
  scanPointsAnalyzed: 1000, designPoints: 1000, pointsCompared: 2000,
  registrationMethod: 'gravity', registrationFitnessBefore: 0.2, registrationFitnessAfter: 0.9,
  registrationRmseMm: 8, registrationImproved,
})

function analysis(projectId: string, runId: string, at: string, status: SyncedAnalysisRun['status'], m: AnalysisMetrics | null): SyncedAnalysisRun {
  return {
    id: runId, stage: 'analysis', runId, projectId, datasetId: projectId, status,
    startedAt: at, completedAt: status === 'running' ? null : at, totalSeconds: 10, stages: [],
    failedStage: status === 'failed' ? 'registration' : null, error: status === 'failed' ? 'did not converge' : null,
    metrics: status === 'completed' ? m : null, regions: [], parameters: null, references: [], artifacts: [],
    regionsTruncated: false, syncedAt: at,
  }
}

function deviationRun(projectId: string, id: string, at: string, deviatingRegions: number, withinTolerancePercent: number): SyncedRun {
  const summary: DeviationSummary = {
    scanPointsAnalyzed: 1000, designPoints: 1000, thresholdM: 0.05, withinTolerancePercent,
    structuralDeviationPercent: 100 - withinTolerancePercent, objectPointsPercent: 0,
    meanAbsDeviationM: 0.01, medianAbsDeviationM: 0.01, p95AbsDeviationM: 0.04,
    deviatingRegions, objectRegions: 0, notObservedRegions: 0,
    designPointsInScannedArea: 900, designPointsNotObservedPercent: 10,
  }
  return {
    id, stage: 'deviation', projectId, datasetId: projectId, completedAt: at, syncedAt: at, artifacts: [],
    summary, parameters: {} as never, regionCount: deviatingRegions, regionsTruncated: false,
  }
}

const datasetState = (overrides: Partial<DatasetState> = {}): DatasetState => ({
  datasetId: 'p-alpha', moduleAvailable: true, registrationAvailable: true, registrationMethods: ['gravity'],
  deviationAvailable: true, inputs: { design: null, asBuilt: null }, ready: true,
  preprocessing: null, registration: null, deviation: null, ...overrides,
})

const FICTIONAL = [
  'North Tower Expansion', 'Riverside Medical Center', 'Harbor Point Residences', 'Civic Arts Pavilion',
  'Maya Levin', 'Daniel Wu', 'Recent activity', 'FIREBASE METRICS', '3D visualization',
  'illustrative', 'Not built yet',
]

function renderDashboard() {
  return render(<MemoryRouter initialEntries={['/']}><App /></MemoryRouter>)
}

const statValue = (label: string) =>
  (screen.getByText(label).closest('.stat-card') as HTMLElement).querySelector('strong')!.textContent

describe('dashboard calculations', () => {
  it('counts only the latest completed measurement of each project', () => {
    const summary = summarizeDashboard(
      [project('a', 'Alpha'), project('b', 'Beta'), project('c', 'Gamma')],
      [
        analysis('a', 'a-old', '2026-12-02T10:00:00Z', 'completed', metrics(9, 80)),
        analysis('a', 'a-new', '2026-12-05T10:00:00Z', 'completed', metrics(4, 90)),
        analysis('a', 'a-failed', '2026-12-06T10:00:00Z', 'failed', null),
        deviationRun('b', 'b-dev', '2026-12-03T10:00:00Z', 3, 70),
      ],
    )
    expect(summary.metrics).toEqual({
      totalProjects: 3,
      scansAnalyzed: 2,
      completedRuns: 3,
      deviationsDetected: 7, // 4 from Alpha's newest completed run + 3 from Beta
      averageConformance: 80, // (90 + 70) / 2
    })
    // The newest attempt is the failed one, and it is reported as failed.
    expect(summary.latest).toMatchObject({ runId: 'a-failed', status: 'failed', result: null })
    expect(summary.projects[0].project.id).toBe('a')
    expect(summary.projects.find((item) => item.project.id === 'c')?.latestResult).toBeNull()
  })

  it('reports no deviation figure, rather than zero, when nothing has been measured', () => {
    const summary = summarizeDashboard(
      [project('a', 'Alpha')],
      [analysis('a', 'running', '2026-12-02T10:00:00Z', 'running', null)],
    )
    expect(summary.metrics.scansAnalyzed).toBe(0)
    expect(summary.metrics.deviationsDetected).toBeNull()
    expect(summary.metrics.averageConformance).toBeNull()
  })

  it('does not believe figures on a run that is not completed', () => {
    const run = analysis('a', 'x', '2026-12-02T10:00:00Z', 'failed', null)
    run.metrics = metrics(50, 10)
    const summary = summarizeDashboard([project('a', 'Alpha')], [run])
    expect(summary.metrics.deviationsDetected).toBeNull()
  })
})

describe('dashboard page', () => {
  beforeEach(() => {
    localStorage.clear()
    getFirebaseOverview.mockReset()
    pointCloud.state.mockReset().mockResolvedValue(datasetState())
  })

  it('shows an empty state and no sample data for an account with no projects', async () => {
    getFirebaseOverview.mockResolvedValue({ projects: [], runs: [] })
    renderDashboard()

    expect(await screen.findByText('No projects yet')).toBeInTheDocument()
    expect(screen.getByText(/Your projects will appear here once you create your first project/)).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /Create New Project/ })[0]).toHaveAttribute('href', '/new-project')
    expect(screen.getByText('No analysis yet')).toBeInTheDocument()
    expect(statValue('Total projects')).toBe('0')
    expect(statValue('Scans analyzed')).toBe('0')
    expect(statValue('Deviations detected')).toBe('—')
    expect(statValue('Avg. conformance')).toBe('—')
    for (const text of FICTIONAL) expect(screen.queryByText(new RegExp(text))).not.toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /point-cloud section/i })).not.toBeInTheDocument()
  })

  it('lists the user’s own projects and the figures their runs measured', async () => {
    getFirebaseOverview.mockResolvedValue({
      projects: [project('p-alpha', 'Alpha Hall'), project('p-beta', 'Beta Annex', { files: [], uploadStatus: 'none' })],
      runs: [analysis('p-alpha', 'run-1', '2026-12-10T10:00:00Z', 'completed', metrics(5, 92.5, false))],
    })
    pointCloud.state.mockResolvedValue(datasetState({
      preprocessing: {} as never,
      registration: { verdict: { improved: true } } as never,
    }))
    renderDashboard()

    expect(await screen.findByRole('link', { name: 'Open Alpha Hall' })).toHaveAttribute('href', '/projects/p-alpha')
    expect(screen.getByRole('link', { name: 'Open Beta Annex' })).toHaveAttribute('href', '/projects/p-beta')
    expect(statValue('Total projects')).toBe('2')
    expect(statValue('Scans analyzed')).toBe('1')
    expect(statValue('Deviations detected')).toBe('5')
    expect(statValue('Avg. conformance')).toBe('92.5%')

    // Latest analysis is the run's own figures, with the registration warning surfaced.
    const latest = screen.getByRole('complementary', { name: 'Latest analysis' })
    expect(within(latest).getByText('Alpha Hall')).toBeInTheDocument()
    expect(within(latest).getByText(/Registration fitted worse than no alignment/)).toBeInTheDocument()
    expect(within(latest).getByRole('link', { name: /Open detailed results/ })).toHaveAttribute('href', '/projects/p-alpha')

    // The workflow points at the most recently active project and reflects its stages.
    expect(screen.getByRole('link', { name: 'Registration: Completed' })).toHaveAttribute('href', '/projects/p-alpha/point-cloud/registration')
    expect(screen.getByRole('link', { name: 'Deviation Detection: Available' })).toHaveAttribute('href', '/projects/p-alpha/point-cloud/deviation')
    expect(screen.getByRole('link', { name: 'Clustering: Needs previous stage' })).toHaveAttribute('href', '/projects/p-alpha/point-cloud/deviation')
    expect(screen.getByRole('link', { name: /Continue working/ })).toHaveAttribute('href', '/projects/p-alpha/point-cloud')
    expect(screen.getByRole('link', { name: /Open 3D viewer/ })).toHaveAttribute('href', '/projects/p-alpha/point-cloud/viewer')
    expect(pointCloud.state).toHaveBeenCalledWith('p-alpha')

    // Firestore projects are cached locally, so the project pages can open them.
    expect(getProjects().map((item) => item.id).sort()).toEqual(['p-alpha', 'p-beta'])
    for (const text of FICTIONAL) expect(screen.queryByText(new RegExp(text))).not.toBeInTheDocument()
  })

  it('shows an error and no figures when Firestore cannot be read', async () => {
    getFirebaseOverview.mockRejectedValue(new Error('Missing or insufficient permissions.'))
    renderDashboard()

    expect(await screen.findByRole('alert')).toHaveTextContent('Missing or insufficient permissions.')
    for (const label of ['Total projects', 'Scans analyzed', 'Deviations detected', 'Avg. conformance']) {
      expect(statValue(label)).toBe('—')
    }
    expect(screen.queryByText('No projects yet')).not.toBeInTheDocument()
    for (const text of FICTIONAL) expect(screen.queryByText(new RegExp(text))).not.toBeInTheDocument()
  })
})

describe('local project store', () => {
  it('starts empty and drops the sample records earlier versions saved', () => {
    localStorage.clear()
    expect(getProjects()).toEqual([])
    localStorage.setItem('sitetwin.demo-projects.v1', JSON.stringify([
      { ...project('prj-1042', 'North Tower Expansion'), uploadStatus: undefined, datasetId: undefined },
      project('mine-1', 'My Real Project'),
    ]))
    expect(getProjects().map((item) => item.name)).toEqual(['My Real Project'])
    expect(localStorage.getItem('sitetwin.demo-projects.v1')).not.toContain('North Tower')
  })
})

