import type { RelaxationSuggestion, SortOrder, Vehicle } from '../types'
import { VehicleCard } from './VehicleCard'

const SORTS: { value: SortOrder; label: string }[] = [
  { value: 'relevance', label: 'Best match' },
  { value: 'year_desc', label: 'Newest' },
  { value: 'odometer_asc', label: 'Lowest miles' },
  { value: 'sale_date_asc', label: 'Selling soonest' },
]

export function Results({
  vehicles,
  total,
  hasMore,
  pending,
  loadingMore,
  sort,
  suggestions,
  onSortChange,
  onLoadMore,
  onRelax,
}: {
  vehicles: Vehicle[]
  total: number
  hasMore: boolean
  pending: boolean
  loadingMore: boolean
  sort: SortOrder
  suggestions: RelaxationSuggestion[]
  onSortChange: (sort: SortOrder) => void
  onLoadMore: () => void
  onRelax: (group: string) => void
}) {
  return (
    <section className="results" aria-label="Results">
      <div className="results-head">
        <h2>
          {total.toLocaleString()} {total === 1 ? 'lot' : 'lots'}
        </h2>
        <label className="sort">
          Sort
          <select
            value={sort}
            onChange={(event) => onSortChange(event.target.value as SortOrder)}
            disabled={pending || total === 0}
          >
            {SORTS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {vehicles.length === 0 && !pending && (
        <div className="empty">
          <p>No lots match every filter.</p>
          {suggestions.length > 0 && (
            <>
              <p className="muted">Try dropping one:</p>
              <div className="relax">
                {suggestions.map((suggestion) => (
                  <button key={suggestion.group} type="button" onClick={() => onRelax(suggestion.group)}>
                    {suggestion.group.replace('_', ' ')} → {suggestion.result_count.toLocaleString()} lots
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      <div className="grid">
        {vehicles.map((vehicle) => (
          <VehicleCard key={vehicle.lot_number} vehicle={vehicle} />
        ))}
      </div>

      {hasMore && (
        <button className="load-more" type="button" onClick={onLoadMore} disabled={loadingMore}>
          {loadingMore ? 'Loading…' : 'Load more'}
        </button>
      )}
    </section>
  )
}
