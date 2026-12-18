// The New Project form uploads real files. These tests pin the behaviour that makes
// that trustworthy: nothing is recorded until the backend confirms both clouds, a
// failure leaves neither a project nor a half-filled dataset, and the workspace the
// pipeline opens is the one the files were uploaded into.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { getProjects } from '../features/projects/projects-store'
import type { CloudInput, DatasetState } from '../types/project'

afterEach(cleanup)

vi.mock('../features/auth/auth', () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
  useAuth: () => ({
    session: { token: 't', user: { id: 'firebase:uid-1', name: 'Maya Levin', email: 'maya@example.com', initials: 'ML', provider: 'email' } },
    isLoading: false, login: vi.fn(), signup: vi.fn(), googleLogin: vi.fn(), logout: vi.fn(),
  }),
}))

const { pointCloud, saveFirebaseProject } = vi.hoisted(() => ({
  pointCloud: {
    state: vi.fn(), loadSample: vi.fn(), uploadInput: vi.fn(), clear: vi.fn(),
    runPreprocessing: vi.fn(), cloud: vi.fn(async () => new ArrayBuffer(0)),
    registration: vi.fn(), runRegistration: vi.fn(), deviation: vi.fn(), runDeviation: vi.fn(),
  },
  saveFirebaseProject: vi.fn(),
}))

vi.mock('../services/api', () => ({
  ApiError: class ApiError extends Error { status = 0 },
  api: { pointCloud },
  artifactUrl: { deviationHeatmap: () => '', deviationClusters: () => '' },
}))

vi.mock('../features/projects/firebase-projects', () => ({
  saveFirebaseProject,
  getFirebaseUid: (id: string) => id.replace('firebase:', ''),
  getFirebaseDashboardMetrics: vi.fn(async () => ({ totalProjects: 0, scansAnalyzed: 0, deviationsFlagged: 0, averageConformance: null })),
}))

const bounds = { min: [0, 0, 0], max: [4, 3, 2.8], dimensions: [4, 3, 2.8] }

function input(kind: CloudInput['kind'], filename: string, storedName: string, sizeBytes: number): CloudInput {
  return {
    kind, filename, storedName, sizeBytes, storedAt: '2026-12-18T09:00:00+00:00',
    source: 'upload', valid: true, pointCount: 20000, bounds, hasColors: false, hasNormals: false, error: null,
  }
}

const designEntry = input('design', 'tower_design.ply', 'design.ply', 480148)
const scanEntry = input('as-built', 'tower_scan.ply', 'as_built.ply', 487348)

function stateWith(design: CloudInput | null, asBuilt: CloudInput | null): DatasetState {
  return {
    datasetId: 'st-1', moduleAvailable: true, registrationAvailable: true,
    registrationMethods: ['gravity', 'fpfh'], deviationAvailable: true,
    inputs: { design, asBuilt }, ready: Boolean(design && asBuilt),
    preprocessing: null, registration: null, deviation: null,
  }
}

function cloudFile(name: string, bytes = 2048): File {
  return new File([new Uint8Array(bytes)], name, { type: 'application/octet-stream' })
}

function fillForm(container: HTMLElement, files: { design?: File; scan?: File } = {}) {
  fireEvent.change(screen.getByPlaceholderText('e.g. North Tower Expansion'), { target: { value: 'Upload Trial Tower' } })
  fireEvent.change(screen.getByPlaceholderText('e.g. Meridian Construction'), { target: { value: 'Meridian Construction' } })
  fireEvent.change(screen.getByPlaceholderText('City, State'), { target: { value: 'Chicago, IL' } })
  fireEvent.change(screen.getByPlaceholderText('e.g. Level 07'), { target: { value: 'Level 07' } })
  const pickers = container.querySelectorAll<HTMLInputElement>('input[type="file"]')
  if (files.design) fireEvent.change(pickers[0], { target: { files: [files.design] } })
  if (files.scan) fireEvent.change(pickers[1], { target: { files: [files.scan] } })
  return pickers
}

