import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  CalendarDays,
  Check,
  ChevronRight,
  CircleCheck,
  Clock3,
  Layers2,
  LockKeyhole,
  LogOut,
  Orbit,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react'
import AutomationDetails from './AutomationDetails'
import AutomationEditor from './AutomationEditor'
import Modal from './Modal'
import { api, ApiError } from './api'
import { Brand, cadenceLabel, displayDate, ItemSymbol, StatusBadge } from './automation-display'
import { Automation, AutomationInput, dayNames, Recipient, Session, updateStyleLabels } from './types'

const filterOptions = {
  All: 'All items',
  Ready: 'Active',
  Draft: 'Drafts',
  Resolved: 'Resolved',
  Archived: 'Archived',
}
type Filter = keyof typeof filterOptions
type WorkspaceView = { itemId?: string; editorId?: string }
const compactQuery = window.matchMedia('(max-width: 62rem)')
function watchWidth(callback: () => void) {
  compactQuery.addEventListener('change', callback)
  return () => compactQuery.removeEventListener('change', callback)
}

function Overview({ items }: { items: Automation[] }) {
  const active = items.filter(item => item.status === 'Ready')
  const counts = dayNames.map(day => active.filter(item => item.days_to_run.includes(day)).length)
  const peak = Math.max(1, ...counts)
  return (
    <section className="overview" aria-labelledby="page-title">
      <div className="intro">
        <p className="overline">
          <span />
          Personal workspace
        </p>
        <h1 id="page-title">Automations</h1>
        <p className="intro-copy">Your scheduled briefings, topics, and system checks.</p>
        <div className="summary">
          <span>
            <Activity />
            {active.length} active
          </span>
          <span>
            <Clock3 />
            {active.filter(item => item.cadence === 'hourly').length} hourly
          </span>
          <span>
            <CircleCheck />
            {items.filter(item => item.status === 'Resolved').length} resolved
          </span>
        </div>
      </div>
      <figure className="week-chart">
        <figcaption>
          <span>
            <CalendarDays size={16} />
            Weekly schedule
          </span>
          <small>Active items by day</small>
        </figcaption>
        <ul>
          {dayNames.map((day, i) => (
            <li key={day} aria-label={`${day}: ${counts[i]} active`}>
              <span aria-hidden="true" className="bar-value">
                {counts[i]}
              </span>
              <span aria-hidden="true" className="bar-track">
                <span className="bar" style={{ height: `${(counts[i] / peak) * 100}%` }} />
              </span>
              <span aria-hidden="true" className="bar-caption">
                {day.slice(0, 3)}
              </span>
            </li>
          ))}
        </ul>
      </figure>
    </section>
  )
}

function SignIn({ onSignedIn }: { onSignedIn: (session: Session) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      onSignedIn(await api.signIn(String(fields.get('username')), String(fields.get('password'))))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign in.')
      setBusy(false)
    }
  }
  return (
    <main className="signin-page">
      <section className="signin-card">
        <div className="signin-brand">
          <Brand />
          <div aria-hidden="true" className="orbits">
            <i />
            <i />
            <i />
          </div>
        </div>
        <div className="signin-body">
          <p className="overline">
            <span />
            Personal workspace
          </p>
          <h1>Automations</h1>
          <p>Sign in to manage your briefings and system checks.</p>
          <form onSubmit={submit}>
            <label className="field">
              Username
              <input name="username" autoComplete="username" required />
            </label>
            <label className="field">
              Password
              <input name="password" type="password" autoComplete="current-password" required />
            </label>
            {error && (
              <p role="alert" className="form-error">
                {error}
              </p>
            )}
            <button className="primary-button" disabled={busy}>
              {busy ? 'Signing in…' : 'Sign in'}
              <ArrowRight size={17} />
            </button>
          </form>
          <small className="signin-foot">
            <LockKeyhole size={13} /> Private to your home network
          </small>
        </div>
      </section>
    </main>
  )
}

