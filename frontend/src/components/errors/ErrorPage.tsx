import { AlertTriangle, RotateCcw } from 'lucide-react'

export default function ErrorPage({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="route-state route-error">
      <AlertTriangle size={25} />
      <p className="eyebrow">PAGE LOAD ERROR</p>
      <h2>This page didn’t load.</h2>
      <p>We captured the error locally. Try reloading this page.</p>
      <button className="button button-dark" onClick={onRetry}><RotateCcw size={14} />Try again</button>
    </div>
  )
}
