export type ProjectStatus = 'Completed' | 'Processing' | 'Pending' | 'Failed'
export type ProjectSeverity = 'Minor' | 'Major' | 'Critical'

export interface ProjectFile {
  /** The name the file had on the user's machine. */
  name: string
  /** Human-readable size, kept as a string for the records written before uploads existed. */
  size: string
  kind: 'Design model' | 'As-built scan' | 'Building image'
  /**
   * The name the backend gave the file inside the dataset workspace, once it has
   * genuinely been written to disk. Absent on a record whose file was never uploaded.
   */
  storedName?: string
  /** Exact byte count as the backend recorded it, when the file was uploaded. */
  sizeBytes?: number
}

/**
 * Whether this project's point clouds are actually on the server.
 *
 * `uploaded` is only ever set after the backend has confirmed both files; there is no
 * value meaning "in progress", because a project record is not written until the
 * uploads have finished.
 */
export type ProjectUploadStatus = 'uploaded' | 'none'

export interface Project {
  id: string
  name: string
  code: string
  client: string
  location: string
  level: string
  updatedAt: string
  status: ProjectStatus
  deviations: number
  maxDeviationMm: number
  conformance: number
  points: number
  registrationRms: number
  files: ProjectFile[]
  /**
   * The point-cloud workspace this project's files were uploaded into. Optional: records
   * created before uploads existed have none, and the workspace derives the same id from
   * the project id through `toDatasetId`.
   */
  datasetId?: string
  uploadStatus?: ProjectUploadStatus
  /** ISO timestamp of creation. `updatedAt` stays a display string for compatibility. */
  createdAt?: string
}

export const formatPoints = (points: number) => new Intl.NumberFormat('en-US').format(points)
