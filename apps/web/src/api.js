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

// --- Flight ticket: a picture becomes a search with a pickup time that fits the landing -------------------

const TICKET_TYPES = ['image/png', 'image/jpeg', 'image/webp']
const SMALL_ENOUGH = 1_500_000 // bytes: bigger pictures are shrunk first (faster upload, fewer tokens for the model)
const MAX_SIDE = 1600 // pixels
const MAX_BYTES = 6 * 1024 * 1024 // the backend refuses more

function shrink(file) {
  return createImageBitmap(file).then((bitmap) => {
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return new Promise((resolve, reject) => canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('no blob'))), 'image/jpeg', 0.85))
  })
}

async function prepareTicketImage(file) {
  if (!TICKET_TYPES.includes(file.type)) {
    throw new ApiError('Please choose a PNG, JPEG or WebP picture. A screenshot of the ticket works best.')
  }
  let blob = file
  if (file.size > SMALL_ENOUGH && typeof createImageBitmap === 'function' && typeof document !== 'undefined') {
    try {
      blob = await shrink(file)
    } catch {
      blob = file // the original is still fine if it is small enough
    }
  }
  if (blob.size > MAX_BYTES) throw new ApiError('The picture is too large (6 MB at most).')
  return blob
}

function toBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '')
    reader.onerror = () => reject(new ApiError('The picture could not be read.'))
    reader.readAsDataURL(blob)
  })
}

/** Reads a flight ticket (picture) and resolves to the same shape as `askConcierge`, plus `ticket`
 *  ({ flight_number, arrival_airport, arrival_date, arrival_time, terminal, pickup_time, buffer_minutes }).
 *  With `purpose: 'return'` the picture is the return flight: it completes `previous` (the current search) with the
 *  return date and time and resolves with `return_ticket` instead. */
export async function askTicket(file, { purpose = 'arrival', previous } = {}) {
  const blob = await prepareTicketImage(file)
  return request('POST', '/api/concierge/ticket', {
    body: { image_base64: await toBase64(blob), mime_type: blob.type, purpose, previous },
  })
}

// --- AI picks: the model chooses the best cars of a search for the wishes of the player --------------------

/** `params` is the search that produced the list (same fields as the offers search). Resolves to
 *  { ai, model, picks: [{ car, reason }], offer_matrix_id }. The model only chooses among the real offers of that search. */
export function curate(params, wish) {
  const body = { wish }
  for (const key of ['pickup_location_id', 'pickup_date', 'return_date', 'pickup_time', 'return_time', 'transmission']) {
    if (params[key]) body[key] = params[key]
  }
  if (params.electric_only) body.electric_only = true
  if (Number(params.min_passengers)) body.min_passengers = Number(params.min_passengers)
  if (Number(params.min_bags)) body.min_bags = Number(params.min_bags)
  return request('POST', '/api/curate', { body })
}