function Workspace({ onSignedOut }: { onSignedOut: () => void }) {
  const compact = useSyncExternalStore(watchWidth, () => compactQuery.matches)
  const [items, setItems] = useState<Automation[] | null>(null)
  const [recipients, setRecipients] = useState<Recipient[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [view, setView] = useState<WorkspaceView>(() => history.state?.automationView ?? {})
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<Filter>('All')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [loadAttempt, setLoadAttempt] = useState(0)
  const refreshAfterRun = useCallback(() => setLoadAttempt(current => current + 1), [])
  const search = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let current = true
    Promise.all([api.automations(), api.recipients().catch(() => [])])
      .then(([list, people]) => {
        if (current) {
          setItems(list)
          setRecipients(people)
        }
      })
      .catch(err => {
        if (current) setError(err.message)
      })
    return () => {
      current = false
    }
  }, [loadAttempt])

  useEffect(() => {
    const navigate = () => setView(history.state?.automationView ?? {})
    window.addEventListener('popstate', navigate)
    return () => window.removeEventListener('popstate', navigate)
  }, [])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 3500)
    return () => window.clearTimeout(timer)
  }, [notice])

  const term = query.trim().toLocaleLowerCase()
  function matchesSearch(item: Automation) {
    return [item.name, item.task_description, item.project, item.tag].some(text =>
      text.toLocaleLowerCase().includes(term),
    )
  }
  const visible = (items ?? []).filter(
    item => (filter === 'All' || item.status === filter) && matchesSearch(item),
  )
  const selected = visible.find(item => item.id === selectedId) ?? visible[0]
  const sheet = compact && items?.find(item => item.id === view.itemId)
  const editing = view.editorId === 'new' ? 'new' : items?.find(item => item.id === view.editorId)

  function navigate(next: WorkspaceView, replace = false) {
    const state = { ...history.state, automationView: next }
    if (replace) history.replaceState(state, '')
    else history.pushState(state, '')
    setView(next)
  }

  function chooseItem(id: string) {
    setSelectedId(id)
    setError('')
    if (compact || view.itemId) navigate({ itemId: id }, Boolean(view.itemId))
  }

  function openEditor(editorId: string) {
    navigate({ ...view, editorId })
  }

  async function save(draft: AutomationInput) {
    if (!editing) return
    const item = editing === 'new' ? await api.create(draft) : await api.update(editing.id, draft)
    setItems(current => [item, ...(current ?? []).filter(i => i.id !== item.id)])
    if (filter !== 'All' && filter !== item.status) setFilter('All')
    if (!matchesSearch(item)) setQuery('')
    setSelectedId(item.id)
    if (history.state?.automationView?.editorId === view.editorId) {
      if (compact && !view.itemId) navigate({ itemId: item.id }, true)
      else history.back()
    }
    setLoadAttempt(current => current + 1)
    setNotice(editing === 'new' ? 'Automation created' : 'Changes saved')
  }

  async function remove(item: Automation) {
    if (!window.confirm(`Delete “${item.name}” and its run history?`)) return
    setBusy(true)
    setError('')
    try {
      await api.delete(item.id)
      if (history.state?.automationView?.itemId === item.id) history.back()
      setItems(current => (current ?? []).filter(i => i.id !== item.id))
      setLoadAttempt(current => current + 1)
      setNotice('Automation deleted')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete automation.')
    } finally {
      setBusy(false)
    }
  }

  async function signOut() {
    try {
      await api.signOut()
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 401)) {
        setError(err instanceof Error ? err.message : 'Could not sign out.')
        return
      }
    }
    history.replaceState(null, '')
    onSignedOut()
  }

  const feedback = notice && (
    <div className="toast" role="status">
      <Check size={16} />
      {notice}
      <button className="icon-button" aria-label="Dismiss message" onClick={() => setNotice('')}>
        <X size={15} />
      </button>
    </div>
  )
  const problem = error && (
    <p className="form-error" role="alert">
      {error}
    </p>
  )
  const details = (item: Automation) => (
    <AutomationDetails
      key={item.id}
      item={item}
      busy={busy}
      onRunSettled={refreshAfterRun}
      onEdit={() => openEditor(item.id)}
      onDelete={() => remove(item)}
    />
  )

  return (
    <>
      <header className="masthead">
        <div className="masthead-inner">
          <Brand />
          <div className="masthead-account">
            <span className="private-mark">
              <LockKeyhole size={13} /> Private workspace
            </span>
            <button className="signout" onClick={signOut} aria-label="Sign out">
              <LogOut size={17} />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </header>
      <main className="workspace">
        {!sheet && problem}
        {!items ? (
          <div className="load-state">
            {error ? (
              <button
                className="secondary-button"
                onClick={() => {
                  setError('')
                  setLoadAttempt(loadAttempt + 1)
                }}
              >
                Try again
              </button>
            ) : (
              'Loading automations…'
            )}
          </div>
        ) : (
          <>
            <Overview items={items} />
            <div className="workspace-grid">
              <section className="library panel" aria-labelledby="library-title">
                <div className="library-head">
                  <h2 id="library-title">Library</h2>
                  <button className="primary-button" onClick={() => openEditor('new')}>
                    <Plus size={17} /> New automation
                  </button>
                </div>
                <div className="library-tools">
                  <div className="search-wrap">
                    <Search size={17} />
                    <input
                      type="search"
                      aria-label="Search automations"
                      placeholder="Search automations"
                      ref={search}
                      value={query}
                      onChange={e => setQuery(e.target.value)}
                    />
                    {query && (
                      <button
                        className="icon-button"
                        aria-label="Clear search"
                        onClick={() => {
                          setQuery('')
                          search.current?.focus()
                        }}
                      >
                        <X size={15} />
                      </button>
                    )}
                  </div>
                  <label className="filter-select">
                    <SlidersHorizontal size={15} />
                    <select
                      aria-label="Filter by status"
                      value={filter}
                      onChange={e => setFilter(e.target.value as Filter)}
                    >
                      {Object.entries(filterOptions).map(([v, label]) => (
                        <option value={v} key={v}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="filter-tabs" role="group" aria-label="Filter by status">
                    {Object.entries(filterOptions).map(([v, label]) => (
                      <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v as Filter)}>
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
                {visible.length > 0 ? (
                  <>
                    <div className="list-head" aria-hidden="true">
                      <span>Automation</span>
                      <span>Schedule</span>
                      <span>Status</span>
                      <span className="column-last">Last run</span>
                    </div>
                    <ul className="automation-list">
                      {visible.map(item => (
                        <li key={item.id}>
                          <button
                            aria-haspopup={compact ? 'dialog' : undefined}
                            aria-current={!compact && selected?.id === item.id ? 'true' : undefined}
                            className={`automation-row ${selected?.id === item.id ? 'selected' : ''}`}
                            onClick={() => chooseItem(item.id)}
                          >
                            <ItemSymbol style={item.update_style} />
                            <span className="row-name">
                              <strong>{item.name}</strong>
                              <small>
                                {item.project || item.tag || updateStyleLabels[item.update_style]}
                              </small>
                            </span>
                            <span className="row-schedule">
                              <Clock3 size={13} />
                              {cadenceLabel(item)}
                            </span>
                            <StatusBadge status={item.status} />
                            <span className="column-last row-last">{displayDate(item.last_run_at)}</span>
                            <ChevronRight size={15} className="row-arrow" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <div className="empty-state">
                    <span className="empty-icon">{items.length ? <Search /> : <Layers2 />}</span>
                    <h3>{items.length ? 'No matching automations' : 'Your library is empty'}</h3>
                    <p>
                      {items.length
                        ? 'Try another search or status.'
                        : 'Create your first briefing or scheduled check.'}
                    </p>
                    <button
                      className="secondary-button"
                      onClick={() => {
                        if (items.length) {
                          setFilter('All')
                          setQuery('')
                        } else openEditor('new')
                      }}
                    >
                      {items.length ? 'Clear filters' : 'Create automation'}
                    </button>
                  </div>
                )}
                <footer className="library-foot">
                  Showing {visible.length} of {items.length}{' '}
                  {items.length === 1 ? 'automation' : 'automations'}
                </footer>
              </section>
              {!compact && (
                <aside className="detail-panel panel" aria-label="Automation details">
                  {selected ? (
                    details(selected)
                  ) : (
                    <div className="empty-state">
                      <Orbit size={26} />
                      <h3>Automation details</h3>
                      <p>Select an item from the library to see its schedule and activity.</p>
                    </div>
                  )}
                </aside>
              )}
            </div>
          </>
        )}
      </main>
      {sheet && (
        <Modal label="Automation details" className="detail-dialog" onDismiss={() => history.back()}>
          <div className="sheet-layout">
            <header className="sheet-nav">
              <button onClick={() => history.back()}>
                <ArrowLeft size={17} /> Automation library
              </button>
            </header>
            <div className="sheet-body">
              {problem}
              {details(sheet)}
            </div>
            {feedback}
          </div>
        </Modal>
      )}
      {editing && (
        <AutomationEditor
          item={editing === 'new' ? null : editing}
          recipients={recipients}
          onClose={() => history.back()}
          onSave={save}
        />
      )}
      {!sheet && feedback}
    </>
  )
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  useEffect(() => {
    let current = true
    api
      .session()
      .then(result => {
        if (current) setSession(result)
      })
      .catch(() => {
        if (current) setSession({ authenticated: false })
      })
    return () => {
      current = false
    }
  }, [])
  if (!session)
    return (
      <main className="load-state" role="status">
        Loading workspace…
      </main>
    )
  return session.authenticated ? (
    <Workspace onSignedOut={() => setSession({ authenticated: false })} />
  ) : (
    <SignIn onSignedIn={setSession} />
  )
}
