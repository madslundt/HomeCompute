import { useState } from 'react'
import { Activity, Check, Clock3, X } from 'lucide-react'
import Modal from './Modal'
import {
  Automation,
  AutomationInput,
  completionRuleLabels,
  dayNames,
  notifyWhenLabels,
  Recipient,
  updateStyleLabels,
} from './types'

function initialDraft(item: Automation | null): AutomationInput {
  if (item) {
    const {
      name,
      task_description,
      current_context,
      success_criteria,
      status,
      cadence,
      days_to_run,
      time_to_run,
      update_style,
      notify_when,
      completion_rule,
      project,
      tag,
      recipients,
    } = item
    return {
      name,
      task_description,
      current_context,
      success_criteria,
      status,
      cadence,
      days_to_run,
      time_to_run,
      update_style,
      notify_when,
      completion_rule,
      project,
      tag,
      recipients,
    }
  }
  return {
    name: '',
    task_description: '',
    current_context: '',
    success_criteria: '',
    status: 'Draft',
    cadence: 'time_slot',
    days_to_run: dayNames.slice(0, 5),
    time_to_run: 'Morning',
    update_style: 'briefing',
    notify_when: 'every_run',
    completion_rule: 'manual_archive',
    project: '',
    tag: '',
    recipients: [],
  }
}

type Props = {
  item: Automation | null
  recipients: Recipient[]
  onClose: () => void
  onSave: (draft: AutomationInput) => Promise<void>
}

