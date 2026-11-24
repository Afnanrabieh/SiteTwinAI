// Shared frontend contracts mirror the backend schemas.
export interface Project {
  id: string
  name: string
  site: string
  description: string
  createdAt: string
  hasDesignUpload: boolean
  hasAsBuiltUpload: boolean
}
export interface ProjectCreate {
  name: string
  site: string
  description?: string
}
export interface UploadReceipt {
  projectId: string
  kind: 'design' | 'as-built'
  filename: string
  sizeBytes: number
  stored: false
  note: string
}

export type AnalysisStatus = 'queued' | 'processing' | 'completed' | 'failed'
export type DeviationSeverity = 'low' | 'medium' | 'high' | 'critical'

export interface Deviation {
  id: string
  distanceMeters: number
  severity: DeviationSeverity
  position: [number, number, number]
}

export interface Analysis {
  id: string
  projectId: string
  status: AnalysisStatus
  createdAt: string
  deviations: Deviation[]
}
