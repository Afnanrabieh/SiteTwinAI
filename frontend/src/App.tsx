// Route table for the SPA; primary navigation is defined separately in app/nav.ts.
import { Suspense, lazy } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './features/auth/auth'

const RootRoute = lazy(() => import('./routes/__root'))
const DashboardRoute = lazy(() => import('./routes/index'))
const NewProjectRoute = lazy(() => import('./routes/new-project'))
const ProjectAnalysisRoute = lazy(() => import('./routes/projects.$projectId'))
const PointCloudWorkspaceRoute = lazy(() => import('./routes/projects.$projectId.point-cloud'))
const PointCloudInputRoute = lazy(() => import('./routes/projects.$projectId.point-cloud.input'))
const PointCloudPreprocessingRoute = lazy(() => import('./routes/projects.$projectId.point-cloud.preprocessing'))
const PointCloudRegistrationRoute = lazy(() => import('./routes/projects.$projectId.point-cloud.registration'))
const PointCloudDeviationRoute = lazy(() => import('./routes/projects.$projectId.point-cloud.deviation'))
const PointCloudViewerRoute = lazy(() => import('./routes/projects.$projectId.point-cloud.viewer'))
const ReportsRoute = lazy(() => import('./routes/reports'))
const SettingsRoute = lazy(() => import('./routes/settings'))
const NotFoundRoute = lazy(() => import('./routes/not-found'))
const LoginRoute = lazy(() => import('./routes/login'))

function ProtectedRoutes() {
  const { session, isLoading } = useAuth()
  const location = useLocation()
  if (isLoading) return <div className="route-loading">Loading workspace…</div>
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <Outlet />
}

export default function App() {
  return (
    <Suspense fallback={<div className="route-loading">Loading workspace…</div>}>
      <Routes>
        <Route path="/login" element={<LoginRoute />} />
        <Route element={<ProtectedRoutes />}>
          <Route path="/" element={<RootRoute />}>
            <Route index element={<DashboardRoute />} />
            <Route path="new-project" element={<NewProjectRoute />} />
            <Route path="projects/:projectId" element={<ProjectAnalysisRoute />} />
            <Route path="projects/:projectId/point-cloud" element={<PointCloudWorkspaceRoute />}>
              <Route index element={<PointCloudInputRoute />} />
              <Route path="preprocessing" element={<PointCloudPreprocessingRoute />} />
              <Route path="registration" element={<PointCloudRegistrationRoute />} />
              <Route path="deviation" element={<PointCloudDeviationRoute />} />
              <Route path="viewer" element={<PointCloudViewerRoute />} />
            </Route>
            <Route path="reports" element={<ReportsRoute />} />
            <Route path="settings" element={<SettingsRoute />} />
            <Route path="*" element={<NotFoundRoute />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  )
}
