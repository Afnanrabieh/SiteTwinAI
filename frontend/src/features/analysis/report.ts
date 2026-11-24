import { jsPDF } from 'jspdf'
import type { AnalysisDemo } from './analysis'
import type { Project } from '../projects/projects'

export function createDemoReport(project: Project, analysis: AnalysisDemo): void {
  const pdf = new jsPDF()
  pdf.setFillColor(25, 28, 27)
  pdf.rect(0, 0, 210, 47, 'F')
  pdf.setFillColor(232, 103, 66)
  pdf.rect(0, 47, 210, 2, 'F')
  pdf.setTextColor(255, 255, 255)
  pdf.setFontSize(19)
  pdf.text('SiteTwin.AI', 15, 21)
  pdf.setFontSize(10)
  pdf.text('DEMO ANALYSIS REPORT · ILLUSTRATIVE DATA ONLY', 15, 33)

  pdf.setTextColor(35, 38, 36)
  pdf.setFontSize(17)
  pdf.text(project.name, 15, 65)
  pdf.setFontSize(10)
  pdf.text(`Project ${project.code}  ·  ${project.location}  ·  ${project.level}`, 15, 73)
  pdf.text(`Client: ${project.client}`, 15, 80)

  pdf.setFontSize(11)
  pdf.text('Deviation summary', 15, 97)
  pdf.setFontSize(9)
  pdf.text(`Conformance: ${project.conformance}%`, 15, 107)
  pdf.text(`Open deviations: ${project.deviations}`, 75, 107)
  pdf.text(`Maximum deviation: ${project.maxDeviationMm} mm`, 140, 107)

  pdf.setFontSize(11)
  pdf.text('Anomaly list (simulated)', 15, 126)
  pdf.setFontSize(8)
  pdf.text('ID', 15, 136)
  pdf.text('Element', 43, 136)
  pdf.text('Location', 104, 136)
  pdf.text('Offset', 166, 136)
  pdf.line(15, 139, 195, 139)
  analysis.anomalies.slice(0, 16).forEach((item, index) => {
    const y = 147 + index * 7
    pdf.text(item.id, 15, y)
    pdf.text(item.element, 43, y)
    pdf.text(item.location, 104, y)
    pdf.text(`${item.distanceMm} mm`, 166, y)
  })
  pdf.setTextColor(115, 115, 115)
  pdf.setFontSize(8)
  pdf.text('This report contains illustrative demo values, not measurements from a real scan.', 15, 278)
  pdf.save(`${project.code.toLowerCase()}-demo-report.pdf`)
}
