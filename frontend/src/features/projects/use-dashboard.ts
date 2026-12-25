// Loads what the dashboard shows: the signed-in user's Firestore projects and runs, and
// the backend's dataset state for the project they worked on most recently.
//
// There is no fallback. When Firestore cannot be read the dashboard says so and shows no
// figures; it never substitutes sample records for the ones it could not load.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { toDatasetId } from '../pointcloud/point-cloud'
import type { DatasetState } from '../../types/project'
import { summarizeDashboard, type DashboardSummary, type ProjectSummary } from './dashboard-summary'
import { cacheProjects } from './projects-store'

export type DashboardStatus = 'loading' | 'ready' | 'error' | 'signed-out'

export interface DashboardData {
  status: DashboardStatus
  error: string | null
  summary: DashboardSummary | null
  /** The most recently active project, which the workflow and Continue action point at. */
  current: ProjectSummary | null
  /** Undefined while loading, null when the API could not report it. */
  dataset: DatasetState | null | undefined
  reload: () => void
}

export function useDashboard(userId: string | undefined): DashboardData {
  const firebaseUser = userId?.startsWith('firebase:') ? userId : undefined
  const [status, setStatus] = useState<Exclude<DashboardStatus, 'signed-out'>>('loading')
  const [error, setError] = useState<string | null>(null)
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [dataset, setDataset] = useState<DatasetState | null | undefined>(undefined)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!firebaseUser) return undefined
    let active = true
    import('./firebase-runs')
      .then(({ getFirebaseOverview }) => getFirebaseOverview(firebaseUser))
      .then(({ projects, runs }) => {
        if (!active) return
        // The project pages read the local copy, so a project created on another machine
        // has to be in it before its row can be opened.
        try { cacheProjects(projects) } catch { /* the dashboard still shows what it read */ }
        const next = summarizeDashboard(projects, runs)
        setSummary(next)
        setStatus('ready')
        const current = next.projects[0]
        if (!current) {
          setDataset(null)
          return
        }
        setDataset(undefined)
        api.pointCloud.state(toDatasetId(current.project.id))
          .then((state) => { if (active) setDataset(state) })
          .catch(() => { if (active) setDataset(null) })
      })
      .catch((cause: unknown) => {
        if (!active) return
        setError(cause instanceof Error ? cause.message : 'Unknown error.')
        setStatus('error')
      })
    return () => { active = false }
  }, [firebaseUser, attempt])

  const reload = useCallback(() => {
    setStatus('loading')
    setError(null)
    setAttempt((value) => value + 1)
  }, [])

  return {
    status: firebaseUser ? status : 'signed-out',
    error,
    summary,
    current: summary?.projects[0] ?? null,
    dataset,
    reload,
  }
}
