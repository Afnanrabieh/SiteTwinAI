// A PDF of one completed analysis run.
//
// Every number printed here is read from the run's own `metrics` and regions, which the
// processing modules measured. There is no illustrative variant of this report: a run
// that did not complete has no metrics, and this is never called for one.
import { jsPDF } from 'jspdf'
import type { Project } from '../projects/projects'
import type { ProjectAnalysis } from './project-analysis'
import { rankRegions } from './project-analysis'
import { REGION_TYPE_LABELS, SEVERITY_LABELS } from '../pointcloud/stages'

const mm = (metres: number) => `${(metres * 1000).toFixed(1)} mm`

export function createAnalysisReport(project: Project, analysis: ProjectAnalysis): void {
  const metrics = analysis.metrics
  if (!metrics) {
    throw new Error('This run reported no measurements, so there is nothing to put in a report.')
  }

  const pdf = new jsPDF()
  pdf.setFillColor(25, 28, 27)
  pdf.rect(0, 0, 210, 47, 'F')
  pdf.setFillColor(232, 103, 66)
  pdf.rect(0, 47, 210, 2, 'F')
  pdf.setTextColor(255, 255, 255)
  pdf.setFontSize(19)
  pdf.text('SiteTwin.AI', 15, 21)
  pdf.setFontSize(10)
  pdf.text('MEASURED ANALYSIS REPORT', 15, 33)

  pdf.setTextColor(35, 38, 36)
  pdf.setFontSize(17)
  pdf.text(project.name, 15, 65)
  pdf.setFontSize(10)
  pdf.text(`Project ${project.code}  ·  ${project.location}  ·  ${project.level}`, 15, 73)
  pdf.text(`Client: ${project.client}`, 15, 80)
  pdf.setFontSize(8)
  pdf.text(
    `Run ${analysis.runId}  ·  completed ${new Date(analysis.completedAt ?? analysis.startedAt).toLocaleString()}`
    + `  ·  ${(analysis.totalSeconds ?? 0).toFixed(2)} s`,
    15,
    87,
  )

  pdf.setFontSize(11)
  pdf.text('What this run measured', 15, 104)
  pdf.setFontSize(9)
  pdf.text(`Scan points within tolerance: ${metrics.withinTolerancePercent.toFixed(2)}%`, 15, 114)
  pdf.text(`Tolerance used: ± ${(metrics.toleranceM * 1000).toFixed(0)} mm`, 120, 114)
  pdf.text(`Structural deviation regions: ${metrics.deviatingRegions}`, 15, 121)
  pdf.text(`Objects not in the design: ${metrics.objectRegions}`, 120, 121)
  pdf.text(`Not observed in the scan: ${metrics.notObservedRegions}`, 15, 128)
  pdf.text(
    `Largest structural deviation: ${metrics.maxDeviationMm === null ? 'none reported' : `${metrics.maxDeviationMm.toFixed(1)} mm`}`,
    120,
    128,
  )
  pdf.text(`Mean deviation: ${metrics.meanDeviationMm.toFixed(1)} mm`, 15, 135)
  pdf.text(`95th percentile: ${metrics.p95DeviationMm.toFixed(1)} mm`, 120, 135)
  pdf.text(`Points compared: ${metrics.pointsCompared.toLocaleString('en-US')}`, 15, 142)
  pdf.text(
    `Registration (${metrics.registrationMethod}): fitness `
    + `${(metrics.registrationFitnessBefore * 100).toFixed(1)}% → ${(metrics.registrationFitnessAfter * 100).toFixed(1)}%`,
    120,
    142,
  )

  if (!metrics.registrationImproved) {
    pdf.setTextColor(150, 60, 45)
    pdf.setFontSize(8)
    pdf.text(
      'This run’s alignment fits worse than no alignment. Confirm it before acting on the regions below.',
      15,
      151,
    )
    pdf.setTextColor(35, 38, 36)
  }

  pdf.setFontSize(11)
  pdf.text('Deviation regions', 15, 165)
  pdf.setFontSize(8)
  pdf.text('ID', 15, 175)
  pdf.text('Severity', 28, 175)
  pdf.text('Region', 62, 175)
  pdf.text('Points', 134, 175)
  pdf.text('Mean', 155, 175)
  pdf.text('Max', 177, 175)
  pdf.line(15, 178, 195, 178)

  const regions = rankRegions(analysis.regions).slice(0, 14)
  regions.forEach((region, index) => {
    const y = 186 + index * 7
    pdf.text(`#${region.id}`, 15, y)
    pdf.text(SEVERITY_LABELS[region.severity], 28, y)
    pdf.text(REGION_TYPE_LABELS[region.type].slice(0, 36), 62, y)
    pdf.text(region.points.toLocaleString('en-US'), 134, y)
    pdf.text(mm(Math.abs(region.meanDeviationM)), 155, y)
    pdf.text(mm(region.maxAbsDeviationM), 177, y)
  })
  if (regions.length === 0) {
    pdf.text('This run found no region outside the tolerance it was given.', 15, 186)
  }

  pdf.setTextColor(115, 115, 115)
  pdf.setFontSize(8)
  pdf.text(
    `Measured by the SiteTwin processing pipeline from this project’s stored clouds. `
    + `${analysis.regions.length} regions in this run${regions.length < analysis.regions.length ? `, first ${regions.length} listed` : ''}.`,
    15,
    278,
  )
  pdf.save(`${project.code.toLowerCase()}-analysis-${analysis.runId.slice(0, 8)}.pdf`)
}
