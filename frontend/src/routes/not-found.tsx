import { ArrowLeft, CircleHelp } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

export default function NotFoundRoute() {
  const navigate = useNavigate()
  return <div className="route-state"><CircleHelp size={25} /><p className="eyebrow">404 · NOT FOUND</p><h2>This page isn’t part of the site plan.</h2><button className="button button-dark" onClick={() => navigate('/')}><ArrowLeft size={14} />Return to dashboard</button></div>
}
