import { Suspense, lazy, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowDownToLine, ArrowLeft, ArrowRight, BookmarkCheck, Boxes, ChevronDown, CircleAlert, ClipboardCheck, Eye, FileText, Info, Layers3, Ruler, ScanLine, Search, SlidersHorizontal, Sparkles } from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import StatusBadge from '../components/common/StatusBadge'
import { getDemoAnalysis, severityRank, type Anomaly } from '../features/analysis/analysis'
import { getProject } from '../features/projects/projects-store'
import { formatPoints } from '../features/projects/projects'
import { generateReport, saveDemoResults } from '../features/analysis/report-actions'
import useShell from '../components/layout/use-shell'

const ComparisonViewer = lazy(() => import('../components/workspace/ComparisonViewer'))

export default function ProjectAnalysisRoute() {
  const { projectId = '' } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const { notify } = useShell()
  const project = getProject(projectId)
  const [filter, setFilter] = useState('All anomalies')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<Anomaly | null>(null)
  const show3d = searchParams.get('view') === '3d'

  const analysis = useMemo(() => project ? getDemoAnalysis(project) : null, [project])
  const isSample = projectId.startsWith('prj-')
  const anomalies = useMemo(() => {
    if (!analysis) return []
    return analysis.anomalies.filter((item) => {
      const matchesFilter = filter === 'All anomalies' || item.severity === filter
      const matchesSearch = `${item.id} ${item.element} ${item.location}`.toLowerCase().includes(search.toLowerCase())
      return matchesFilter && matchesSearch
    })
  }, [analysis, filter, search])

  if (!project) {
    return <div className="route-state"><CircleAlert size={24} /><p className="eyebrow">PROJECT NOT FOUND</p><h2>This project isn’t in your workspace.</h2><Link to="/" className="button button-dark">Back to dashboard <ArrowRight size={14} /></Link></div>
  }

  const currentProject = project
  const hasScan = currentProject.files.some((file) => file.kind === 'As-built scan')
  const isWaiting = !isSample || !hasScan || project.status !== 'Completed'
  const metricItems = isWaiting ? [] : [
    { label: 'CONFORMANCE', value: `${project.conformance}%`, icon: ClipboardCheck, note: 'within tolerance' },
    { label: 'DEVIATIONS', value: String(project.deviations), icon: CircleAlert, note: 'flagged elements' },
    { label: 'MAX DEVIATION', value: `${analysis?.maxDeviationMm ?? project.maxDeviationMm} mm`, icon: Ruler, note: 'critical offset' },
    { label: 'MEAN DEVIATION', value: `${analysis?.meanDeviationMm ?? 0} mm`, icon: Layers3, note: 'across flagged areas' },
    { label: 'POINTS COMPARED', value: formatPoints(project.points), icon: ScanLine, note: 'design + as-built' },
    { label: 'REGISTRATION RMS', value: `${project.registrationRms} mm`, icon: Sparkles, note: 'alignment residual' },
  ]

  async function handleReport() {
    if (!analysis) return
    try {
      await generateReport(currentProject, analysis)
      notify('Demo report downloaded. Values are illustrative only.')
    } catch (error: unknown) {
      notify(error instanceof Error ? `Could not save report history: ${error.message}` : 'Could not save the demo report.')
    }
  }

  function handleSaveResults() {
    if (!analysis) return
    try {
      saveDemoResults(currentProject, analysis)
      notify('Demo results saved in this browser. Values are illustrative only.')
    } catch (error: unknown) {
      notify(error instanceof Error ? `Could not save demo results: ${error.message}` : 'Could not save demo results.')
    }
  }

  return (
    <div className="analysis-page">
      <div className="workspace-breadcrumb"><button onClick={() => navigate('/')}><ArrowLeft size={14} /> Projects</button><span>/</span><span>{project.code}</span><span>/</span><strong>{project.name}</strong><StatusBadge status={isWaiting ? 'Pending' : project.status} /></div>
      <section className="workspace-title">
        <div><SectionLabel number="01">PROJECT ANALYSIS</SectionLabel><h2>{project.name}</h2><p>{project.client} <i>·</i> {project.location} <i>·</i> {project.level}</p></div>
        <div className="workspace-title-actions">
          <div className="file-chips">{project.files.map((file) => <span className="file-chip" key={`${file.kind}-${file.name}`}><FileText size={13} />{file.kind}<small>{file.name}</small></span>)}</div>
          <div className="workspace-actions"><Link className="button button-outline" to={`/projects/${projectId}/point-cloud`}><Boxes size={14} /> Point cloud pipeline</Link><button className="button button-outline" onClick={handleSaveResults} disabled={isWaiting}><BookmarkCheck size={14} /> Save results</button><button className="button button-dark" onClick={handleReport} disabled={isWaiting}><ArrowDownToLine size={15} /> Download results presentation</button></div>
        </div>
      </section>

      {isSample && <div className="demo-notice"><span>SIMULATED ANALYSIS</span> Deterministic demo values to preview the workspace. No scan processing or measured results are available.</div>}

      {isWaiting ? (
        <section className="waiting-panel">
          <div className="waiting-icon"><ScanLine size={23} /></div><p className="eyebrow">READY WHEN YOU ARE</p><h2>Waiting for the as-built scan.</h2>
          <p>{project.status === 'Processing' ? 'A scan is queued in this demo. Connect the backend processor to show live analysis progress.' : project.status === 'Failed' ? 'The demo analysis did not complete. Connect backend processing to inspect real scan errors.' : 'This project is saved in this browser. Once upload and analysis are connected, the comparison workspace will show real measurements here.'}</p>
          <div className="waiting-actions">
            <Link to={`/projects/${projectId}/point-cloud`} className="button button-outline"><Boxes size={14} /> Open point cloud pipeline</Link>
            <Link to="/new-project" className="button button-dark">Add project files <ArrowRight size={15} /></Link>
          </div>
        </section>
      ) : (
        <>
          <section className="metrics-strip">{metricItems.map(({ label, value, icon: Icon, note }) => <article className="metric-tile" key={label}><div><span>{label}</span><Icon size={15} /></div><strong>{value}</strong><small>{note}</small></article>)}</section>

          <div className="workspace-content-grid">
            <div className="workspace-main-column">
              <div className="workspace-section-heading"><div><SectionLabel number="02">SPATIAL COMPARISON</SectionLabel><h3>Design vs. as-built</h3></div><div className="workspace-title-actions"><span className="simulated-tag"><i /> SIMULATED VIEW</span><button className="button button-outline" onClick={() => setSearchParams(show3d ? {} : { view: '3d' })}><Eye size={14} />{show3d ? 'Hide 3D view' : 'View 3D results'}</button></div></div>
              {show3d && <>
              <Suspense fallback={<div className="viewer-loading viewer-loading-fallback"><ScanLine size={23} />Loading 3D viewer…</div>}>
                <ComparisonViewer anomalies={analysis?.anomalies ?? []} onSelect={setSelected} />
              </Suspense>
              {selected && <div className="anomaly-detail-card"><button aria-label="Close anomaly details" onClick={() => setSelected(null)}>×</button><span className={`severity-pill severity-${selected.severity.toLowerCase()}`}>{selected.severity}</span><strong>{selected.id} <i>·</i> {selected.element}</strong><span>{selected.location} <i>·</i> {selected.distanceMm} mm offset</span></div>}
              </>}
            </div>

            <aside className="analysis-details-panel">
              <div className="details-panel-head"><div><p className="eyebrow">ANALYSIS SUMMARY</p><h3>Quality snapshot</h3></div><Info size={15} /></div>
              <div className="conformance-score"><span>Overall conformance</span><strong>{project.conformance}<small>%</small></strong><div className="conformance-line"><i style={{ width: `${project.conformance}%` }} /></div><small>Target tolerance <b>± 25 mm</b></small></div>
              <div className="summary-rule" />
              <div className="distribution-heading"><strong>Deviation distribution</strong><span>Count by offset</span></div>
              <div className="distribution-bars">{analysis?.distribution.map((item) => <div key={item.label}><span>{item.label}</span><div><i style={{ width: `${item.count * 2.2}%`, background: item.color }} /></div><b>{item.count}</b></div>)}</div>
              <div className="summary-rule" />
              <div className="distribution-heading"><strong>Conformance by element</strong><span>Within tolerance</span></div>
              <div className="element-bars">{analysis?.conformanceByElement.map((item) => <div key={item.label}><span>{item.label}</span><i><b style={{ width: `${item.value}%` }} /></i><small>{item.value}%</small></div>)}</div>
              <div className="details-panel-footer"><span><span className="live-dot" /> DEMO RESULT</span><button onClick={handleReport}>Download report <ArrowDownToLine size={13} /></button></div>
            </aside>
          </div>

          <section className="anomalies-panel">
            <div className="panel-heading"><div><SectionLabel number="03">DETECTED AREAS</SectionLabel><h3>Anomaly list <span>{anomalies.length}</span></h3></div><div className="anomaly-controls"><label className="search-field"><Search size={14} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search elements…" /></label><label className="filter-field"><SlidersHorizontal size={14} /><select value={filter} onChange={(event) => setFilter(event.target.value)}><option>All anomalies</option><option>Minor</option><option>Major</option><option>Critical</option></select><ChevronDown size={13} /></label></div></div>
            <div className="anomaly-table-wrap"><table className="anomaly-table"><thead><tr><th>SEVERITY</th><th>ELEMENT</th><th>LOCATION</th><th>DEVIATION</th><th>STATUS</th><th /></tr></thead><tbody>
              {[...anomalies].sort((a, b) => severityRank(b.severity) - severityRank(a.severity)).map((item) => <tr key={item.id} onClick={() => setSelected(item)}><td><span className={`severity-pill severity-${item.severity.toLowerCase()}`}>{item.severity}</span></td><td><strong>{item.element}</strong><small>{item.id}</small></td><td>{item.location}</td><td><strong className={item.distanceMm >= 40 ? 'critical-value' : ''}>{item.distanceMm} mm</strong></td><td><span className="review-status"><i /> Review</span></td><td><ArrowRight size={15} /></td></tr>)}
              {anomalies.length === 0 && <tr><td colSpan={6} className="empty-table">No anomalies match this filter.</td></tr>}
            </tbody></table></div>
            <div className="anomaly-table-footer"><span>Showing {anomalies.length} of {analysis?.anomalies.length ?? 0} simulated deviations</span><button onClick={() => { setFilter('All anomalies'); setSearch('') }}>Clear filters <ArrowRight size={13} /></button></div>
          </section>
        </>
      )}
    </div>
  )
}
