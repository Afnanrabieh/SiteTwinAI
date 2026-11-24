// Centralized REST client for the independently running FastAPI backend.
import type { Analysis, Project, ProjectCreate, UploadReceipt } from '../types/project'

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
  uploadDesign: (projectId: string, file: File) => {
    const form = new FormData(); form.append('file', file)
    return request<UploadReceipt>(`/api/projects/${projectId}/uploads/design`, { method: 'POST', body: form })
  },
  uploadAsBuilt: (projectId: string, file: File) => {
    const form = new FormData(); form.append('file', file)
    return request<UploadReceipt>(`/api/projects/${projectId}/uploads/as-built`, { method: 'POST', body: form })
  },
  startAnalysis: (projectId: string) =>
    request<Analysis>(`/api/projects/${projectId}/analysis`, { method: 'POST' }),
  getAnalysis: (projectId: string) => request<Analysis>(`/api/projects/${projectId}/analysis`),
}
