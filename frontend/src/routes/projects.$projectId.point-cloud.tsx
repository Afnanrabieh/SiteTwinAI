// Layout for the point-cloud workspace: the four pipeline stages and the 3D viewer.
//
// One copy of the dataset state lives here and is handed to each stage page through the
// router outlet. Nothing on these pages is demo data; when a step has not run, the page
// says so instead of showing a number.
import { Link, NavLink, Outlet, useParams } from 'react-router-dom'
import { ArrowLeft, Boxes, CircleAlert, Compass, FolderDown, type LucideIcon, RotateCcw, Ruler, Sliders, TriangleAlert, Upload } from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import useShell from '../components/layout/use-shell'
import { useAuth } from '../features/auth/auth'
import { getProject } from '../features/projects/projects-store'
import { useDatasetWorkspace } from '../features/pointcloud/use-dataset'

const STAGE_TABS: { to: string; end: boolean; label: string; hint: string; icon: LucideIcon }[] = [
  { to: '.', end: true, label: 'Data input', hint: 'Stage 1 · stored design and scan files', icon: Upload },
  { to: 'preprocessing', end: false, label: 'Preprocessing', hint: 'Stage 2 · before and after, with measured counts', icon: Sliders },
  { to: 'registration', end: false, label: 'Registration', hint: 'Stage 3 · aligning the scan onto the design', icon: Compass },
  { to: 'deviation', end: false, label: 'Deviation', hint: 'Stage 4 · where the build differs from the design', icon: Ruler },
  { to: 'viewer', end: false, label: '3D viewer', hint: 'Both clouds together in one scene', icon: Boxes },
]

export default function PointCloudWorkspaceRoute() {
  const { projectId = '' } = useParams()
  const { notify } = useShell()
  const { session } = useAuth()
  const project = getProject(projectId)
  // The session token lets the backend publish each completed run to the user's Firebase project.
  const workspace = useDatasetWorkspace(projectId, { notify, token: session?.token })
  const { state, stateError, busy, datasetId } = workspace

  return (
    <div className="analysis-page">
      <div className="workspace-breadcrumb">
        <Link to="/"><ArrowLeft size={14} /> Projects</Link>
        <span>/</span>
        {project ? <Link to={`/projects/${projectId}`}>{project.code}</Link> : <span>{datasetId}</span>}
        <span>/</span>
        <strong>Point cloud pipeline</strong>
      </div>

      <section className="workspace-title">
        <div>
          <SectionLabel number="01">PIPELINE STAGES 1–4</SectionLabel>
          <h2>{project ? project.name : 'Point cloud workspace'}</h2>
          <p>Data input <i>·</i> Preprocessing <i>·</i> Registration <i>·</i> Deviation <i>·</i> 3D viewer</p>
        </div>
        <div className="workspace-title-actions">
          <button className="button button-outline" disabled={busy !== null} onClick={() => void workspace.clearDataset()}>
            <RotateCcw size={14} /> {busy === 'clear' ? 'Clearing…' : 'Clear dataset'}
          </button>
          <button className="button button-dark" disabled={busy !== null} onClick={() => void workspace.loadSample()}>
            <FolderDown size={15} /> {busy === 'sample' ? 'Loading…' : 'Load bundled sample'}
          </button>
        </div>
      </section>

      <div className="measured-notice">
        <span>MEASURED OUTPUT</span>
        Every number in this workspace is produced by the FastAPI processing services from the stored files:
        preprocessing, alignment and deviation detection each report what their module measured, or the error
        it raised. A stage that has not run shows no figures, and changing an earlier stage drops the later
        ones rather than leaving them beside clouds they no longer describe.
      </div>

      {state && !state.moduleAvailable && (
        <div className="pipeline-alert">
          <TriangleAlert size={15} /> The API cannot import the preprocessing module. Install its dependencies
          (<code>open3d</code>, <code>numpy</code>) in the environment that runs FastAPI.
        </div>
      )}
      {state?.moduleAvailable && !state.deviationAvailable && (
        <div className="pipeline-alert">
          <TriangleAlert size={15} /> The API cannot import the deviation module. Install <code>scipy</code> and{' '}
          <code>plotly</code> in the environment that runs FastAPI to enable stage 4.
        </div>
      )}
      {stateError && <div className="pipeline-alert"><CircleAlert size={15} /> {stateError}</div>}

      <nav className="stage-nav" aria-label="Pipeline stages">
        {STAGE_TABS.map((tab) => (
          <NavLink key={tab.label} to={tab.to} end={tab.end} className={({ isActive }) => (isActive ? 'is-active' : '')}>
            <tab.icon size={14} />
            <span>{tab.label}</span>
            <small>{tab.hint}</small>
          </NavLink>
        ))}
      </nav>

      <Outlet context={workspace} />
    </div>
  )
}
