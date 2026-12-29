// Centralized REST client for the independently running FastAPI backend.
import type {
  AnalysisOptions,
  AnalysisRun,
  ArchivedFileRole,
  ArchivedRun,
  ArchivedRunListing,
  CloudKind,
  CloudStage,
  DatasetState,
  DeviationOptions,
  DeviationResult,
  PreprocessingOptions,
  PreprocessingResult,
  Project,
  ProjectCreate,
  RegistrationOptions,
  RegistrationResult,
  ReportEntry,
  ReportProject,
  UploadReceipt,
} from '../types/project'

const API_BASE_URL = import.meta.env.DEV
  ? ''
  : import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001'

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export type AuthUser = {
  id: string
  name: string
  email: string
  initials: string
  provider: 'email' | 'google'
}

export type AuthSession = {
  token: string
  user: AuthUser
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init)
  } catch {
    throw new ApiError('Could not reach the SiteTwin API. Start FastAPI on http://127.0.0.1:8001 and try again.', 0)
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail =
      typeof body === 'object' && body !== null && 'detail' in body
        ? String(body.detail)
        : response.status === 502 || response.status === 503
          ? 'The SiteTwin API is unavailable. Check that FastAPI is running on http://127.0.0.1:8001.'
          : response.statusText || 'The request failed.'
    throw new ApiError(detail, response.status)
  }
  return response.json() as Promise<T>
}

async function failure(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null)
  const detail =
    typeof body === 'object' && body !== null && 'detail' in body
      ? String(body.detail)
      : response.statusText || 'The request failed.'
  return new ApiError(detail, response.status)
}

// Point-cloud bytes are fetched here too, so every call to FastAPI stays in this module.
async function requestBuffer(path: string): Promise<ArrayBuffer> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { headers: { Accept: 'application/octet-stream' } })
  } catch {
    throw new ApiError('Could not reach the SiteTwin API. Start FastAPI on http://127.0.0.1:8001 and try again.', 0)
  }
  if (!response.ok) throw await failure(response)
  return response.arrayBuffer()
}

const datasetPath = (datasetId: string) => `/api/pointcloud/${encodeURIComponent(datasetId)}`

/**
 * A run is published to the signed-in user's Firebase project by the backend, which
 * needs to know who is asking. Sending no token is allowed: the run still happens and
 * reports in its `firebase` status that nothing was stored.
 */
function runHeaders(token?: string): HeadersInit {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  return headers
}

/** The backend serves these as files rather than JSON, so the browser opens them directly. */
export const artifactUrl = {
  deviationHeatmap: (datasetId: string) => `${API_BASE_URL}${datasetPath(datasetId)}/deviation/heatmap`,
  deviationClusters: (datasetId: string) => `${API_BASE_URL}${datasetPath(datasetId)}/deviation/clusters`,
  runFile: (datasetId: string, runId: string, role: ArchivedFileRole) =>
    `${API_BASE_URL}${datasetPath(datasetId)}/runs/${encodeURIComponent(runId)}/files/${role}`,
  report: (datasetId: string, runId: string, reportId: string) =>
    `${API_BASE_URL}${datasetPath(datasetId)}/runs/${encodeURIComponent(runId)}/reports/${encodeURIComponent(reportId)}`,
}

