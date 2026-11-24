import type { AnalysisDemo } from './analysis'
import type { Project } from '../projects/projects'
import { saveProject } from '../projects/projects-store'

const HISTORY_KEY = 'sitetwin.demo-report-history.v1'
const RESULTS_KEY = 'sitetwin.demo-analysis-results.v1'

interface DemoHistoryEntry {
  projectId: string
  createdAt: string
  label: string
}

interface SavedDemoResult extends DemoHistoryEntry {
  analysis: AnalysisDemo
}

function readHistory(key: string): DemoHistoryEntry[] {
  const value: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
  if (!Array.isArray(value)) throw new Error('Saved demo history has an invalid format.')
  return value
}

function readSavedResults(): SavedDemoResult[] {
  const value: unknown = JSON.parse(localStorage.getItem(RESULTS_KEY) ?? '[]')
  if (!Array.isArray(value)) throw new Error('Saved demo analysis has an invalid format.')
  return value
}

export async function generateReport(project: Project, analysis: AnalysisDemo): Promise<void> {
  const { createDemoReport } = await import('./report')
  createDemoReport(project, analysis)
  const saved = getReportHistory()
  saved.unshift({ projectId: project.id, createdAt: new Date().toISOString(), label: 'Demo report' })
  localStorage.setItem(HISTORY_KEY, JSON.stringify(saved.slice(0, 50)))
  saveProject({ ...project, status: 'Completed', updatedAt: 'Just now' })
}

export function saveDemoResults(project: Project, analysis: AnalysisDemo): void {
  const saved = readSavedResults()
  saved.unshift({
    projectId: project.id,
    createdAt: new Date().toISOString(),
    label: `${analysis.anomalies.length} simulated deviations`,
    analysis,
  })
  localStorage.setItem(RESULTS_KEY, JSON.stringify(saved.slice(0, 50)))
}

export async function redownloadDemoReport(project: Project): Promise<void> {
  const { createDemoReport } = await import('./report')
  const { getDemoAnalysis } = await import('./analysis')
  createDemoReport(project, getDemoAnalysis(project))
}

export function getReportHistory(): DemoHistoryEntry[] {
  return readHistory(HISTORY_KEY)
}

export function getSavedResults(): DemoHistoryEntry[] {
  return readSavedResults().map(({ analysis: _analysis, ...entry }) => entry)
}
