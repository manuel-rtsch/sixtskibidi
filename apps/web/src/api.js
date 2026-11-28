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
    const { detail } = await res.json()
    // Our own errors have a string `detail`. FastAPI's validation errors (422 for a malformed
    // request) have a list of objects, each with a `msg`.
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join(', ')
  } catch {
    // body was not JSON, fall through
  }
  return `Server error (${res.status})`
}
