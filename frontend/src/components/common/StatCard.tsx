import type { LucideIcon } from 'lucide-react'

export type StatTone = 'ink' | 'card' | 'signal'

interface StatCardProps {
  label: string
  value: string
  delta: string
  icon: LucideIcon
  tone?: StatTone
  image?: string
}

export default function StatCard({ label, value, delta, icon: Icon, tone = 'card', image }: StatCardProps) {
  return (
    <article className={`stat-card stat-${tone}`}>
      {image && <div className="stat-photo" style={{ backgroundImage: `url(${image})` }} />}
      <div className="stat-card-top">
        <span>{label}</span>
        <Icon size={17} strokeWidth={1.7} />
      </div>
      <strong>{value}</strong>
      <span className="stat-delta">{delta}</span>
    </article>
  )
}
