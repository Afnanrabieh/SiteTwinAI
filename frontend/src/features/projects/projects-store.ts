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

export function createProject(
  input: Pick<Project, 'name' | 'client' | 'location' | 'level'> & { files?: Project['files'] },
): Project {
  const project: Project = {
    ...input,
    id: `demo-${Date.now().toString(36)}`,
    code: `ST-${Math.floor(100 + Math.random() * 900)}`,
    updatedAt: 'Just now',
    status: 'Pending',
    deviations: 0,
    maxDeviationMm: 0,
    conformance: 0,
    points: 0,
    registrationRms: 0,
    files: input.files ?? [],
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
