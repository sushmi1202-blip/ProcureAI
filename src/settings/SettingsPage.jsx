import React, { useEffect, useRef, useState } from 'react'
import { PageHeader } from '../components'
import { getProfile, getWorkspace, settingsError, updateProfile, updateWorkspace, validateName } from './api'

const roleLabel = (role) => role ? role[0].toUpperCase() + role.slice(1) : 'Unavailable'

export function SettingsFields({ workspace, data, name, onName, canManage, pending }) {
  return <>
    {!workspace && <label className="field">Email address<input type="email" readOnly value={data.email} /></label>}
    {workspace && <dl className="detail-list"><div><dt>Workspace ID</dt><dd>{data.id}</dd></div>
      <div><dt>Your role</dt><dd>{roleLabel(data.role)}</dd></div></dl>}
    <label className="field">{workspace ? 'Workspace name' : 'Display name'}
      <input required maxLength={workspace ? 160 : 120} readOnly={workspace && !canManage} disabled={pending}
        value={name} onChange={(e) => onName(e.target.value)} /></label>
  </>
}

function SettingsForm({ kind, workspaceId, canManage, onIdentityChanged }) {
  const workspace = kind === 'workspace'
  const [part, setPart] = useState({ loading: true })
  const [name, setName] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const submitting = useRef(false)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true }); setError(''); setNotice('')
    const request = workspace ? getWorkspace(workspaceId, controller.signal) : getProfile(controller.signal)
    request.then((data) => {
      if (!controller.signal.aborted) { setPart({ data }); setName(data.name) }
    }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: settingsError(failure) }) })
    return () => controller.abort()
  }, [workspace, workspaceId, attempt])
  const dirty = part.data && name.trim() !== part.data.name
  async function save(e) {
    e.preventDefault()
    if (submitting.current || !dirty || (workspace && !canManage)) return
    let trimmed
    try { trimmed = validateName(name, workspace ? 160 : 120) }
    catch (failure) { setError(settingsError(failure)); setNotice(''); return }
    submitting.current = true; setPending(true); setError(''); setNotice('')
    try {
      const data = workspace ? await updateWorkspace(workspaceId, trimmed) : await updateProfile(trimmed)
      setPart({ data }); setName(data.name); setNotice('Changes saved.')
      // Refresh the shell's server-provided name and workspace memberships.
      const refreshed = await onIdentityChanged()
      if (!refreshed) setNotice('Changes saved. Navigation details will refresh when the session can be checked.')
    } catch (failure) {
      setError(failure?.status === 0 ? 'Save could not be confirmed. Reload settings before retrying.' : settingsError(failure))
    } finally { submitting.current = false; setPending(false) }
  }
  return <section className="panel padded settings-panel spaced">
    <h2>{workspace ? 'Workspace settings' : 'Your profile'}</h2>
    {part.loading ? <p className="muted" role="status">Loading {kind}…</p> : part.error ?
      <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div> :
      <form onSubmit={save} noValidate>
        <SettingsFields workspace={workspace} data={part.data} name={name} canManage={canManage} pending={pending}
          onName={(value) => { setName(value); setError(''); setNotice('') }} />
        {workspace && !canManage ? <p className="muted">Only workspace admins can update the workspace name.</p> :
          <button className="button primary" disabled={pending || !dirty} type="submit">{pending ? 'Saving…' : 'Save changes'}</button>}
        {error && <p className="dashboard-error" role="alert">{error}</p>}
        {notice && <p className="supplier-notice" role="status">{notice}</p>}
        <button className="text-link spaced" type="button" disabled={pending} onClick={() => setAttempt((n) => n + 1)}>Reload {kind}</button>
      </form>}
  </section>
}

export function SettingsPage({ workspaceId, canManageWorkspace, onIdentityChanged }) {
  return <>
    <PageHeader eyebrow="MANAGEMENT" title="Settings" description="Manage your profile and workspace information." />
    <SettingsForm kind="profile" onIdentityChanged={onIdentityChanged} />
    {workspaceId ? <SettingsForm key={workspaceId} kind="workspace" workspaceId={workspaceId}
      canManage={canManageWorkspace} onIdentityChanged={onIdentityChanged} /> :
      <section className="panel padded settings-panel spaced"><h2>Workspace settings</h2><p className="muted">No workspace is selected.</p></section>}
  </>
}
