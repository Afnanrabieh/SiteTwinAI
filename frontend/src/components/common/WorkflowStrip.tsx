// The six stages of the design-to-as-built workflow. Stages 3-5 are not implemented in the
// processing service yet, so they are shown as locked rather than linking to empty pages.
import { ArrowRight, BarChart3, CheckCircle2, Crosshair, Share2, Sliders, UploadCloud, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

interface Step {
  title: string
  hint: string
  icon: LucideIcon
  to?: string
}

export default function WorkflowStrip({ projectId }: { projectId?: string }) {
  const pipeline = projectId ? `/projects/${projectId}/point-cloud` : undefined
  const steps: Step[] = [
    { title: 'Data Input', hint: 'Upload your files', icon: UploadCloud, to: pipeline ?? '/new-project' },
    { title: 'Preprocessing', hint: 'Clean the point cloud', icon: Sliders, to: pipeline ? `${pipeline}/preprocessing` : undefined },
    { title: 'Registration', hint: 'Align models', icon: Crosshair },
    { title: 'Deviation Detection', hint: 'Find differences', icon: BarChart3 },
    { title: 'Clustering', hint: 'Group deviations', icon: Share2 },
    { title: 'Final Results', hint: 'View summary', icon: CheckCircle2, to: projectId ? `/projects/${projectId}` : undefined },
  ]

  return (
    <section className="workflow-strip" aria-label="Project workflow">
      <span className="workflow-label">Project<br />Workflow</span>
      <ol className="workflow-steps">
        {steps.map((step, index) => (
          <li key={step.title} className={`workflow-step ${step.to ? '' : 'is-locked'}`}>
            <span className="workflow-icon"><step.icon size={18} strokeWidth={1.7} /></span>
            <strong>{index + 1}. {step.title}</strong>
            <small>{step.hint}</small>
            {step.to
              ? <Link className="workflow-view" to={step.to}>View <ArrowRight size={12} /></Link>
              : <span className="workflow-view is-disabled">Not built yet</span>}
          </li>
        ))}
      </ol>
    </section>
  )
}
