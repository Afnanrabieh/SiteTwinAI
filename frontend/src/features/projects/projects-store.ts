import { demoProjects, type Project } from './projects'

const STORAGE_KEY = 'sitetwin.demo-projects.v1'

function readProjects(): Project[] {
  const saved = localStorage.getItem(STORAGE_KEY)
  if (!saved) return [...demoProjects]
  const parsed: unknown = JSON.parse(saved)
  if (!Array.isArray(parsed)) throw new Error('Saved demo projects have an invalid format.')
  return parsed as Project[]
}

export function getProjects(): Project[] {
  return readProjects()
}

export function getProject(id: string): Project | undefined {
  return readProjects().find((project) => project.id === id)
}

/**
 * Create and store a project record.
 *
 * `id` may be supplied by the caller. The New Project form needs it before the record
 * exists, because the dataset id is derived from it and the files are uploaded first:
 * nothing is written here until the backend has confirmed them, so a failed upload
 * leaves no project behind. Omitting it keeps the original generated id.
 */
export function createProject(
  input: Pick<Project, 'name' | 'client' | 'location' | 'level'>
    & Partial<Pick<Project, 'id' | 'datasetId' | 'uploadStatus' | 'createdAt'>>
    & { files?: Project['files'] },
): Project {
  const project: Project = {
    ...input,
    id: input.id ?? `demo-${Date.now().toString(36)}`,
    code: `ST-${Math.floor(100 + Math.random() * 900)}`,
    updatedAt: 'Just now',
    status: 'Pending',
    deviations: 0,
    maxDeviationMm: 0,
    conformance: 0,
    points: 0,
    registrationRms: 0,
    files: input.files ?? [],
    createdAt: input.createdAt ?? new Date().toISOString(),
  }
  const projects = [project, ...readProjects()]
  localStorage.setItem(STORAGE_KEY, JSON.stringify(projects))
  return project
}

export function saveProject(project: Project): void {
  const projects = readProjects()
  const index = projects.findIndex((item) => item.id === project.id)
  if (index >= 0) projects[index] = project
  else projects.unshift(project)
  localStorage.setItem(STORAGE_KEY, JSON.stringify(projects))
}
