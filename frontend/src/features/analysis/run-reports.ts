// One completed run's archived files and reports, as the backend keeps them.
//
// A run is addressed by its id, which is also its Firestore document id. Runs recorded
// before runs had ids are matched by their completion time and adopted by the backend
// only when the files still on disk reproduce them, so a heatmap or report shown here is
// always that run's own.
import { useEffect, useState } from 'react'
import { api, ApiError, artifactUrl } from '../../services/api'
import { decodeCloud, type DecodedCloud } from '../pointcloud/point-cloud'
import type { Project } from '../projects/projects'
import type { ArchivedRun, ReportEntry, ReportProject } from '../../types/project'

export interface RunAddress {
  datasetId: string
  runId: string
  /** For a run recorded before archiving: its completion time, to match the files on disk. */
  completedAt?: string
  projectId?: string
}

export function describeError(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message
  return error instanceof Error ? error.message : fallback
}

/** The project details printed on a report. Metadata only; measurements come from the run. */
export function reportProject(project: Pick<Project, 'id' | 'name'> & Partial<Project> | null | undefined, fallbackId: string): ReportProject {
  return {
    id: project?.id ?? fallbackId,
    name: project?.name || undefined,
    code: project?.code || undefined,
    client: project?.client || undefined,
    location: project?.location || undefined,
    level: project?.level || undefined,
  }
}

/** Generate a new report for one archived run and open it. Earlier reports are kept. */
export async function generateAndOpenReport(address: RunAddress, project: ReportProject): Promise<ReportEntry> {
  // Opening the tab before awaiting keeps it from being blocked as a pop-up.
  const tab = typeof window !== 'undefined' ? window.open('', '_blank') : null
  try {
    await api.pointCloud.archivedRun(address.datasetId, address.runId, { completedAt: address.completedAt, projectId: address.projectId })
    const entry = await api.pointCloud.createReport(address.datasetId, address.runId, project)
    const url = artifactUrl.report(address.datasetId, address.runId, entry.reportId)
    if (tab) tab.location.href = url
    return entry
  } catch (error: unknown) {
    tab?.close()
    throw error
  }
}

export interface ArchivedRunState {
  run: ArchivedRun | null
  loading: boolean
  error: string | null
  reload: () => void
}

export function useArchivedRun(address: RunAddress | null): ArchivedRunState {
  const key = address ? [address.datasetId, address.runId, address.completedAt ?? '', address.projectId ?? ''].join('|') : ''
  const [state, setState] = useState<{ key: string; run: ArchivedRun | null; error: string | null }>({ key: '', run: null, error: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!address) return undefined
    let active = true
    api.pointCloud.archivedRun(address.datasetId, address.runId, { completedAt: address.completedAt, projectId: address.projectId })
      .then((run) => { if (active) setState({ key, run, error: null }) })
      .catch((error: unknown) => { if (active) setState({ key, run: null, error: describeError(error, 'Could not read this run.') }) })
    return () => { active = false }
    // `key` captures every field of the address.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt])

  const fresh = state.key === key && key !== ''
  return {
    run: fresh ? state.run : null,
    loading: Boolean(address) && !fresh,
    error: fresh ? state.error : null,
    reload: () => setAttempt((value) => value + 1),
  }
}

export function useHeatmapCloud(run: ArchivedRun | null): { cloud: DecodedCloud | null; loading: boolean; error: string | null } {
  const key = run && run.files.heatmapCloud ? `${run.datasetId}|${run.runId}` : ''
  const [state, setState] = useState<{ key: string; cloud: DecodedCloud | null; error: string | null }>({ key: '', cloud: null, error: null })

  useEffect(() => {
    if (!key || !run) return undefined
    let active = true
    api.pointCloud.heatmapCloud(run.datasetId, run.runId)
      .then((buffer) => { if (active) setState({ key, cloud: decodeCloud(buffer), error: null }) })
      .catch((error: unknown) => { if (active) setState({ key, cloud: null, error: describeError(error, 'Could not load the heatmap cloud.') }) })
    return () => { active = false }
    // `key` identifies the run.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  const fresh = state.key === key && key !== ''
  return { cloud: fresh ? state.cloud : null, loading: Boolean(key) && !fresh, error: fresh ? state.error : null }
}