async function openForm() {
  const view = render(
    <MemoryRouter initialEntries={['/new-project']}>
      <App />
    </MemoryRouter>,
  )
  await screen.findByText('Project details')
  return view
}

/** Matches both "Upload & start analysis" and the in-flight "Uploading…" label. */
function submit() {
  fireEvent.click(screen.getByRole('button', { name: /^Upload/i }))
}

beforeEach(() => {
  localStorage.clear()
  pointCloud.uploadInput.mockReset()
  pointCloud.clear.mockReset()
  pointCloud.state.mockReset()
  saveFirebaseProject.mockReset()
  pointCloud.state.mockResolvedValue(stateWith(designEntry, scanEntry))
  pointCloud.clear.mockResolvedValue(stateWith(null, null))
})

describe('new project uploads', () => {
  it('states that files are stored on the server, not kept in the browser', async () => {
    await openForm()
    expect(screen.getByText(/uploaded to the SiteTwin API/i)).toBeInTheDocument()
    expect(screen.queryByText(/LOCAL DEMO/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Files stay in your browser/i)).not.toBeInTheDocument()
  })

  it('offers only the formats the pipeline can actually read', async () => {
    const { container } = await openForm()
    const pickers = container.querySelectorAll<HTMLInputElement>('input[type="file"]')
    expect(pickers[0].accept).toBe('.ply,.pcd')
    expect(pickers[1].accept).toBe('.ply,.pcd')
    // IFC, LAS, LAZ and XYZ have no reader in the pipeline, so they are not advertised.
    expect(container.innerHTML).not.toMatch(/\.ifc|\.las|\.laz|\.xyz/i)
  })

  it('uploads both clouds into the project dataset and opens the pipeline on it', async () => {
    pointCloud.uploadInput
      .mockResolvedValueOnce(stateWith(designEntry, null))
      .mockResolvedValueOnce(stateWith(designEntry, scanEntry))

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    await waitFor(() => expect(pointCloud.uploadInput).toHaveBeenCalledTimes(2))
    const [firstDataset, firstKind] = pointCloud.uploadInput.mock.calls[0]
    const [secondDataset, secondKind] = pointCloud.uploadInput.mock.calls[1]
    expect(firstKind).toBe('design')
    expect(secondKind).toBe('as-built')
    // One dataset for both clouds, and it is the project's own.
    expect(secondDataset).toBe(firstDataset)

    const [saved] = getProjects()
    expect(saved.datasetId).toBe(firstDataset)
    expect(saved.uploadStatus).toBe('uploaded')

    // The pipeline reads the dataset the form just filled.
    expect(await screen.findByText('Point cloud pipeline')).toBeInTheDocument()
    expect(pointCloud.state).toHaveBeenCalledWith(firstDataset)
  })

  it('records the stored file names and exact sizes the backend reported', async () => {
    pointCloud.uploadInput
      .mockResolvedValueOnce(stateWith(designEntry, null))
      .mockResolvedValueOnce(stateWith(designEntry, scanEntry))

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    await waitFor(() => expect(saveFirebaseProject).toHaveBeenCalledTimes(1))
    const [, project] = saveFirebaseProject.mock.calls[0]
    const design = project.files.find((file: { kind: string }) => file.kind === 'Design model')
    const scan = project.files.find((file: { kind: string }) => file.kind === 'As-built scan')
    expect(design).toMatchObject({ name: 'tower_design.ply', storedName: 'design.ply', sizeBytes: 480148 })
    expect(scan).toMatchObject({ name: 'tower_scan.ply', storedName: 'as_built.ply', sizeBytes: 487348 })
    // Metadata and references only: no file contents go to Firestore.
    expect(JSON.stringify(project)).not.toMatch(/ArrayBuffer|Uint8Array|base64/)
  })

  it('refuses a file the pipeline cannot read without contacting the API', async () => {
    const { container } = await openForm()
    const pickers = container.querySelectorAll<HTMLInputElement>('input[type="file"]')
    fireEvent.change(pickers[0], { target: { files: [cloudFile('model.ifc')] } })

    expect(await screen.findByRole('alert')).toHaveTextContent(/\.ifc file.*reads \.ply and \.pcd/i)
    expect(pointCloud.uploadInput).not.toHaveBeenCalled()
  })

  it('refuses an empty file', async () => {
    const { container } = await openForm()
    const pickers = container.querySelectorAll<HTMLInputElement>('input[type="file"]')
    fireEvent.change(pickers[1], { target: { files: [cloudFile('scan.ply', 0)] } })

    expect(await screen.findByRole('alert')).toHaveTextContent(/empty \(0 bytes\)/i)
    expect(pointCloud.uploadInput).not.toHaveBeenCalled()
  })

  it('creates no project and clears the dataset when the second upload fails', async () => {
    pointCloud.uploadInput
      .mockResolvedValueOnce(stateWith(designEntry, null))
      .mockRejectedValueOnce(new Error('Upload exceeds the 512 MiB limit for this endpoint.'))

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    expect(await screen.findByRole('alert')).toHaveTextContent('Upload exceeds the 512 MiB limit')
    await waitFor(() => expect(pointCloud.clear).toHaveBeenCalledTimes(1))
    expect(getProjects().some((project) => project.name === 'Upload Trial Tower')).toBe(false)
    expect(saveFirebaseProject).not.toHaveBeenCalled()
    // Still on the form, not in a workspace with nothing behind it.
    expect(screen.getByText('Project details')).toBeInTheDocument()
  })

  it('reports a stored file the backend could not decode instead of calling it a success', async () => {
    pointCloud.uploadInput.mockResolvedValueOnce(
      stateWith({ ...designEntry, valid: false, pointCount: null, error: 'tower_design.ply: not a point cloud' }, null),
    )

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    expect(await screen.findByRole('alert')).toHaveTextContent('tower_design.ply: not a point cloud')
    expect(getProjects().some((project) => project.name === 'Upload Trial Tower')).toBe(false)
  })

  it('reports an unreachable backend and keeps the project unsaved', async () => {
    pointCloud.uploadInput.mockRejectedValueOnce(new Error('Could not reach the SiteTwin API.'))

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the SiteTwin API.')
    // Nothing reached disk, so there is no partial dataset to clear.
    expect(pointCloud.clear).not.toHaveBeenCalled()
    expect(getProjects().some((project) => project.name === 'Upload Trial Tower')).toBe(false)
  })

  it('ignores extra submits while an upload is running', async () => {
    let releaseDesign: (state: DatasetState) => void = () => {}
    pointCloud.uploadInput
      .mockImplementationOnce(() => new Promise<DatasetState>((resolve) => { releaseDesign = resolve }))
      .mockResolvedValueOnce(stateWith(designEntry, scanEntry))

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    expect(await screen.findByRole('status')).toHaveTextContent(/Uploading the design model/i)
    submit()
    submit()
    expect(pointCloud.uploadInput).toHaveBeenCalledTimes(1)

    releaseDesign(stateWith(designEntry, null))
    await waitFor(() => expect(pointCloud.uploadInput).toHaveBeenCalledTimes(2))
  })

  it('keeps the project when only the Firebase save fails', async () => {
    pointCloud.uploadInput
      .mockResolvedValueOnce(stateWith(designEntry, null))
      .mockResolvedValueOnce(stateWith(designEntry, scanEntry))
    saveFirebaseProject.mockRejectedValueOnce(new Error('permission-denied'))

    const { container } = await openForm()
    fillForm(container, { design: cloudFile('tower_design.ply'), scan: cloudFile('tower_scan.ply') })
    submit()

    // The uploads succeeded, so the files and the project stand; the sync failure is said.
    expect(await screen.findByText(/Firebase sync failed: permission-denied/i)).toBeInTheDocument()
    await waitFor(() => expect(getProjects().some((project) => project.uploadStatus === 'uploaded')).toBe(true))
    expect(pointCloud.clear).not.toHaveBeenCalled()
  })
})
