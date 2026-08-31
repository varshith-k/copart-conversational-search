/** Mirrors the Pydantic models in `backend/app/api/schemas.py`. */

export interface Vehicle {
  lot_number: string
  vin: string | null
  year: number | null
  make: string
  model: string | null
  model_detail: string | null
  trim: string | null
  body_style: string | null
  vehicle_type: string | null
  exterior_color: string | null
  odometer: number | null
  odometer_brand: string
  primary_damage: string | null
  secondary_damage: string | null
  title_code: string | null
  title_category: string
  title_label: string | null
  title_state: string | null
  has_keys: boolean | null
  run_condition: string
  engine: string | null
  cylinders: number | null
  drivetrain: string | null
  transmission: string | null
  fuel_type: string | null
  repair_cost_usd: number | null
  estimated_retail_value_usd: number | null
  current_bid_usd: number | null
  buy_it_now_usd: number | null
  sale_date: string | null
  sale_status: string | null
  yard_name: string | null
  location_city: string | null
  location_state: string | null
  location_zip: string | null
  location_country: string | null
  image_url: string | null
  lot_url: string
}

export interface FilterChip {
  group: string
  label: string
}

export interface RelaxationSuggestion {
  group: string
  result_count: number
}

export interface TurnResponse {
  conversation_id: string
  reply: string
  filters: Record<string, unknown>
  chips: FilterChip[]
  vehicles: Vehicle[]
  total: number
  limit: number
  offset: number
  has_more: boolean
  extractor: string
  interpretation: string[]
  suggestions: RelaxationSuggestion[]
}

export interface ConversationResponse {
  conversation_id: string
  filters: Record<string, unknown>
  chips: FilterChip[]
  turns: { user_message: string; assistant_message: string; result_count: number }[]
}

export interface Health {
  status: string
  inventory_count: number
  extractor: string
}

export interface InventoryMeta {
  total_lots: number
  makes: string[]
  states: string[]
  damage_types: string[]
  unavailable_fields: string[]
}

export type SortOrder =
  | 'relevance'
  | 'year_desc'
  | 'year_asc'
  | 'odometer_asc'
  | 'sale_date_asc'

export interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
}
