import type { ProjectStatus } from '../../features/projects/projects'

export default function StatusBadge({ status }: { status: ProjectStatus }) {
  const state = status.toLowerCase()
  return (
    <span className={`status-badge status-${state}`}>
      <i />
      {status}
    </span>
  )
}
