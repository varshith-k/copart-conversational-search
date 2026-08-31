import { describe, expect, it } from 'vitest'
import { location, money, odometer, titleLabel, vehicleTitle } from '../format'
import type { Vehicle } from '../types'

function vehicle(overrides: Partial<Vehicle> = {}): Vehicle {
  return {
    lot_number: '123',
    vin: null,
    year: 2020,
    make: 'TOYOTA',
    model: 'CAMRY',
    model_detail: null,
    trim: null,
    body_style: null,
    vehicle_type: 'sedan',
    exterior_color: null,
    odometer: 50_000,
    odometer_brand: 'actual',
    primary_damage: 'FRONT END',
    secondary_damage: null,
    title_code: 'CT',
    title_category: 'clean',
    title_label: 'Clear Title',
    title_state: 'FL',
    has_keys: true,
    run_condition: 'run_and_drive',
    engine: null,
    cylinders: null,
    drivetrain: null,
    transmission: null,
    fuel_type: null,
    repair_cost_usd: null,
    estimated_retail_value_usd: null,
    current_bid_usd: null,
    buy_it_now_usd: null,
    sale_date: null,
    sale_status: null,
    yard_name: 'FL - MIAMI',
    location_city: 'MIAMI',
    location_state: 'FL',
    location_zip: null,
    location_country: 'USA',
    image_url: null,
    lot_url: 'https://www.copart.com/lot/123',
    ...overrides,
  }
}

describe('vehicleTitle', () => {
  it('omits parts the export did not provide', () => {
    expect(vehicleTitle(vehicle())).toBe('2020 TOYOTA CAMRY')
    expect(vehicleTitle(vehicle({ year: null, model: null }))).toBe('TOYOTA')
  })
})

describe('odometer', () => {
  it('flags readings Copart cannot vouch for', () => {
    expect(odometer(vehicle())).toBe('50,000 mi')
    expect(odometer(vehicle({ odometer_brand: 'not_actual' }))).toBe('50,000 mi (not actual)')
    expect(odometer(vehicle({ odometer_brand: 'exempt' }))).toBe('50,000 mi (exempt)')
  })

  it('distinguishes a missing reading from zero', () => {
    expect(odometer(vehicle({ odometer: null }))).toBe('Odometer not reported')
    expect(odometer(vehicle({ odometer: 0 }))).toBe('0 mi')
  })
})

describe('money', () => {
  it('returns null for withheld values so the card can explain the gap', () => {
    expect(money(null)).toBeNull()
    expect(money(12_345.67)).toBe('$12,346')
  })
})

describe('titleLabel', () => {
  it('falls back to the raw Copart code when the meaning is undocumented', () => {
    expect(titleLabel(vehicle())).toBe('Clear Title')
    expect(titleLabel(vehicle({ title_label: null, title_code: 'BP' }))).toBe('Title code BP')
    expect(titleLabel(vehicle({ title_label: null, title_code: null }))).toBe('Title unknown')
  })
})

describe('location', () => {
  it('falls back to the yard when city and state are absent', () => {
    expect(location(vehicle())).toBe('MIAMI, FL')
    expect(location(vehicle({ location_city: null, location_state: null }))).toBe('FL - MIAMI')
  })
})
