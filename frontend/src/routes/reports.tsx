import { ArrowDownToLine, BookmarkCheck, Eye, FileClock } from 'lucide-react'
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import ModulePlaceholder from '../components/common/ModulePlaceholder'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import { getReportHistory, getSavedResults, redownloadDemoReport } from '../features/analysis/report-actions'
import { getProject } from '../features/projects/projects-store'
import useShell from '../components/layout/use-shell'

export default function ReportsRoute() {
  const { notify } = useShell()
  const history = useMemo(() => [
    ...getSavedResults().map((entry) => ({ ...entry, kind: 'Saved analysis' })),
    ...getReportHistory().map((entry) => ({ ...entry, kind: 'Demo report' })),
  ].sort((a, b) => b.createdAt.localeCompare(a.createdAt)), [])
  const reports = history.map((entry) => ({ ...entry, project: getProject(entry.projectId) })).filter((entry) => entry.project)
  async function handleDownload(projectId: string) {
    const project = getProject(projectId)
    if (!project) {
      notify('This project is no longer available in the local demo store.')
      return
    }
    try {
      await redownloadDemoReport(project)
      notify('Demo report downloaded. Values are illustrative only.')
    } catch (error: unknown) {
      notify(error instanceof Error ? `Could not create the demo report: ${error.message}` : 'Could not create the demo report.')
    }
  }
  return (
    <div className="reports-page">
      <div className="route-intro"><SectionLabel number="01">PROJECT HISTORY</SectionLabel><h2>Every scan tells a story.</h2><p>Your inspection history and generated reports, in one place.</p></div>
      {reports.length ? (
        <section className="panel reports-history-panel"><div className="panel-heading"><div><SectionLabel number="02">SAVED REPORTS</SectionLabel><h3>Recent reports</h3></div><span className="simulated-tag"><i /> DEMO HISTORY</span></div>
          {reports.map((entry) => <div className="history-row" key={`${entry.projectId}-${entry.createdAt}`}><span className="history-icon">{entry.kind === 'Saved analysis' ? <BookmarkCheck size={17} /> : <FileClock size={17} />}</span><div><strong>{entry.project?.name}</strong><small>{entry.project?.code} · {entry.kind} · {new Date(entry.createdAt).toLocaleString()} · Illustrative demo data</small></div><StatusBadge status="Completed" /><Link className="icon-button" to={`/projects/${entry.projectId}?view=3d`} title="View 3D results" aria-label={`View 3D results for ${entry.project?.name}`}><Eye size={16} /></Link><button className="icon-button" onClick={() => void handleDownload(entry.projectId)} title="Download results presentation PDF" aria-label={`Download results presentation for ${entry.project?.name}`}><ArrowDownToLine size={16} /></button></div>)}
        </section>
      ) : <ModulePlaceholder title="Reports are coming next." description="The report library will collect completed inspections and downloadable summaries. This preview keeps generated demo reports separate from real project results." />}
    </div>
  )
}
