import { AudioLines, BookOpen, GitCompareArrows, Orbit } from 'lucide-react'
import type { Automation, ItemStatus, UpdateStyle } from './types'

const styleIcons = { briefing: BookOpen, changes: GitCompareArrows, status_check: AudioLines }

export function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <Orbit size={23} />
      </span>
      HomeCompute
    </div>
  )
}

export function ItemSymbol({ style }: { style: UpdateStyle }) {
  const Icon = styleIcons[style]
  return (
    <span aria-hidden="true" className={`item-symbol ${style}`}>
      <Icon size={19} />
    </span>
  )
}

export function StatusBadge({ status }: { status: ItemStatus }) {
  return <span className={`status-badge ${status.toLowerCase()}`}>{status}</span>
}

export function cadenceLabel(item: Automation) {
  if (item.cadence === 'hourly') return 'Hourly'
  return item.time_to_run === 'Morning' ? 'Morning · 07:00' : 'Evening · 21:00'
}

export function displayDate(value: string | null) {
  if (!value) return 'Never run'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(value),
  )
}
