import type { FilterChip } from '../types'

export function FilterChips({
  chips,
  onRemove,
  disabled,
}: {
  chips: FilterChip[]
  onRemove: (group: string) => void
  disabled: boolean
}) {
  if (chips.length === 0) {
    return <p className="chips-empty">No filters yet — describe what you're looking for.</p>
  }

  return (
    <ul className="chips">
      {chips.map((chip) => (
        <li key={`${chip.group}:${chip.label}`} className="chip">
          <span>{chip.label}</span>
          <button
            type="button"
            aria-label={`Remove ${chip.label}`}
            onClick={() => onRemove(chip.group)}
            disabled={disabled}
          >
            ×
          </button>
        </li>
      ))}
    </ul>
  )
}
