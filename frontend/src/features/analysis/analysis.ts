import type { Project, ProjectSeverity } from '../projects/projects'

export interface Anomaly {
  id: string
  element: string
  location: string
  distanceMm: number
  severity: ProjectSeverity
  x: number
  y: number
}

export interface AnalysisDemo {
  projectId: string
  isDemo: true
  anomalies: Anomaly[]
  maxDeviationMm: number
  meanDeviationMm: number
  distribution: { label: string; count: number; color: string }[]
  conformanceByElement: { label: string; value: number }[]
}

const elementNames = ['Column C-04', 'Slab S-07', 'Core wall W-02', 'Beam B-11', 'Column C-08', 'Slab S-03', 'Facade F-12', 'Beam B-06']
const severityFor = (distance: number): ProjectSeverity =>
  distance >= 40 ? 'Critical' : distance >= 25 ? 'Major' : 'Minor'

function seededNumber(seed: number): number {
  const value = Math.sin(seed * 127.1 + 311.7) * 43758.5453
  return value - Math.floor(value)
}

export function getDemoAnalysis(project: Project): AnalysisDemo {
  const count = project.deviations || 8
  const seed = [...project.id].reduce((sum, character) => sum + character.charCodeAt(0), 0)
  const anomalies = Array.from({ length: Math.min(count, 24) }, (_, index) => {
    const maxDeviation = project.maxDeviationMm || 42
    const distanceMm = index === 0
      ? maxDeviation
      : Math.round(15 + seededNumber(seed + index) * Math.max(0, maxDeviation - 15))
    return {
      id: `DV-${String(index + 1).padStart(3, '0')}`,
      element: elementNames[index % elementNames.length],
      location: `${project.level} · Grid ${String.fromCharCode(65 + (index % 6))}${index + 2}`,
      distanceMm,
      severity: severityFor(distanceMm),
      x: 10 + seededNumber(seed + index * 2 + 11) * 78,
      y: 12 + seededNumber(seed + index * 3 + 29) * 72,
    }
  })

  return {
    projectId: project.id,
    isDemo: true,
    anomalies,
    maxDeviationMm: Math.max(...anomalies.map((item) => item.distanceMm)),
    meanDeviationMm: Number((anomalies.reduce((sum, item) => sum + item.distanceMm, 0) / anomalies.length).toFixed(1)),
    distribution: [
      { label: 'Minor · 15–24 mm', count: anomalies.filter((item) => item.severity === 'Minor').length, color: '#91a89b' },
      { label: 'Major · 25–39 mm', count: anomalies.filter((item) => item.severity === 'Major').length, color: '#dd8451' },
      { label: 'Critical · 40+ mm', count: anomalies.filter((item) => item.severity === 'Critical').length, color: '#bb5546' },
    ],
    conformanceByElement: [
      { label: 'Columns', value: 98 },
      { label: 'Slabs', value: 96 },
      { label: 'Core walls', value: 99 },
      { label: 'Beams', value: 95 },
      { label: 'Facade', value: 97 },
    ],
  }
}

export function severityRank(severity: ProjectSeverity): number {
  return { Minor: 1, Major: 2, Critical: 3 }[severity]
}