export default function AutomationEditor({ item, recipients, onClose, onSave }: Props) {
  const [draft, setDraft] = useState(() => initialDraft(item))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const title = item ? 'Edit automation' : 'New automation'
  function change<K extends keyof AutomationInput>(field: K, value: AutomationInput[K]) {
    setDraft(current => ({ ...current, [field]: value }))
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await onSave(draft)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save automation.')
      setSaving(false)
    }
  }

  return (
    <Modal
      label={title}
      className="editor-dialog"
      onDismiss={() => {
        if (!saving) onClose()
      }}
    >
      <form className="editor-form" onSubmit={submit}>
        <header className="modal-head">
          <h2>{title}</h2>
          <button
            type="button"
            className="icon-button"
            disabled={saving}
            onClick={onClose}
            aria-label="Close editor"
          >
            <X size={20} />
          </button>
        </header>
        <div className="modal-body">
          <label className="field">
            Name
            <input
              required
              maxLength={160}
              value={draft.name}
              onChange={e => change('name', e.target.value)}
              placeholder="e.g. Morning reading list"
            />
          </label>
          <label className="field">
            Task description
            <textarea
              required
              rows={3}
              maxLength={12000}
              value={draft.task_description}
              onChange={e => change('task_description', e.target.value)}
              placeholder="What should this automation keep you updated on?"
            />
          </label>
          <div className="field-pair">
            <label className="field">
              Project / topic
              <input
                maxLength={120}
                value={draft.project}
                onChange={e => change('project', e.target.value)}
              />
            </label>
            <label className="field">
              Tag
              <input maxLength={120} value={draft.tag} onChange={e => change('tag', e.target.value)} />
            </label>
          </div>
          <label className="field">
            Working context<small>Notes carried forward between runs.</small>
            <textarea
              rows={2}
              maxLength={24000}
              value={draft.current_context}
              onChange={e => change('current_context', e.target.value)}
            />
          </label>
          <div className="field-pair">
            <label className="field">
              Status
              <select
                value={draft.status}
                onChange={e => change('status', e.target.value as AutomationInput['status'])}
              >
                {['Draft', 'Ready', 'Resolved', 'Archived'].map(value => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label className="field">
              Completion rule
              <select
                value={draft.completion_rule}
                onChange={e =>
                  change('completion_rule', e.target.value as AutomationInput['completion_rule'])
                }
              >
                {Object.entries(completionRuleLabels).map(([v, label]) => (
                  <option key={v} value={v}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="field">
            Success criteria
            <small>
              {draft.completion_rule === 'success_criteria'
                ? 'Required for automatic resolution.'
                : 'Optional for manually archived items.'}
            </small>
            <textarea
              rows={2}
              maxLength={6000}
              required={draft.completion_rule === 'success_criteria'}
              value={draft.success_criteria}
              onChange={e => change('success_criteria', e.target.value)}
            />
          </label>
          <fieldset>
            <legend>Schedule</legend>
            <div className="choice-row">
              <label className="choice">
                <input
                  type="radio"
                  name="cadence"
                  checked={draft.cadence === 'time_slot'}
                  onChange={() =>
                    setDraft({ ...draft, cadence: 'time_slot', time_to_run: draft.time_to_run || 'Morning' })
                  }
                />
                <Clock3 size={17} /> Morning or evening
              </label>
              <label className="choice">
                <input
                  type="radio"
                  name="cadence"
                  checked={draft.cadence === 'hourly'}
                  onChange={() => setDraft({ ...draft, cadence: 'hourly', time_to_run: null })}
                />
                <Activity size={17} /> Hourly
              </label>
            </div>
            {draft.cadence === 'time_slot' && (
              <label className="field">
                Time slot
                <select
                  value={draft.time_to_run ?? 'Morning'}
                  onChange={e => change('time_to_run', e.target.value as AutomationInput['time_to_run'])}
                >
                  <option value="Morning">Morning · 07:00</option>
                  <option value="Evening">Evening · 21:00</option>
                </select>
              </label>
            )}
            <div className="weekday-select" role="group" aria-label="Days to run">
              {dayNames.map(day => (
                <button
                  type="button"
                  key={day}
                  aria-label={day}
                  aria-pressed={draft.days_to_run.includes(day)}
                  onClick={() =>
                    change(
                      'days_to_run',
                      draft.days_to_run.includes(day)
                        ? draft.days_to_run.filter(d => d !== day)
                        : [...draft.days_to_run, day],
                    )
                  }
                >
                  {day.slice(0, 2)}
                </button>
              ))}
            </div>
            <p className="field-hint">Times use Europe/Copenhagen.</p>
            {!draft.days_to_run.length && <p className="field-warning">Select at least one weekday.</p>}
          </fieldset>
          <fieldset>
            <legend>Delivery</legend>
            <div className="field-pair">
              <label className="field">
                Update style
                <select
                  value={draft.update_style}
                  onChange={e => change('update_style', e.target.value as AutomationInput['update_style'])}
                >
                  {Object.entries(updateStyleLabels).map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Notify me
                <select
                  value={draft.notify_when}
                  onChange={e => change('notify_when', e.target.value as AutomationInput['notify_when'])}
                >
                  {Object.entries(notifyWhenLabels).map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <strong className="recipient-title">Send to</strong>
            {recipients.map(person => (
              <label key={person.id} className="recipient">
                <input
                  type="checkbox"
                  checked={draft.recipients.includes(person.id)}
                  onChange={e =>
                    change(
                      'recipients',
                      e.target.checked
                        ? [...draft.recipients, person.id]
                        : draft.recipients.filter(id => id !== person.id),
                    )
                  }
                />
                {person.name}
              </label>
            ))}
            {!recipients.length ? (
              <p className="field-warning">No Home Assistant Inbox recipients are available.</p>
            ) : (
              !draft.recipients.length && <p className="field-hint">Select at least one recipient.</p>
            )}
          </fieldset>
        </div>
        <footer className="modal-foot">
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <div>
            <button type="button" className="secondary-button" disabled={saving} onClick={onClose}>
              Cancel
            </button>
            <button
              className="primary-button"
              disabled={saving || !draft.days_to_run.length || !draft.recipients.length || !recipients.length}
            >
              <Check size={17} />
              {saving ? 'Saving…' : 'Save automation'}
            </button>
          </div>
        </footer>
      </form>
    </Modal>
  )
}
