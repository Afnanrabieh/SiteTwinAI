import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import {
  createUserWithEmailAndPassword,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  updateProfile,
} from 'firebase/auth'
import { api, type AuthSession, type AuthUser } from '../../services/api'
import { auth, googleProvider, requireFirebaseAuth } from './firebase'

type AuthContextValue = {
  session: AuthSession | null
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  signup: (name: string, email: string, password: string) => Promise<void>
  googleLogin: () => Promise<void>
  resetPassword: (email: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)
const SESSION_KEY = 'sitetwin.auth'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    const saved = localStorage.getItem(SESSION_KEY)
    if (!saved) {
      setIsLoading(false)
      return
    }
    try {
      const parsed = JSON.parse(saved) as AuthSession
      api.currentUser(parsed.token)
        .then(({ user }) => setSession({ token: parsed.token, user }))
        .catch(() => localStorage.removeItem(SESSION_KEY))
        .finally(() => setIsLoading(false))
    } catch {
      localStorage.removeItem(SESSION_KEY)
      setIsLoading(false)
    }
  }, [])

  const saveSession = (next: AuthSession) => {
    localStorage.setItem(SESSION_KEY, JSON.stringify(next))
    setSession(next)
  }

  const value: AuthContextValue = {
    session,
    isLoading,
    login: async (email, password) => {
      const credential = await signInWithEmailAndPassword(requireFirebaseAuth(), email.trim(), password)
      saveSession(await api.firebaseLogin(await credential.user.getIdToken()))
    },
    signup: async (name, email, password) => {
      const firebaseAuth = requireFirebaseAuth()
      let user
      try {
        const credential = await createUserWithEmailAndPassword(firebaseAuth, email.trim(), password)
        await updateProfile(credential.user, { displayName: name.trim() })
        user = credential.user
      } catch (error) {
        // Recover when Firebase created the account but the API exchange failed.
        if ((error as { code?: string }).code !== 'auth/email-already-in-use') throw error
        user = (await signInWithEmailAndPassword(firebaseAuth, email.trim(), password)).user
      }
      saveSession(await api.firebaseLogin(await user.getIdToken()))
    },
    googleLogin: async () => {
      const credential = await signInWithPopup(requireFirebaseAuth(), googleProvider)
      saveSession(await api.firebaseLogin(await credential.user.getIdToken()))
    },
    resetPassword: async (email) => sendPasswordResetEmail(requireFirebaseAuth(), email.trim()),
    logout: async () => {
      try {
        if (auth) await signOut(auth)
      } finally {
        localStorage.removeItem(SESSION_KEY)
        setSession(null)
      }
    },
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}

export function getCurrentAuthUser(): AuthUser | null {
  try {
    const saved = localStorage.getItem(SESSION_KEY)
    return saved ? (JSON.parse(saved) as AuthSession).user : null
  } catch {
    return null
  }
}
