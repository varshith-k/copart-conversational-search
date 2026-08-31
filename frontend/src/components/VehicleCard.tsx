import type { Vehicle } from '../types'
import { location, money, odometer, runCondition, saleDate, titleLabel, vehicleTitle } from '../format'

const TITLE_TONE: Record<string, string> = {
  clean: 'tone-good',
  rebuilt: 'tone-warn',
  salvage: 'tone-warn',
  non_repairable: 'tone-bad',
}

export function VehicleCard({ vehicle }: { vehicle: Vehicle }) {
  const bid = money(vehicle.current_bid_usd)
  const repair = money(vehicle.repair_cost_usd)
  const sale = saleDate(vehicle.sale_date)

  return (
    <article className="card">
      <header className="card-head">
        <h3>{vehicleTitle(vehicle)}</h3>
        <span className="lot">Lot #{vehicle.lot_number}</span>
      </header>

      <div className="card-badges">
        <span className={`badge ${TITLE_TONE[vehicle.title_category] ?? ''}`}>
          {titleLabel(vehicle)}
        </span>
        <span className="badge">{runCondition(vehicle)}</span>
        {vehicle.has_keys !== null && (
          <span className="badge">{vehicle.has_keys ? 'Keys' : 'No keys'}</span>
        )}
      </div>

      <dl className="card-facts">
        <Fact label="Current bid" value={bid} fallback="Not published in this export" />
        <Fact label="Odometer" value={odometer(vehicle)} />
        <Fact label="Damage" value={vehicle.primary_damage} fallback="Not reported" />
        <Fact label="Location" value={location(vehicle)} />
        {repair && <Fact label="Repair est." value={repair} />}
        {sale && <Fact label="Sale date" value={sale} />}
      </dl>

      <a className="card-link" href={vehicle.lot_url} target="_blank" rel="noreferrer">
        View lot on Copart →
      </a>
    </article>
  )
}

function Fact({
  label,
  value,
  fallback,
}: {
  label: string
  value: string | null
  fallback?: string
}) {
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd className={value ? '' : 'muted'}>{value ?? fallback ?? 'Unknown'}</dd>
    </div>
  )
}