export const api = {
  firebaseLogin: (idToken: string) =>
    request<AuthSession>('/api/auth/firebase', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: idToken }),
    }),
  signup: (name: string, email: string, password: string) =>
    request<AuthSession>('/api/auth/signup', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, email, password }),
    }),
  login: (email: string, password: string) =>
    request<AuthSession>('/api/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }),
    }),
  googleLogin: (idToken: string) =>
    request<AuthSession>('/api/auth/google', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id_token: idToken }),
    }),
  currentUser: (token: string) =>
    request<{ user: AuthUser }>('/api/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    }),
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (project: ProjectCreate) =>
    request<Project>('/api/projects', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(project),
    }),
  /** Permanently deletes the project: its files, reports, runs and Firestore document. */
  deleteProject: (projectId: string, token: string) =>
    request<{ projectId: string; deletedRuns: number }>(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'DELETE', headers: { Authorization: `Bearer ${token}` },
    }),
  uploadDesign: (projectId: string, file: File) => {
    const form = new FormData(); form.append('file', file)
    return request<UploadReceipt>(`/api/projects/${projectId}/uploads/design`, { method: 'POST', body: form })
  },
  uploadAsBuilt: (projectId: string, file: File) => {
    const form = new FormData(); form.append('file', file)
    return request<UploadReceipt>(`/api/projects/${projectId}/uploads/as-built`, { method: 'POST', body: form })
  },
  // Stage 1 and 2 of the processing pipeline: stored inputs and real preprocessing runs.
  pointCloud: {
    state: (datasetId: string) => request<DatasetState>(datasetPath(datasetId)),
    loadSample: (datasetId: string) =>
      request<DatasetState>(`${datasetPath(datasetId)}/inputs/sample`, { method: 'POST' }),
    uploadInput: (datasetId: string, kind: CloudKind, file: File) => {
      const form = new FormData(); form.append('file', file)
      return request<DatasetState>(`${datasetPath(datasetId)}/inputs/${kind}`, { method: 'POST', body: form })
    },
    clear: (datasetId: string) => request<DatasetState>(datasetPath(datasetId), { method: 'DELETE' }),
    runPreprocessing: (datasetId: string, options: PreprocessingOptions) =>
      request<PreprocessingResult>(`${datasetPath(datasetId)}/preprocessing`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(options),
      }),
    cloud: (datasetId: string, kind: CloudKind, stage: CloudStage) =>
      requestBuffer(`${datasetPath(datasetId)}/clouds/${kind}?stage=${stage}`),

    // Stage 3: alignment of the preprocessed scan onto the preprocessed design.
    registration: (datasetId: string) =>
      request<RegistrationResult>(`${datasetPath(datasetId)}/registration`),
    runRegistration: (datasetId: string, options: RegistrationOptions, token?: string) =>
      request<RegistrationResult>(`${datasetPath(datasetId)}/registration`, {
        method: 'POST', headers: runHeaders(token), body: JSON.stringify(options),
      }),

    // Stage 4: deviation detection against the aligned scan.
    deviation: (datasetId: string) =>
      request<DeviationResult>(`${datasetPath(datasetId)}/deviation`),
    runDeviation: (datasetId: string, options: DeviationOptions, token?: string) =>
      request<DeviationResult>(`${datasetPath(datasetId)}/deviation`, {
        method: 'POST', headers: runHeaders(token), body: JSON.stringify(options),
      }),

    // All three stages in order, as one recorded run. This is what the project page's
    // analysis button calls; the per-stage endpoints above remain what the workspace
    // pages use. A run already in flight for this dataset is refused with 409 rather
    // than started twice.
    // Archived runs: one completed run's own figures, heatmap and saved reports. A run
    // recorded before archiving is matched by its completion time and adopted only when
    // the files on disk still reproduce it.
    runs: (datasetId: string) => request<ArchivedRunListing[]>(`${datasetPath(datasetId)}/runs`),
    archivedRun: (datasetId: string, runId: string, match: { completedAt?: string; projectId?: string } = {}) => {
      const query = new URLSearchParams(
        Object.entries(match).filter((entry): entry is [string, string] => Boolean(entry[1])),
      ).toString()
      return request<ArchivedRun>(`${datasetPath(datasetId)}/runs/${encodeURIComponent(runId)}${query ? `?${query}` : ''}`)
    },
    heatmapCloud: (datasetId: string, runId: string) =>
      requestBuffer(`${datasetPath(datasetId)}/runs/${encodeURIComponent(runId)}/files/heatmapCloud`),
    createReport: (datasetId: string, runId: string, project: ReportProject) =>
      request<ReportEntry>(`${datasetPath(datasetId)}/runs/${encodeURIComponent(runId)}/reports`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ project }),
      }),

    analysis: (datasetId: string) => request<AnalysisRun>(`${datasetPath(datasetId)}/analysis`),
    runAnalysis: (datasetId: string, options: AnalysisOptions, token?: string) =>
      request<AnalysisRun>(`${datasetPath(datasetId)}/analysis`, {
        method: 'POST', headers: runHeaders(token), body: JSON.stringify(options),
      }),
  },
}
