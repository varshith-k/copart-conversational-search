import type { InventoryMeta } from '../types'

const FIELD_LABELS: Record<string, string> = {
  current_bid_usd: 'bid amounts',
  buy_it_now_usd: 'Buy It Now prices',
  estimated_retail_value_usd: 'estimated retail values',
  vin: 'VINs',
  image_url: 'photos',
}

/**
 * Copart withholds some columns from its public export. Saying so up front is
 * the difference between "price search is broken" and "this data isn't published".
 */
export function ExportNotice({ meta }: { meta: InventoryMeta }) {
  const withheld = meta.unavailable_fields
    .map((field) => FIELD_LABELS[field] ?? field)
    .filter(Boolean)

  if (withheld.length === 0) return null

  return (
    <div className="banner notice">
      <strong>Heads up:</strong> this Copart export publishes no {list(withheld)}, so
      those fields are empty and a price filter matches no lots. Every other
      attribute — lot number, damage, title, odometer, location — is real.
    </div>
  )
}

function list(items: string[]): string {
  if (items.length === 1) return items[0] as string
  return `${items.slice(0, -1).join(', ')} or ${items[items.length - 1]}`
}
