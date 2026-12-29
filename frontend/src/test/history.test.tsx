// History / Reports shows one card per project, never one per pipeline execution.
//
// The checks: a project with many run documents (registration attempts, repeated deviation
// runs, a failed analysis) gets one card summarised from its newest completed measurement;
// its earlier completed measurements are listed once each under it; no project's runs leak
// into another's card; and a saved report is offered as "View report" while a run without
// one offers "Generate report".
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { getProjects } from '../features/projects/projects-store'
import type { FirebaseProjectRecord } from '../features/projects/firebase-projects'
import type { SyncedAnalysisRun, SyncedRun } from '../features/projects/firebase-runs'
import type { AnalysisMetrics, ArchivedRunListing, DeviationSummary } from '../types/project'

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

const { getFirebaseOverview, deleteProject, pointCloud } = vi.hoisted(() => ({
  getFirebaseOverview: vi.fn(),
  deleteProject: vi.fn(),
  pointCloud: { runs: vi.fn() },
}))

vi.mock('../features/projects/firebase-runs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../features/projects/firebase-runs')>()),
  getFirebaseOverview,
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { status = 0 },
  api: { pointCloud, deleteProject },
  artifactUrl: {
    report: (datasetId: string, runId: string, reportId: string) => `/api/pointcloud/${datasetId}/runs/${runId}/reports/${reportId}`,
  },
}))

function project(id: string, name: string): FirebaseProjectRecord {
  return {
    id, name, code: '', client: 'Client', location: 'Site', level: 'L1',
    updatedAt: '2026-12-01T09:00:00Z', createdAt: '2026-12-01T09:00:00Z',
    status: 'Pending', deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0,
    files: [
      { kind: 'Design model', name: 'design.ply', size: '1 MB', storedName: 'design.ply' },
      { kind: 'As-built scan', name: 'scan.ply', size: '1 MB', storedName: 'as_built.ply' },
    ],
    uploadStatus: 'uploaded', lastAnalysisStatus: null, lastAnalysisAt: null,
  }
}

