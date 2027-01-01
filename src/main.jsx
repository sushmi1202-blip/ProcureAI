import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Bell, Boxes, Check, ChevronDown, ChevronRight, CircleHelp, ClipboardList, FileText, Gauge, LayoutDashboard, LogOut, Menu, Search, Settings, ShieldAlert, ShoppingCart, Sparkles, UploadCloud, Users, X } from 'lucide-react'
import { AssistantPage } from './pages'
import { SettingsPage } from './settings/SettingsPage'
import { BomPage } from './boms/BomPage'
import { QuotationsPage } from './quotations/QuotationsPage'
import { PurchaseOrdersPage } from './purchase-orders/PurchaseOrdersPage'
import { SuppliersPage } from './suppliers/SuppliersPage'
import { SupplierComparisonPage } from './suppliers/SupplierComparisonPage'
import { RiskPage } from './risks/RiskPage'
import { Dashboard } from './dashboard/Dashboard'
import { hasPermission, loginErrorMessage, validateLogin } from './auth/session'
import { useSession } from './auth/useSession'
import './styles.css'

const groups = [
  { title: 'WORKSPACE', links: [
    ['dashboard', 'Dashboard', LayoutDashboard], ['bom', 'BOM Upload', UploadCloud], ['suppliers', 'Supplier Management', Users],
    ['comparison', 'Supplier Comparison', Gauge],
  ] },
  { title: 'INTELLIGENCE', links: [
    ['assistant', 'AI Assistant', Sparkles], ['risk', 'Risk Detection', ShieldAlert],
  ] },
  { title: 'MANAGEMENT', links: [
    ['quotes', 'Quotations', FileText], ['orders', 'Purchase Orders', ShoppingCart], ['settings', 'Settings', Settings],
  ] },
]
const routes = Object.fromEntries(groups.flatMap((g) => g.links.map(([id, label]) => [id, label])))
const currentRoute = () => {
  const id = window.location.hash.slice(1)
  return id === 'login' || Object.hasOwn(routes, id) ? id : 'dashboard'
}

function Brand({ light = false }) {
  return <div className={`brand ${light ? 'brand-light' : ''}`}>
    <span className="brand-mark"><svg viewBox="0 0 40 40" fill="none" aria-hidden="true"><path d="M20 3 36 12 20 21 4 12 20 3Z" fill="#72C9FF" /><path d="m4 17 16 9 16-9v6L20 32 4 23v-6Z" fill="#38A4F6" /><path d="m4 27 16 9 16-9v5l-16 8L4 32v-5Z" fill="#2D78E5" /></svg></span>
    <span className="brand-copy"><strong>Procure<span>AI</span></strong><small>Smart Procurement</small></span>
  </div>
}

function Sidebar({ route, navigate, profile, mobileOpen, close, signOut, signingOut }) {
  return <>
    {mobileOpen && <button className="sidebar-overlay" aria-label="Close navigation" onClick={close} />}
    <aside className={`sidebar ${mobileOpen ? 'is-open' : ''}`}>
      <div className="sidebar-brand"><Brand /><button className="mobile-close icon-button" aria-label="Close navigation" onClick={close}><X size={19} /></button></div>
      <nav aria-label="Main navigation" className="side-nav">
        {groups.map((g) => <div className="nav-group" key={g.title}><div className="nav-title">{g.title}</div>
          {g.links.map(([id, label, Icon]) => <button key={id} className={`nav-link ${route === id ? 'active' : ''}`} aria-current={route === id ? 'page' : undefined} onClick={() => { navigate(id); close() }}><Icon size={19} strokeWidth={1.8} /><span>{label}</span>{route === id && <span className="active-indicator" />}</button>)}
        </div>)}
      </nav>
      <div className="sidebar-bottom">
        <button className="profile-button" onClick={() => { navigate('settings'); close() }}>
          <span className="avatar">{profile.name.split(/\s+/).slice(0, 2).map((x) => x[0]).join('').toUpperCase()}</span>
          <span className="profile-copy"><strong>{profile.name}</strong><small>{profile.role}</small></span><ChevronDown size={16} />
        </button>
        <button className="sidebar-signout" onClick={signOut} disabled={signingOut}><LogOut size={16} /> {signingOut ? 'Signing out…' : 'Sign out'}</button>
      </div>
    </aside>
  </>
}

