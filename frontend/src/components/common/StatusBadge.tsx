import type { ProjectStatus } from '../../features/projects/projects'

/** `label` replaces the visible text while keeping the colour of `status`. */
export default function StatusBadge({ status, label }: { status: ProjectStatus; label?: string }) {
  const state = status.toLowerCase()
  return (
    <span className={`status-badge status-${state}`}>
      <i />
      {label ?? status}
    </span>
  )
}
