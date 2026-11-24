export default function SectionLabel({ children, number }: { children: string; number?: string }) {
  return (
    <div className="section-label">
      {number && <span>/{number}</span>}
      <span>{children}</span>
      <i />
    </div>
  )
}
