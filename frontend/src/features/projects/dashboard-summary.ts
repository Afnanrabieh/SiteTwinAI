// The dashboard's figures, derived from the projects and runs stored in Firestore.
//
// Nothing here measures anything. Every number is read from a run document the backend
// published after a processing module produced it; this file only selects which runs
// count and adds them up. A project with no completed run contributes nothing, and a
// figure with nothing behind it is null rather than zero.
import type { FirebaseProjectRecord } from './firebase-projects'
import { runTime, type SyncedRun } from './firebase-runs'

/**
 * One completed deviation measurement, from either kind of run that produces one: a whole
 * pipeline analysis, or a deviation stage run from the point-cloud workspace. Both carry
 * the same counts from `stage3_deviation.py`.
 */
export interface MeasuredResult {
  runId: string
  projectId: string
  kind: 'analysis' | 'deviation'
  completedAt: string
  /** Structural deviation regions (DBSCAN clusters beyond tolerance). Objects and unobserved surfaces are not included. */
  deviatingRegions: number
  objectRegions: number
  notObservedRegions: number
  withinTolerancePercent: number
  toleranceM: number
  /** Null for a stage run, which does not record the registration verdict alongside it. */
  registrationImproved: boolean | null
}

/** The newest analysis attempt of any outcome, for the Latest Analysis panel. */
export interface LatestAttempt {
  runId: string
  projectId: string
  kind: 'analysis' | 'deviation'
  status: 'running' | 'completed' | 'failed'
  at: string
  failedStage: string | null
  error: string | null
  result: MeasuredResult | null
}

export interface ProjectSummary {
  project: FirebaseProjectRecord
  hasDesign: boolean
  hasScan: boolean
  /** The newest completed measurement for this project, or null when it has none. */
  latestResult: MeasuredResult | null
  /** Every completed measurement, newest first, one per run document. */
  results: MeasuredResult[]
  /** The newest analysis attempt, which may be running or failed. */
  latestAttempt: LatestAttempt | null
  /** ISO timestamp of the most recent thing that happened to the project. */
  activityAt: string | null
  completedRuns: number
}

export interface DashboardMetrics {
  totalProjects: number
  /** Projects whose as-built scan has at least one completed deviation measurement. */
  scansAnalyzed: number
  /** Completed measurements of any age, across every project. */
  completedRuns: number
  /** Sum of `deviatingRegions` over the latest completed measurement of each project. Null when none exists. */
  deviationsDetected: number | null
  /** Mean of `withinTolerancePercent` over the same latest measurements. Null when none exists. */
  averageConformance: number | null
}

export interface DashboardSummary {
  metrics: DashboardMetrics
  /** Most recent activity first. */
  projects: ProjectSummary[]
  latest: LatestAttempt | null
}

function toResult(run: SyncedRun): MeasuredResult | null {
  if (run.stage === 'analysis') {
    if (run.status !== 'completed' || !run.metrics || !run.completedAt) return null
    return {
      runId: run.runId,
      projectId: run.projectId,
      kind: 'analysis',
      completedAt: run.completedAt,
      deviatingRegions: run.metrics.deviatingRegions,
      objectRegions: run.metrics.objectRegions,
      notObservedRegions: run.metrics.notObservedRegions,
      withinTolerancePercent: run.metrics.withinTolerancePercent,
      toleranceM: run.metrics.toleranceM,
      registrationImproved: run.metrics.registrationImproved,
    }
  }
  if (run.stage === 'deviation') {
    return {
      runId: run.id,
      projectId: run.projectId,
      kind: 'deviation',
      completedAt: run.completedAt,
      deviatingRegions: run.summary.deviatingRegions,
      objectRegions: run.summary.objectRegions,
      notObservedRegions: run.summary.notObservedRegions,
      withinTolerancePercent: run.summary.withinTolerancePercent,
      toleranceM: run.summary.thresholdM,
      registrationImproved: null,
    }
  }
  return null
}

function toAttempt(run: SyncedRun): LatestAttempt | null {
  if (run.stage === 'registration') return null
  if (run.stage === 'deviation') {
    return {
      runId: run.id, projectId: run.projectId, kind: 'deviation', status: 'completed',
      at: run.completedAt, failedStage: null, error: null, result: toResult(run),
    }
  }
  return {
    runId: run.runId,
    projectId: run.projectId,
    kind: 'analysis',
    status: run.status,
    at: runTime(run),
    failedStage: run.failedStage,
    error: run.error,
    result: toResult(run),
  }
}

const later = (a: string | null, b: string | null): string | null => (!a ? b : !b ? a : a > b ? a : b)

const hasFile = (project: FirebaseProjectRecord, kind: 'Design model' | 'As-built scan') =>
  project.files.some((file) => file.kind === kind && (Boolean(file.storedName) || project.uploadStatus === 'uploaded'))

/**
 * Summarise one user's Firestore data for the dashboard.
 *
 * Re-running an analysis on a project does not add to its deviation count: only each
 * project's newest completed measurement is counted, so the totals describe the current
 * state of every analysed scan rather than how many times it was analysed.
 */
export function summarizeDashboard(projects: FirebaseProjectRecord[], runs: SyncedRun[]): DashboardSummary {
  const newestFirst = [...runs].sort((a, b) => runTime(b).localeCompare(runTime(a)))

  const summaries = projects.map((project): ProjectSummary => {
    const own = newestFirst.filter((run) => run.projectId === project.id)
    const results = own.map(toResult).filter((item): item is MeasuredResult => item !== null)
    const attempts = own.map(toAttempt).filter((item): item is LatestAttempt => item !== null)
    const lastRun = own[0] ? runTime(own[0]) : null
    return {
      project,
      hasDesign: hasFile(project, 'Design model'),
      hasScan: hasFile(project, 'As-built scan'),
      latestResult: results[0] ?? null,
      results,
      latestAttempt: attempts[0] ?? null,
      activityAt: later(later(lastRun, project.updatedAt || null), project.createdAt ?? null),
      completedRuns: results.length,
    }
  }).sort((a, b) => (b.activityAt ?? '').localeCompare(a.activityAt ?? ''))

  const latestResults = summaries
    .map((item) => item.latestResult)
    .filter((item): item is MeasuredResult => item !== null)
  const known = new Set(projects.map((project) => project.id))
  const latest = newestFirst
    .filter((run) => known.has(run.projectId))
    .map(toAttempt)
    .find((item): item is LatestAttempt => item !== null) ?? null

  return {
    metrics: {
      totalProjects: projects.length,
      scansAnalyzed: latestResults.length,
      completedRuns: summaries.reduce((sum, item) => sum + item.completedRuns, 0),
      deviationsDetected: latestResults.length
        ? latestResults.reduce((sum, item) => sum + item.deviatingRegions, 0)
        : null,
      averageConformance: latestResults.length
        ? latestResults.reduce((sum, item) => sum + item.withinTolerancePercent, 0) / latestResults.length
        : null,
    },
    projects: summaries,
    latest,
  }
}
