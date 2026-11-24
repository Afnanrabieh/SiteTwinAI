import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'

afterEach(cleanup)

vi.mock('../features/auth/auth', () => ({
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
  useAuth: () => ({
    session: {
      token: 'test-token',
      user: { id: 'test', name: 'Maya Levin', email: 'maya@example.com', initials: 'ML', provider: 'email' },
    },
    isLoading: false,
    login: vi.fn(),
    signup: vi.fn(),
    googleLogin: vi.fn(),
    logout: vi.fn(),
  }),
}))

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('application routes', () => {
  it('renders the dashboard at /', async () => {
    renderAt('/')
    expect(await screen.findByRole('heading', { name: /Built right\./ })).toBeInTheDocument()
  })

  it('opens the project form at /new-project', async () => {
    renderAt('/new-project')
    expect(await screen.findByText('Project details')).toBeInTheDocument()
  })

  it('opens the reports history page', async () => {
    renderAt('/reports')
    expect(await screen.findByRole('heading', { name: 'Every scan tells a story.' })).toBeInTheDocument()
  })

  it('renders an explicit not-found page for unknown paths', async () => {
    renderAt('/does-not-exist')
    expect(await screen.findByText('404 · NOT FOUND')).toBeInTheDocument()
  })
})
