// The six stages of the design-to-as-built workflow, each linked to the page that runs it.
//
// Every stage is implemented. Clustering has no page of its own: the deviation module
// groups the out-of-tolerance points with DBSCAN as part of stage 4, so it links to the
// deviation page, where the regions are listed. A stage's status comes from the dataset
// state the backend reports for the project; when that cannot be read, no status is
// claimed and the stages are simply linked.
import { ArrowRight, BarChart3, CheckCircle2, Crosshair, Share2, Sliders, UploadCloud, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { DatasetState } from '../../types/project'

export type StageStatus = 'done' | 'ready' | 'waiting' | 'attention' | 'unknown'

const STATUS_LABEL: Record<StageStatus, string> = {
  done: 'Completed',
  ready: 'Available',
  waiting: 'Needs previous stage',
  attention: 'Completed · fits worse',
  unknown: 'Available',
}

interface Step {
  title: string
  hint: string
  icon: LucideIcon
  to?: string
  status: StageStatus
}

interface Props {
  projectId?: string
  /** The backend's dataset state for the project; null when it could not be read, undefined while loading. */
  dataset?: DatasetState | null
  /** True when the project has a completed analysis saved in Firestore. */
  hasResult?: boolean
}

function stageStatuses(dataset: DatasetState | null | undefined, hasResult: boolean): StageStatus[] {
  if (!dataset) return ['unknown', 'unknown', 'unknown', 'unknown', 'unknown', hasResult ? 'done' : 'unknown']
  const input: StageStatus = dataset.ready ? 'done' : 'ready'
  const pre: StageStatus = dataset.preprocessing ? 'done' : dataset.ready ? 'ready' : 'waiting'
  const reg: StageStatus = dataset.registration
    ? (dataset.registration.verdict.improved ? 'done' : 'attention')
    : dataset.preprocessing ? 'ready' : 'waiting'
  const dev: StageStatus = dataset.deviation ? 'done' : dataset.registration ? 'ready' : 'waiting'
  const cluster: StageStatus = dataset.deviation ? 'done' : 'waiting'
  // The project page runs the whole pipeline in one step, so results are reachable as
  // soon as both clouds are stored.
  const results: StageStatus = hasResult || dataset.deviation ? 'done' : dataset.ready ? 'ready' : 'waiting'
  return [input, pre, reg, dev, cluster, results]
}

export default function WorkflowStrip({ projectId, dataset, hasResult = false }: Props) {
  const pipeline = projectId ? `/projects/${projectId}/point-cloud` : undefined
  const statuses = projectId ? stageStatuses(dataset, hasResult) : (['ready', 'waiting', 'waiting', 'waiting', 'waiting', 'waiting'] as StageStatus[])
  const regions = dataset?.deviation?.summary.deviatingRegions
  const steps: Step[] = [
    { title: 'Data Input', hint: 'Design model and as-built scan', icon: UploadCloud, to: pipeline ?? '/new-project', status: statuses[0] },
    { title: 'Preprocessing', hint: 'Voxel filter and outlier removal', icon: Sliders, to: pipeline && `${pipeline}/preprocessing`, status: statuses[1] },
    { title: 'Registration', hint: 'Align the scan onto the design', icon: Crosshair, to: pipeline && `${pipeline}/registration`, status: statuses[2] },
    { title: 'Deviation Detection', hint: 'Signed distance to the design', icon: BarChart3, to: pipeline && `${pipeline}/deviation`, status: statuses[3] },
    {
      title: 'Clustering',
      hint: regions === undefined ? 'DBSCAN regions, in stage 4' : `${regions} deviating region${regions === 1 ? '' : 's'}`,
      icon: Share2, to: pipeline && `${pipeline}/deviation`, status: statuses[4],
    },
    { title: 'Final Results', hint: 'Metrics and report', icon: CheckCircle2, to: projectId && `/projects/${projectId}`, status: statuses[5] },
  ]

  return (
    <ol className="workflow-steps">
      {steps.map((step, index) => (
        <li key={step.title} className={`workflow-step is-${step.status} ${step.to ? '' : 'is-locked'}`}>
          <span className="workflow-icon"><step.icon size={18} strokeWidth={1.7} /></span>
          <strong>{index + 1}. {step.title}</strong>
          <small>{step.hint}</small>
          {step.to
            ? (
              <Link className="workflow-view" to={step.to} aria-label={`${step.title}: ${STATUS_LABEL[step.status]}`}>
                {STATUS_LABEL[step.status]} <ArrowRight size={12} />
              </Link>
            )
            : <span className="workflow-view is-disabled">Create a project first</span>}
        </li>
      ))}
    </ol>
  )
}
