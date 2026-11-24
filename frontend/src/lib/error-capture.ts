export function captureError(error: Error, componentStack?: string | null): void {
  console.error('SiteTwin.AI page render failed.', {
    message: error.message,
    stack: error.stack,
    componentStack,
  })
}
