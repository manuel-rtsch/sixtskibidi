// Pure helpers for the Cars page and the checkout. No React, no network: easy to test.

/** 199.49 + "EUR" -> "€199.49". Falls back to plain text for an unknown currency code. */
export function money(amount, currency = 'EUR') {
  try {
    return new Intl.NumberFormat('en-IE', { style: 'currency', currency }).format(amount)
  } catch {
    return `${Number(amount).toFixed(2)} ${currency}`
  }
}

/** Whole days between two YYYY-MM-DD dates (at least 1). */
export function daysBetween(from, to) {
  const ms = new Date(`${to}T00:00:00Z`) - new Date(`${from}T00:00:00Z`)
  return Math.max(1, Math.round(ms / 86400000))
}

/** "2026-12-12", "15:30" -> "Sat 12 Dec 15:30" (the time is left out when there is none). */
export function whenLabel(date, time) {
  const [y, m, d] = date.split('-').map(Number)
  const day = new Date(y, m - 1, d).toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' }).replace(',', '')
  return time ? `${day} ${time}` : day
}

/** Sixt sends the page boundary offer twice. Appends `incoming` and drops offers already listed. */
export function mergeOffers(existing, incoming) {
  const seen = new Set(existing.map((offer) => offer.offer_id))
  return [...existing, ...incoming.filter((offer) => !seen.has(offer.offer_id))]
}

/** "Read the [Terms](/x.pdf) now" -> "Read the Terms now". The terms come with Markdown links. */
export function stripLinks(text) {
  return text.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
}

const TEXT_MESSAGE_TYPES = ['text_message_v2', 'no_text_message']

/** The two text-message terms are a yes/no choice, the user picks one of them. */
export function textMessageTerms(terms) {
  return {
    yes: terms.find((term) => term.type === 'text_message_v2') ?? null,
    no: terms.find((term) => term.type === 'no_text_message') ?? null,
  }
}

/** Terms the user has to tick before confirming (Sixt marks them `required`). */
export function requiredTerms(terms) {
  return terms.filter((term) => term.required)
}

/** Terms that are only shown (confirmation "none") or optional, but not the text-message choice. */
export function noticeTerms(terms) {
  return terms.filter((term) => !term.required && !TEXT_MESSAGE_TYPES.includes(term.type))
}

/**
 * The consent ids to send with the confirmation.
 * `textMessage` is 'yes', 'no' or null (no answer); `accepted` is the set of ticked required terms.
 */
export function consentIds(terms, { textMessage = null, accepted = new Set() } = {}) {
  const ids = requiredTerms(terms).filter((term) => accepted.has(term.consent_id)).map((term) => term.consent_id)
  const { yes, no } = textMessageTerms(terms)
  const chosen = textMessage === 'yes' ? yes : textMessage === 'no' ? no : null
  if (chosen) ids.push(chosen.consent_id)
  return ids
}

/** True when every required term has been ticked. */
export function allRequiredAccepted(terms, accepted) {
  return requiredTerms(terms).every((term) => accepted.has(term.consent_id))
}

/** Items to send to PUT /addons: only what differs from the quantities the server already knows. */
export function changedAddons(addons, quantities) {
  return addons
    .filter((addon) => (quantities[addon.charge_code] ?? 0) !== addon.quantity)
    .map((addon) => ({ charge_code: addon.charge_code, quantity: quantities[addon.charge_code] ?? 0 }))
}

/** Initial quantities of the add-ons listing: { charge_code: quantity } for the selected ones. */
export function addonQuantities(addons) {
  return Object.fromEntries(addons.filter((addon) => addon.quantity > 0).map((a) => [a.charge_code, a.quantity]))
}

/** Where a driver's phone number is rejected before we even ask the server (needs a country code). */
export function phoneLooksValid(phone) {
  return /^\+\d{1,3}[\d\s-]{5,15}$/.test(phone.trim())
}

export const NO_PROTECTION_ID = '999999'
