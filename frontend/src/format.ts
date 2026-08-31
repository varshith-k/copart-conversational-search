import type { Vehicle } from './types'

const RUN_CONDITION_LABELS: Record<string, string> = {
  run_and_drive: 'Runs & drives',
  starts: 'Starts',
  unknown: 'Condition unknown',
}

export function vehicleTitle(vehicle: Vehicle): string {
  const parts = [vehicle.year?.toString(), vehicle.make, vehicle.model]
  return parts.filter(Boolean).join(' ')
}

/** Copart brands odometers it cannot vouch for; showing the number alone would mislead. */
export function odometer(vehicle: Vehicle): string {
  if (vehicle.odometer === null) return 'Odometer not reported'
  const miles = `${vehicle.odometer.toLocaleString()} mi`
  if (vehicle.odometer_brand === 'actual') return miles
  if (vehicle.odometer_brand === 'not_actual') return `${miles} (not actual)`
  if (vehicle.odometer_brand === 'exempt') return `${miles} (exempt)`
  return `${miles} (unverified)`
}

export function money(value: number | null): string | null {
  if (value === null) return null
  return `$${Math.round(value).toLocaleString()}`
}

export function runCondition(vehicle: Vehicle): string {
  return RUN_CONDITION_LABELS[vehicle.run_condition] ?? 'Condition unknown'
}

export function location(vehicle: Vehicle): string {
  const parts = [vehicle.location_city, vehicle.location_state].filter(Boolean)
  return parts.length > 0 ? parts.join(', ') : (vehicle.yard_name ?? 'Location unknown')
}

export function titleLabel(vehicle: Vehicle): string {
  if (vehicle.title_label) return vehicle.title_label
  return vehicle.title_code ? `Title code ${vehicle.title_code}` : 'Title unknown'
}

export function saleDate(value: string | null): string | null {
  if (!value) return null
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}
