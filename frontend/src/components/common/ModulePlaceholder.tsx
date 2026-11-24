import { ArrowUpRight, Boxes } from 'lucide-react'

export default function ModulePlaceholder({ title, description }: { title: string; description: string }) {
  return (
    <section className="module-placeholder">
      <div className="placeholder-grid" />
      <div className="placeholder-icon"><Boxes size={22} /></div>
      <p className="eyebrow">MODULE IN DEVELOPMENT</p>
      <h2>{title}</h2>
      <p>{description}</p>
      <span className="placeholder-link">On the roadmap <ArrowUpRight size={14} /></span>
    </section>
  )
}