function analysis(projectId: string, runId: string, at: string, status: SyncedAnalysisRun['status'], m: AnalysisMetrics | null = null): SyncedAnalysisRun {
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

function registrationRun(projectId: string, id: string, at: string, improved: boolean): SyncedRun {
  return {
    id, stage: 'registration', projectId, datasetId: projectId, completedAt: at, syncedAt: at, artifacts: [],
    method: 'fpfh', before: { fitness: 0.3 } as never, after: { fitness: improved ? 0.9 : 0.1 } as never,
    verdict: { improved } as never, movement: { rotationDegrees: 2, translationMeters: 0.1 },
  } as SyncedRun
}

const listing = (runId: string, reports: string[]): ArchivedRunListing => ({
  runId, kind: 'deviation', projectId: 'p-05', completedAt: '2026-12-25T19:23:34Z', files: {} as never,
  reports: reports.map((reportId) => ({
    reportId, runId, datasetId: 'p-05', generatedAt: '2026-12-25T20:00:00Z', sizeBytes: 900000, filename: `${reportId}.pdf`,
  })),
})

function renderHistory() {
  return render(<MemoryRouter initialEntries={['/reports']}><App /></MemoryRouter>)
}

const card = (title: string) => screen.getByRole('heading', { name: title }).closest('article') as HTMLElement
const figure = (scope: HTMLElement, label: string) =>
  within(scope).getByText(label).closest('div')!.querySelector('dd')!.textContent

describe('history page', () => {
  beforeEach(() => {
    localStorage.clear()
    getFirebaseOverview.mockReset()
    pointCloud.runs.mockReset()
    deleteProject.mockReset()
  })

  it('shows one card per project, built from its newest completed measurement', async () => {
    getFirebaseOverview.mockResolvedValue({
      projects: [project('p-05', '05'), project('p-04', '04')],
      runs: [
        registrationRun('p-05', 'reg-1', '2026-12-23T08:00:00Z', false),
        registrationRun('p-05', 'reg-2', '2026-12-23T08:10:00Z', true),
        registrationRun('p-05', 'reg-3', '2026-12-25T19:20:00Z', true),
        deviationRun('p-05', 'dev-old', '2026-12-23T08:36:00Z', 0, 78.27),
        deviationRun('p-05', 'dev-new', '2026-12-25T19:23:34Z', 0, 78.27),
        analysis('p-05', 'an-failed', '2026-12-25T21:00:00Z', 'failed'),
        deviationRun('p-04', 'dev-04a', '2026-12-19T12:00:00Z', 4, 5.35),
        deviationRun('p-04', 'dev-04b', '2026-12-23T08:36:00Z', 0, 96.76),
      ],
    })
    pointCloud.runs.mockImplementation(async (datasetId: string) =>
      datasetId === 'p-05' ? [listing('dev-new', ['report-20261225T200000000000Z', 'report-20261225T190000000000Z'])] : [])
    renderHistory()

    expect(await screen.findByRole('heading', { name: 'Project 05' })).toBeInTheDocument()
    expect(screen.getAllByRole('article')).toHaveLength(2)

    const five = card('Project 05')
    expect(figure(five, 'Within tolerance')).toBe('78.3%')
    expect(figure(five, 'Deviating regions')).toBe('0')
    expect(await within(five).findByRole('link', { name: /View report/ })).toHaveAttribute(
      'href', '/api/pointcloud/p-05/runs/dev-new/reports/report-20261225T200000000000Z',
    )
    expect(figure(five, 'Saved reports')).toBe('2')
    // The earlier deviation run is listed once; registration attempts are not entries at all.
    expect(within(five).getByText('Earlier analyses').querySelector('span')?.textContent).toBe('1')
    expect(within(five).getAllByRole('listitem')).toHaveLength(1)
    expect(within(five).getByText(/A later attempt failed during registration/)).toBeInTheDocument()
    expect(screen.queryByText(/reg-1|reg-2|reg-3/)).not.toBeInTheDocument()

    // Project 04's card holds only Project 04's figures.
    const four = card('Project 04')
    expect(figure(four, 'Within tolerance')).toBe('96.8%')
    expect(figure(four, 'Saved reports')).toBe('0')
    // Neither of its runs has a report yet: the card and its one earlier run each offer one.
    expect(within(four).getAllByRole('button', { name: /Generate report/ })).toHaveLength(2)
    expect(within(four).getAllByRole('listitem')).toHaveLength(1)
    expect(within(four).queryByRole('link', { name: /View report/ })).not.toBeInTheDocument()
  })

  it('says when the reports cannot be listed instead of showing zero', async () => {
    getFirebaseOverview.mockResolvedValue({
      projects: [project('p-04', '04')],
      runs: [deviationRun('p-04', 'dev-04b', '2026-12-23T08:36:00Z', 0, 96.76)],
    })
    pointCloud.runs.mockRejectedValue(new Error('offline'))
    renderHistory()

    expect(await screen.findByText(/saved reports cannot be listed right now/)).toBeInTheDocument()
    expect(figure(card('Project 04'), 'Saved reports')).toBe('—')
  })

  it('deletes a project only after confirmation, then re-reads Firestore', async () => {
    getFirebaseOverview.mockResolvedValueOnce({ projects: [project('p-05', '05'), project('p-04', '04')], runs: [] })
    getFirebaseOverview.mockResolvedValue({ projects: [project('p-04', '04')], runs: [] })
    pointCloud.runs.mockResolvedValue([])
    deleteProject.mockResolvedValue({ projectId: 'p-05', deletedRuns: 0 })
    renderHistory()

    fireEvent.click(await screen.findByRole('button', { name: 'Delete Project 05' }))
    expect(deleteProject).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Delete permanently' }))

    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Project 05' })).not.toBeInTheDocument())
    expect(await screen.findByRole('heading', { name: 'Project 04' })).toBeInTheDocument()
    expect(deleteProject).toHaveBeenCalledExactlyOnceWith('p-05', 'session-token')
    expect(getFirebaseOverview).toHaveBeenCalledTimes(2)
    expect(getProjects().map((item) => item.id)).toEqual(['p-04'])
  })

  it('keeps the project and says why when it could not be deleted', async () => {
    getFirebaseOverview.mockResolvedValue({ projects: [project('p-05', '05')], runs: [] })
    pointCloud.runs.mockResolvedValue([])
    deleteProject.mockRejectedValue(new Error('Firebase could not be reached'))
    renderHistory()

    fireEvent.click(await screen.findByRole('button', { name: 'Delete Project 05' }))
    fireEvent.click(screen.getByRole('button', { name: 'Delete permanently' }))

    expect(await screen.findByText('Firebase could not be reached')).toBeInTheDocument()
    expect(card('Project 05')).toBeInTheDocument()
    expect(getProjects().map((item) => item.id)).toEqual(['p-05'])
  })

  it('shows an error, not an empty history, when Firestore cannot be read', async () => {
    getFirebaseOverview.mockRejectedValue(new Error('permission-denied'))
    renderHistory()

    expect(await screen.findByText(/permission-denied/)).toBeInTheDocument()
    expect(screen.queryAllByRole('article')).toHaveLength(0)
  })
})
