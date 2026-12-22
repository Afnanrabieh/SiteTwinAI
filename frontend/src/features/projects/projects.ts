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
   * The point-cloud workspace this project's files were uploaded into. Optional: demo
   * projects and records created before uploads existed have none, and the workspace
   * derives the same id from the project id through `toDatasetId`.
   */
  datasetId?: string
  uploadStatus?: ProjectUploadStatus
  /** ISO timestamp of creation. `updatedAt` stays a display string for compatibility. */
  createdAt?: string
}

const demoFiles = (code: string): ProjectFile[] => [
  { name: `${code.toLowerCase()}_design.ifc`, size: '24.8 MB', kind: 'Design model' },
  { name: `${code.toLowerCase()}_scan.ply`, size: '186.2 MB', kind: 'As-built scan' },
]

export const demoProjects: Project[] = [
  { id: 'prj-1042', name: 'North Tower Expansion', code: 'NT-042', client: 'Meridian Construction', location: 'Chicago, IL', level: 'Level 07', updatedAt: 'Today, 10:42 AM', status: 'Completed', deviations: 18, maxDeviationMm: 42, conformance: 96.8, points: 2_480_000, registrationRms: 4.2, files: demoFiles('NT-042') },
  { id: 'prj-1038', name: 'Riverside Medical Center', code: 'RM-038', client: 'Northline Group', location: 'Portland, OR', level: 'Level 03', updatedAt: 'Today, 9:18 AM', status: 'Processing', deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0, files: demoFiles('RM-038') },
  { id: 'prj-1035', name: 'Harbor Point Residences', code: 'HP-035', client: 'Atlas Developments', location: 'Boston, MA', level: 'Level 12', updatedAt: 'Yesterday', status: 'Completed', deviations: 7, maxDeviationMm: 28, conformance: 98.2, points: 1_940_000, registrationRms: 3.8, files: demoFiles('HP-035') },
  { id: 'prj-1031', name: 'Civic Arts Pavilion', code: 'CA-031', client: 'Cityworks Studio', location: 'Austin, TX', level: 'Level 01', updatedAt: 'Yesterday', status: 'Pending', deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0, files: demoFiles('CA-031') },
  { id: 'prj-1029', name: 'Westfield Logistics Hub', code: 'WL-029', client: 'Westfield Partners', location: 'Denver, CO', level: 'Level 02', updatedAt: 'Nov 17, 2026', status: 'Completed', deviations: 12, maxDeviationMm: 35, conformance: 97.1, points: 3_120_000, registrationRms: 5.1, files: demoFiles('WL-029') },
  { id: 'prj-1024', name: 'Juniper Tech Campus', code: 'JT-024', client: 'Juniper Systems', location: 'San Jose, CA', level: 'Level 04', updatedAt: 'Nov 16, 2026', status: 'Completed', deviations: 4, maxDeviationMm: 21, conformance: 99.1, points: 1_680_000, registrationRms: 3.4, files: demoFiles('JT-024') },
  { id: 'prj-1020', name: 'Union Station Renewal', code: 'US-020', client: 'Metro Infrastructure', location: 'Seattle, WA', level: 'Concourse', updatedAt: 'Nov 15, 2026', status: 'Failed', deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0, files: demoFiles('US-020') },
  { id: 'prj-1018', name: 'Pine Street Offices', code: 'PS-018', client: 'Cobalt Real Estate', location: 'New York, NY', level: 'Level 09', updatedAt: 'Nov 14, 2026', status: 'Completed', deviations: 9, maxDeviationMm: 31, conformance: 97.9, points: 2_060_000, registrationRms: 4.6, files: demoFiles('PS-018') },
  { id: 'prj-1015', name: 'Lakeside Research Lab', code: 'LR-015', client: 'Evergreen Labs', location: 'Madison, WI', level: 'Level 02', updatedAt: 'Nov 13, 2026', status: 'Completed', deviations: 3, maxDeviationMm: 17, conformance: 99.4, points: 1_230_000, registrationRms: 2.9, files: demoFiles('LR-015') },
  { id: 'prj-1011', name: 'Market Hall Redevelopment', code: 'MH-011', client: 'Old Town Collective', location: 'Philadelphia, PA', level: 'Level 01', updatedAt: 'Nov 12, 2026', status: 'Pending', deviations: 0, maxDeviationMm: 0, conformance: 0, points: 0, registrationRms: 0, files: demoFiles('MH-011') },
  { id: 'prj-1008', name: 'Cedar Creek School', code: 'CC-008', client: 'Public Works District', location: 'Minneapolis, MN', level: 'Level 02', updatedAt: 'Nov 11, 2026', status: 'Completed', deviations: 6, maxDeviationMm: 26, conformance: 98.6, points: 1_470_000, registrationRms: 3.6, files: demoFiles('CC-008') },
  { id: 'prj-1003', name: 'Foundry Lofts', code: 'FL-003', client: 'Brickline Living', location: 'Detroit, MI', level: 'Level 05', updatedAt: 'Nov 09, 2026', status: 'Completed', deviations: 11, maxDeviationMm: 38, conformance: 96.4, points: 1_850_000, registrationRms: 4.9, files: demoFiles('FL-003') },
]

export const formatPoints = (points: number) => new Intl.NumberFormat('en-US').format(points)
export const formatDeviation = (millimeters: number) => `${millimeters.toFixed(0)} mm`
