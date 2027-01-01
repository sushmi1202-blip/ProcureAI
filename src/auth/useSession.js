import { useEffect, useRef, useState } from 'react'
import { setCsrfToken } from '../api/client.js'
import { currentUser, login, logout, selectMembership, workspaceAccess } from './session.js'

export function useSession() {
  const [user, setUser] = useState(null)
  const [workspaceId, setWorkspaceId] = useState(null)
  const [checking, setChecking] = useState(true)
  const [signingOut, setSigningOut] = useState(false)
  const [notice, setNotice] = useState('')
  const [access, setAccess] = useState(null)
  const userRef = useRef(null)
  const generation = useRef(0)
  const logoutPending = useRef(false)

  function acceptUser(next) {
    if (!next || !userRef.current || userRef.current.id !== next.id) setAccess(null)
    userRef.current = next
    setUser(next)
    setWorkspaceId((previous) => selectMembership(next, previous)?.workspace_id ?? null)
  }

  function expire() {
    if (!userRef.current) return
    generation.current += 1
    setCsrfToken(null)
    acceptUser(null)
    setNotice('Your session has expired. Please sign in again.')
  }

  useEffect(() => {
    let active = true
    const initial = generation.current
    currentUser().then((next) => {
      if (active && initial === generation.current) acceptUser(next)
    }).catch(() => {
      if (active && initial === generation.current) setNotice('Cannot check your session. Make sure the backend is running.')
    }).finally(() => { if (active) setChecking(false) })
    window.addEventListener('procureai:session-expired', expire)
    return () => {
      active = false
      window.removeEventListener('procureai:session-expired', expire)
    }
  }, [])

  useEffect(() => {
    if (!user) return
    let pending = false
    async function check() {
      if (pending || document.visibilityState === 'hidden') return
      pending = true
      const version = generation.current
      try {
        const next = await currentUser()
        if (version !== generation.current) return
        if (next) acceptUser(next)
        else expire()
      } catch { /* A temporary network failure does not end a session. */ }
      finally { pending = false }
    }
    const timer = window.setInterval(check, 60000)
    window.addEventListener('focus', check)
    document.addEventListener('visibilitychange', check)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', check)
      document.removeEventListener('visibilitychange', check)
    }
  }, [Boolean(user)])

  useEffect(() => {
    if (!user || !workspaceId) return
    let active = true
    workspaceAccess(workspaceId).then((result) => {
      if (active) setAccess(result)
    }).catch(() => {
      if (active) setAccess(null)
    })
    return () => { active = false }
  }, [user, workspaceId])

  async function signIn(email, password) {
    const next = await login(email, password)
    generation.current += 1
    acceptUser(next)
    setNotice('')
  }

  async function signOut() {
    if (logoutPending.current) return false
    logoutPending.current = true
    setSigningOut(true)
    try {
      await logout()
      generation.current += 1
      acceptUser(null)
      setNotice('You have signed out.')
      return true
    } catch {
      setNotice('Sign out could not be confirmed. Check your connection and try again.')
      return false
    } finally {
      logoutPending.current = false
      setSigningOut(false)
    }
  }

  async function refreshIdentity() {
    if (!userRef.current) return false
    const version = ++generation.current
    try {
      const next = await currentUser()
      if (version !== generation.current) return false
      if (!next) { expire(); return false }
      acceptUser(next)
      return true
    } catch { return false }
  }

  function switchWorkspace(id) {
    if (user?.memberships.some((entry) => entry.workspace_id === id)) {
      setAccess(null)
      setWorkspaceId(id)
    }
  }

  return {
    user, membership: selectMembership(user, workspaceId), checking, signingOut,
    access: user && access?.workspace_id === workspaceId ? access : null,
    notice, signIn, signOut, switchWorkspace, refreshIdentity,
  }
}
