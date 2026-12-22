import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'
import { vi } from 'vitest'

Object.defineProperty(window, 'scrollTo', { value: vi.fn(), writable: true })

// Every route is code-split, so the first assertion after a render waits for Vite to
// transform that route's chunk. The 1s default is too tight for the heavier routes.
configure({ asyncUtilTimeout: 5000 })