function Modal({ title, close, children }) {
  useEffect(() => {
    const key = (e) => { if (e.key === 'Escape') close() }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [close])
  return <div className="modal-backdrop" onMouseDown={close}><section className="modal" role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}>
    <div className="modal-head"><h2>{title}</h2><button className="icon-button" onClick={close} aria-label="Close dialog"><X size={19} /></button></div>{children}
  </section></div>
}

function Login({ enter, notice }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const submitting = React.useRef(false)
  async function submit(e) {
    e.preventDefault()
    if (submitting.current) return
    const validation = validateLogin(email, password)
    if (validation) { setError(validation); return }
    submitting.current = true
    setPending(true); setError('')
    try { await enter(email, password) }
    catch (failure) { setError(loginErrorMessage(failure)); setPassword('') }
    finally { submitting.current = false; setPending(false) }
  }
  return <div className="login-layout"><div className="login-card">
    <Brand light /><div className="login-heading"><div className="eyebrow">DEMO WORKSPACE</div><h1>Welcome to ProcureAI</h1><p>Sign in to access your procurement workspace.</p></div>
    <form onSubmit={submit} noValidate>
      <label className="field">Email address<input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      <label className="field">Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
      {(error || notice) && <p className={error ? 'auth-error' : 'login-note'} role={error ? 'alert' : 'status'}>{error || notice}</p>}
      <button className="button primary login-submit" type="submit" disabled={pending}>{pending ? 'Signing in?' : 'Sign in'} <ChevronRight size={17} /></button>
    </form><p className="login-note">Use your provisioned workspace account.</p>
  </div></div>
}

