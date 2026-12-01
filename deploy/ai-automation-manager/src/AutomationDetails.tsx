import { useRef, useState } from 'react'
import { CalendarClock, ChevronDown, Clock3, Inbox, MoreHorizontal, Pencil, Play, Trash2 } from 'lucide-react'
import { api } from './api'
import { cadenceLabel, displayDate, ItemSymbol, StatusBadge } from './automation-display'
import { activeRun, RunEntry, useRunHistory } from './RunHistory'
import { Automation, dayNames, notifyWhenLabels, updateStyleLabels } from './types'

type Props = {
  item: Automation
  onEdit: () => void
  onDelete: () => void
  onRunSettled: () => void
  busy: boolean
}

export default function AutomationDetails({ item, onEdit, onDelete, onRunSettled, busy }: Props) {
  const [refresh, setRefresh] = useState(0)
  const [starting, setStarting] = useState(false)
  const [runError, setRunError] = useState('')
  const [expanded, setExpanded] = useState(false)
  const [actionsOpen, setActionsOpen] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const history = useRunHistory(item.id, refresh, onRunSettled)
  const runs = history?.runs ?? []
  const currentRun = runs.find(activeRun)

  function closeActions() {
    setActionsOpen(false)
    trigger.current?.focus()
  }

  async function runNow() {
    if (item.status !== 'Ready' || starting || currentRun) return
    closeActions()
    setStarting(true)
    setRunError('')
    try {
      await api.runNow(item.id)
      setRefresh(value => value + 1)
    } catch (err) {
      setRunError(err instanceof Error ? err.message : 'Could not start the run.')
    } finally {
      setStarting(false)
    }
  }

  return (
    <article className="automation-detail">
      <header className="detail-header">
        <div className="detail-meta">
          <ItemSymbol style={item.update_style} />
          <div
            className="detail-actions"
            onBlur={event => {
              if (!event.currentTarget.contains(event.relatedTarget)) setActionsOpen(false)
            }}
            onKeyDown={event => {
              if (actionsOpen && event.key === 'Escape') {
                event.preventDefault()
                closeActions()
              }
            }}
          >
            <StatusBadge status={item.status} />
            <button
              type="button"
              className="icon-button"
              ref={trigger}
              aria-label="Automation actions"
              aria-expanded={actionsOpen}
              onClick={() => setActionsOpen(open => !open)}
            >
              <MoreHorizontal size={19} />
            </button>
            {actionsOpen && (
              <div className="actions-menu">
                {item.status === 'Ready' && (
                  <button disabled={starting || Boolean(currentRun) || !history} onClick={runNow}>
                    <Play size={16} /> Run now
                  </button>
                )}
                <button
                  onClick={() => {
                    closeActions()
                    onEdit()
                  }}
                >
                  <Pencil size={16} /> Edit automation
                </button>
                <button
                  className="danger"
                  disabled={busy}
                  onClick={() => {
                    closeActions()
                    onDelete()
                  }}
                >
                  <Trash2 size={16} /> Delete automation
                </button>
              </div>
            )}
          </div>
        </div>
        {(item.project || item.tag) && (
          <p className="detail-topic">{[item.project, item.tag].filter(Boolean).join(' · ')}</p>
        )}
        <h2>{item.name}</h2>
        <p className="task-description">{item.task_description}</p>
        <button className="secondary-button" onClick={onEdit}>
          <Pencil size={15} /> Edit details
        </button>
        {runError && (
          <p className="form-error" role="alert">
            {runError}
          </p>
        )}
      </header>
      <section className="detail-section">
        <h3>
          <CalendarClock size={17} /> Schedule
        </h3>
        <strong>{cadenceLabel(item)}</strong>
        <small>Europe/Copenhagen</small>
        <ul className="weekdays" aria-label="Scheduled days">
          {dayNames.map(day => (
            <li key={day} className={item.days_to_run.includes(day) ? 'on' : ''}>
              <span aria-hidden="true">{day.slice(0, 2)}</span>
              <span className="sr-only">
                {day} {item.days_to_run.includes(day) ? 'scheduled' : 'off'}
              </span>
            </li>
          ))}
        </ul>
      </section>
      <section className="detail-section">
        <h3>
          <Inbox size={17} /> Delivery
        </h3>
        <strong>Home Assistant Inbox</strong>
        <small>{item.recipient_names.join(', ') || 'No current recipient match'}</small>
        <p>
          {updateStyleLabels[item.update_style]} · {notifyWhenLabels[item.notify_when]}
        </p>
      </section>
      <details className="detail-section disclosure">
        <summary>
          Success criteria
          <ChevronDown size={16} />
        </summary>
        <p>{item.success_criteria || 'This automation runs until you archive it.'}</p>
      </details>
      {item.current_context && (
        <details className="detail-section disclosure">
          <summary>
            Working context
            <ChevronDown size={16} />
          </summary>
          <p>{item.current_context}</p>
        </details>
      )}
      <div className="last-run">
        <Clock3 size={14} /> Last run · {displayDate(item.last_run_at)}
      </div>
      <section className="detail-section">
        <h3>Run history</h3>
        {currentRun?.state === 'queued' && (
          <p role="status">The worker checks for queued runs every minute.</p>
        )}
        {history?.error && (
          <p className="form-error" role="alert">
            {history.error}
          </p>
        )}
        {!history && <p role="status">Loading runs…</p>}
        {history && !history.error && !runs.length && <p>No runs yet.</p>}
        {runs.length > 0 && (
          <ul className="run-list">
            {(expanded ? runs : runs.slice(0, 3)).map(run => (
              <RunEntry key={run.id} run={run} />
            ))}
          </ul>
        )}
        {runs.length > 3 && (
          <button className="text-button" onClick={() => setExpanded(!expanded)}>
            {expanded ? 'Show recent runs' : `View all ${runs.length} runs`}
          </button>
        )}
      </section>
    </article>
  )
}
