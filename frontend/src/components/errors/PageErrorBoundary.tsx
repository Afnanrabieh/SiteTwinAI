import { Component, type ErrorInfo, type ReactNode } from 'react'
import { captureError } from '../../lib/error-capture'
import ErrorPage from './ErrorPage'

interface PageErrorBoundaryProps {
  children: ReactNode
}

interface PageErrorBoundaryState {
  hasError: boolean
}

export default class PageErrorBoundary extends Component<PageErrorBoundaryProps, PageErrorBoundaryState> {
  state: PageErrorBoundaryState = { hasError: false }

  static getDerivedStateFromError(): PageErrorBoundaryState {
    return { hasError: true }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
    captureError(error, errorInfo.componentStack)
  }

  render() {
    if (this.state.hasError) return <ErrorPage onRetry={() => window.location.reload()} />
    return this.props.children
  }
}
