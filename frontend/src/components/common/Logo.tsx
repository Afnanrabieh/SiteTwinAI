import { Box } from 'lucide-react'

interface LogoProps {
  compact?: boolean
}

export default function Logo({ compact = false }: LogoProps) {
  return (
    <span className="brand-lockup">
      <span className="brand-mark" aria-hidden="true">
        <Box size={21} strokeWidth={1.5} />
        <i />
      </span>
      {!compact && <span className="brand-name">SiteTwin<span>.AI</span></span>}
    </span>
  )
}
