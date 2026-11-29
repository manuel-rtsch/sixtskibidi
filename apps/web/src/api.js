// Client for the SIXTSKIBIDI backend (see backend/README.md).
// Override the address with VITE_API_URL, e.g. in apps/web/.env.local.
const API_BASE = import.meta.env?.VITE_API_URL ?? 'http://localhost:8000'

/** YYYY-MM-DD for today plus `days`. Sixt only offers cars for future dates. */
export function daysFromNow(days) {
  return new Date(Date.now() + days * 24 * 60 * 60 * 1000).toISOString().slice(0, 10)
}

/**
 * Play one round of the slot machine. The server draws the three reels and decides the verdict.
 * Resolves to { reels: [{ rarity, body, sprite, car }], won, prize, win_chance, ... }.
 * Rejects with an Error whose message is safe to show to the player.
 */
export async function playSlot(search) {
  let res
  try {
    res = await fetch(`${API_BASE}/api/slot`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(search),
    })
  } catch {
    throw new Error('Cannot reach the server. Is the backend running?')
  }
  if (!res.ok) throw new Error(await errorMessage(res))
  return res.json()
}

async function errorMessage(res) {
  try {
    // Our own errors have a string `detail`. FastAPI's validation errors (422 for a malformed
    // request) have a list of objects, one per field.
    return messageFrom(await res.json(), res.status)
  } catch {
    return `Server error (${res.status})` // body was not JSON
  }
}

// ---------------------------------------------------------------------------------------------
// Cars page and booking flow (see backend/README.md, "Booking flow").
// ---------------------------------------------------------------------------------------------

/** An error from the backend. `status` is the HTTP status, `body` the parsed JSON (e.g. the new
 *  `total_price` after a 409 "price changed"). `message` is safe to show to the player. */
export class ApiError extends Error {
  constructor(message, { status = 0, body = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

function messageFrom(payload, status) {
  const detail = payload?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors: one object per field, e.g. "phone number: must include the country code".
    return detail
      .map((d) => {
        const field = d.loc?.[d.loc.length - 1]
        const msg = String(d.msg).replace(/^Value error, /, '')
        return typeof field === 'string' ? `${field.replace(/_/g, ' ')}: ${msg}` : msg
      })
      .join('; ')
  }
  return `Server error (${status})`
}

async function request(method, path, { query, body } = {}) {
  const url = new URL(`${API_BASE}${path}`)
  for (const [key, value] of Object.entries(query ?? {})) {
    // Unset filters are simply not sent (empty text, null, false).
    if (value !== undefined && value !== null && value !== '' && value !== false) url.searchParams.set(key, value)
  }
  let res
  try {
    res = await fetch(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('Cannot reach the server. Is the backend running?')
  }
  if (!res.ok) {
    let payload = null
    try {
      payload = await res.json()
    } catch {
      // not JSON, the generic message below is used
    }
    throw new ApiError(messageFrom(payload, res.status), { status: res.status, body: payload })
  }
  return res.json()
}

/** Location suggestions for a search text (at least 2 characters). */
export const fetchLocations = (query) => request('GET', '/api/locations', { query: { query } })

/** One page of offers (8, cheapest first). Pass `page` and `offer_matrix_id` for the next pages. */
export const fetchOffers = (params) => request('GET', '/api/offers', { query: params })

const booking = (id, path) => `/api/bookings/${encodeURIComponent(id)}/${path}`

/** `gameProof` is the signed win from the slot machine (optional); it adds the simulated game bonus to the summary. */
export const createBooking = (offerMatrixId, offerId, search, gameProof) =>
  request('POST', '/api/bookings', { body: { offer_matrix_id: offerMatrixId, offer_id: offerId, search, game_proof: gameProof } })
export const getMileagePlans = (id) => request('GET', booking(id, 'mileage-plans'))
export const chooseMileage = (id, planNumber) => request('PUT', booking(id, 'mileage-plan'), { body: { plan_number: planNumber } })
export const getProtection = (id) => request('GET', booking(id, 'protection'))
export const chooseProtection = (id, packageId) => request('PUT', booking(id, 'protection'), { body: { package_id: packageId } })
export const getAddons = (id) => request('GET', booking(id, 'addons'))
export const chooseAddons = (id, items) => request('PUT', booking(id, 'addons'), { body: { items } })
export const setDriver = (id, driver) => request('PUT', booking(id, 'driver'), { body: driver })
export const getSummary = (id) => request('GET', booking(id, 'summary'))
/** Final. Only call after the player said yes to the summary they saw (`agreedTotalPrice`). */
export const confirmBooking = (id, agreedTotalPrice, consentIds) =>
  request('POST', booking(id, 'confirm'), {
    body: { confirmed: true, agreed_total_price: agreedTotalPrice, consent_ids: consentIds },
  })

/** Turns a sentence into a checked search. `previous` is the `intent` of the last answer (for follow-ups).
 *  Resolves to { reply, ai, search, location, alternatives, assumptions, intent }; `ai` is false when the
 *  rule-based fallback answered instead of a language model. */
export const askConcierge = (text, previous) => request('POST', '/api/concierge', { body: { text, previous } })

// --- My Garage: look up and cancel a reservation (POST bodies, so name and email stay out of URLs) ---

export const lookupReservation = (who) => request('POST', '/api/reservations/lookup', { body: who })
/** Whether the reservation can be cancelled and what it costs. Cancels nothing. */
export const previewCancellation = (who) => request('POST', '/api/reservations/cancel-preview', { body: who })
/** Final. Only after the player has said yes to the cost from `previewCancellation`. */
export const cancelReservation = (who, cost) =>
  request('POST', '/api/reservations/cancel', {
    body: { ...who, confirmed: true, agreed_amount: cost.amount, agreed_currency: cost.currency },
  })
