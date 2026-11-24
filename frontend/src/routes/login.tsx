import { useEffect, useState, type FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, LockKeyhole } from 'lucide-react'
import Logo from '../components/common/Logo'
import { useAuth } from '../features/auth/auth'
import { ApiError } from '../services/api'

function authErrorMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError) return error.message
  if (!(error instanceof Error)) return fallback
  const code = (error as Error & { code?: string }).code
  if (import.meta.env.DEV) console.warn('Firebase Authentication error:', code || error.name, error.message)
  const messages: Record<string, string> = {
    'auth/invalid-credential': 'Email or password is incorrect. If you usually sign in with Google, use Continue with Google or reset your password.',
    'auth/email-already-in-use': 'An account with this email already exists. Sign in instead.',
    'auth/weak-password': 'Choose a password with at least 8 characters.',
    'auth/invalid-email': 'Enter a valid email address.',
    'auth/operation-not-allowed': 'Email/password sign-up is disabled. Enable Email/Password in Firebase Console → Authentication → Sign-in method.',
    'auth/network-request-failed': 'Could not reach Firebase. Check your internet connection and try again.',
    'auth/api-key-not-valid': 'The Firebase API key is invalid. Check frontend/.env against your Firebase Web app settings.',
    'auth/popup-closed-by-user': 'Google sign-in was cancelled.',
    'auth/unauthorized-domain': 'This site is not enabled in Firebase Authentication authorized domains.',
  }
  return (code && messages[code]) || error.message || fallback
}

export default function LoginRoute() {
  const { session, login, signup, googleLogin, resetPassword } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (session) {
      const state = location.state as { from?: string } | null
      navigate(state?.from || '/', { replace: true })
    }
  }, [session, location.state, navigate])

  const continueWithGoogle = async () => {
    setError('')
    setSubmitting(true)
    try {
      await googleLogin()
    } catch (caught) {
      setError(authErrorMessage(caught, 'Google sign-in failed.'))
    } finally {
      setSubmitting(false)
    }
  }

  const sendResetLink = async () => {
    setError('')
    setNotice('')
    if (!email.trim()) {
      setError('Enter your email address first.')
      return
    }
    setSubmitting(true)
    try {
      await resetPassword(email)
      setNotice('If an account exists for that email, a password reset link has been sent.')
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not send a password reset email.')
    } finally {
      setSubmitting(false)
    }
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      if (mode === 'signup') await signup(name, email, password)
      else await login(email, password)
    } catch (caught) {
      setError(authErrorMessage(caught, 'Sign-in failed. Please try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-aside">
        <div className="auth-brand"><Logo /></div>
        <div className="auth-aside-copy">
          <span className="section-label"><span>QUALITY ASSURANCE</span><i /></span>
          <h1>Build with certainty.</h1>
          <p>Compare design intent with as-built reality and keep every project aligned.</p>
        </div>
        <div className="auth-aside-footer"><span>DEMO ENVIRONMENT</span><span>SECURE WORKSPACE</span></div>
      </div>
      <main className="auth-main">
        <div className="auth-card">
          <div className="auth-mobile-brand"><Logo /></div>
          <div className="auth-heading">
            <span className="eyebrow">{mode === 'login' ? 'WELCOME BACK' : 'CREATE ACCOUNT'}</span>
            <h2>{mode === 'login' ? 'Sign in to your workspace' : 'Start your workspace'}</h2>
            <p>{mode === 'login' ? 'Continue to your SiteTwin.AI projects.' : 'Use your email and password to get started.'}</p>
          </div>

          <button className="google-button" type="button" onClick={continueWithGoogle} disabled={submitting}>
            <span className="google-g">G</span>
            Continue with Google
          </button>

          <div className="auth-divider"><span>or continue with email</span></div>

          <form className="auth-form" onSubmit={submit}>
            {mode === 'signup' && (
              <label>
                <span>Full name</span>
                <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Maya Levin" autoComplete="name" required minLength={2} />
              </label>
            )}
            <label>
              <span>Email address</span>
              <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" autoComplete="email" required />
            </label>
            <label>
              <span>Password</span>
              <div className="password-field">
                <LockKeyhole size={15} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={mode === 'signup' ? 'At least 8 characters' : 'Enter your password'}
                  autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                  required
                  minLength={8}
                  maxLength={128}
                />
                <button type="button" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? 'Hide password' : 'Show password'}>
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            {mode === 'login' && (
              <button className="auth-reset" type="button" onClick={sendResetLink} disabled={submitting}>
                Forgot password?
              </button>
            )}
            {notice && <div className="auth-notice" role="status">{notice}</div>}
            {error && <div className="auth-error" role="alert">{error}</div>}
            <button className="auth-submit" type="submit" disabled={submitting}>
              {submitting ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
              <ArrowRight size={16} />
            </button>
          </form>

          <p className="auth-switch">
            {mode === 'login' ? 'New to SiteTwin.AI?' : 'Already have an account?'}
            <button type="button" onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError(''); setNotice('') }}>
              {mode === 'login' ? 'Create account' : 'Sign in'}
            </button>
          </p>
        </div>
      </main>
    </div>
  )
}