function App() {
  const auth = useSession()
  const [route, setRoute] = useState(currentRoute)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [overlay, setOverlay] = useState(null)
  const [query, setQuery] = useState('')
  const [read, setRead] = useState(false)
  function navigate(id) {
    window.location.hash = id
    setRoute(id); setOverlay(null); setQuery(''); window.scrollTo(0, 0)
  }
  useEffect(() => {
    const update = () => { setRoute(currentRoute()); setOverlay(null); setMobileOpen(false); window.scrollTo(0, 0) }
    const key = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setOverlay('search') }
      if (e.key === 'Escape') { setOverlay(null); setMobileOpen(false) }
    }
    window.addEventListener('hashchange', update)
    window.addEventListener('keydown', key)
    return () => { window.removeEventListener('hashchange', update); window.removeEventListener('keydown', key) }
  }, [])
  useEffect(() => {
    if (auth.checking) return
    if (!auth.user && route !== 'login') {
      window.history.replaceState(null, '', '#login')
      setRoute('login'); setOverlay(null); setMobileOpen(false)
    } else if (auth.user && route === 'login') {
      window.history.replaceState(null, '', '#dashboard')
      setRoute('dashboard')
    }
  }, [auth.checking, auth.user, route])
  async function signOut() {
    if (await auth.signOut()) navigate('login')
  }
  if (auth.checking) return <div className="login-layout"><div className="login-card" role="status">Checking session…</div></div>
  if (!auth.user || route === 'login') return <Login notice={auth.notice} enter={auth.signIn} />
  const profile = {
    name: auth.user.name,
    workspace: auth.membership?.workspace_name || 'No workspace assigned',
    role: auth.membership?.role ? auth.membership.role[0].toUpperCase() + auth.membership.role.slice(1) : 'No workspace role',
  }
  const searchRoutes = Object.entries(routes).filter(([, label]) => label.toLowerCase().includes(query.toLowerCase()))
  return <div className="app-shell">
    <Sidebar route={route} navigate={navigate} profile={profile} mobileOpen={mobileOpen} close={() => setMobileOpen(false)} signOut={signOut} signingOut={auth.signingOut} />
    <div className="main-shell">
      <header className="topbar">
        <div className="top-left"><button className="menu-button icon-button" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={21} /></button>
          {auth.user.memberships.length > 1 ? <select className="workspace-select" aria-label="Active workspace" value={auth.membership?.workspace_id ?? ''} onChange={(e) => auth.switchWorkspace(Number(e.target.value))}>{auth.user.memberships.map((m) => <option key={m.workspace_id} value={m.workspace_id}>{m.workspace_name}</option>)}</select> : <span className="breadcrumb-root">{profile.workspace}</span>}<ChevronRight size={15} className="breadcrumb-chevron" /><strong>{routes[route]}</strong></div>
        <div className="top-actions">
          <button className="search-trigger" onClick={() => setOverlay('search')}><Search size={17} /><span>Search workspace</span><kbd>⌘ K</kbd></button>
          <span className="top-divider" /><span className="demo-pill"><span />Demo data</span>
          <button className="icon-button notification-button" aria-label="Notifications" onClick={() => setOverlay('notifications')}><Bell size={20} />{!read && <i />}</button>
          <button className="icon-button help-button" aria-label="Help" onClick={() => setOverlay('help')}><CircleHelp size={20} /></button>
        </div>
      </header>
      <main className="content">
        {auth.notice && <p className="auth-error" role="alert">{auth.notice}</p>}
        {route === 'dashboard' && <Dashboard key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id} />}
        {route === 'bom' && <BomPage key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id} canWrite={hasPermission(auth.access, 'boms:write')} />}
        {route === 'suppliers' && <SuppliersPage key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id} canManage={hasPermission(auth.access, 'suppliers:manage')} />}
        {route === 'comparison' && <SupplierComparisonPage key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id} />}
        {route === 'assistant' && <AssistantPage />}
        {route === 'risk' && <RiskPage key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id}
          canAssess={hasPermission(auth.access, 'risks:assess')} />}
        {route === 'quotes' && <QuotationsPage key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id} canManage={hasPermission(auth.access, 'procurement:write')} />}
        {route === 'orders' && <PurchaseOrdersPage key={auth.membership?.workspace_id ?? 'none'} workspaceId={auth.membership?.workspace_id}
          canManage={hasPermission(auth.access, 'procurement:write')} canApprove={hasPermission(auth.access, 'orders:approve')} />}
        {route === 'settings' && <SettingsPage workspaceId={auth.membership?.workspace_id}
          canManageWorkspace={hasPermission(auth.access, 'workspace:manage')} onIdentityChanged={auth.refreshIdentity} />}
      </main>
    </div>
    {overlay === 'search' && <Modal title="Search workspace" close={() => setOverlay(null)}>
      <label className="inline-search modal-search"><Search size={18} /><input autoFocus placeholder="Search pages" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      <div className="search-results">{searchRoutes.map(([id, label]) => <button key={id} onClick={() => navigate(id)}><LayoutDashboard size={16} />{label}<ChevronRight size={15} /></button>)}
        {!searchRoutes.length && <p className="muted">No matching pages.</p>}</div>
    </Modal>}
    {overlay === 'notifications' && <Modal title="Notifications" close={() => setOverlay(null)}>
      {read ? <p className="muted">You have no unread demo notifications.</p> : <><div className="guide-box"><strong>Demo notification</strong><p>Review stored assessments in Risk Detection for current workspace information.</p></div>
        <button className="button secondary" onClick={() => setRead(true)}><Check size={16} /> Mark as read</button></>}
    </Modal>}
    {overlay === 'help' && <Modal title="Workspace help" close={() => setOverlay(null)}><p className="muted">Use the sidebar to open workspace records. The assistant contains prewritten guides and has no connected AI service.</p></Modal>}
  </div>
}

createRoot(document.getElementById('root')).render(<App />)
