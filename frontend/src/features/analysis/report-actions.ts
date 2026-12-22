// Downloading a report for a completed run, and remembering that it was downloaded.
//
// The history kept here is a list of downloads, not a store of results: the results
// themselves live in Firestore under the run that produced them, and are read back from
// there. An entry records which run a report was made from, so the Reports page can
// offer it again without re-deriving any figure.
import type { Project } from '../projects/projects'
import type { ProjectAnalysis } from './project-analysis'

const HISTORY_KEY = 'sitetwin.report-history.v2'

export interface ReportHistoryEntry {
  projectId: string
  /** The run the report was made from, so it can be matched to a saved analysis. */
  runId: string
  createdAt: string
  label: string
}

function readHistory(): ReportHistoryEntry[] {
  const value: unknown = JSON.parse(localStorage.getItem(HISTORY_KEY) ?? '[]')
  if (!Array.isArray(value)) throw new Error('The saved report history has an invalid format.')
  return value as ReportHistoryEntry[]
}

/**
 * Write the PDF for one completed run and record that it was written.
 *
 * Refused for a run without metrics: a run that measured nothing has nothing to report,
 * and producing a document for it would be inventing one.
 */
export async function downloadAnalysisReport(
  project: Project,
  analysis: ProjectAnalysis,
): Promise<void> {
  if (!analysis.metrics) {
    throw new Error('This run reported no measurements, so there is nothing to put in a report.')
  }
  const { createAnalysisReport } = await import('./report')
  createAnalysisReport(project, analysis)

  const saved = readHistory()
  saved.unshift({
    projectId: project.id,
    runId: analysis.runId,
    createdAt: new Date().toISOString(),
    label: `${analysis.metrics.deviatingRegions} deviating regions · `
      + `${analysis.metrics.withinTolerancePercent.toFixed(1)}% within tolerance`,
  })
  localStorage.setItem(HISTORY_KEY, JSON.stringify(saved.slice(0, 50)))
}

export function getReportHistory(): ReportHistoryEntry[] {
  return readHistory()
}
