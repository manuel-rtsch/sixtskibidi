import { useState } from 'react'
import { cancelReservation, lookupReservation, previewCancellation } from '../api.js'
import { money } from '../lib/shop.js'

const EMPTY = { reservation_number: '', last_name: '', email: '' }

function Stop({ label, stop }) {
  return (
    <div>
      <small>{label}</small>
      <strong>{stop.location ?? '–'}</strong>
      <span>{[stop.date, stop.time].filter(Boolean).join(' · ')}</span>
    </div>
  )
}

export default function Garage() {
  const [who, setWho] = useState(EMPTY)
  const [details, setDetails] = useState(null)
  const [cancel, setCancel] = useState(null) // { cost: {amount, currency}, can_cancel, reason } while the player decides
  const [cancelled, setCancelled] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const set = (key) => (e) => setWho({ ...who, [key]: e.target.value })
  const run = async (job) => {
    setBusy(true)
    setError('')
    try {
      await job()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const identity = () => ({ reservation_number: who.reservation_number.trim(), last_name: who.last_name.trim(), email: who.email.trim() })

  const find = (e) => {
    e.preventDefault()
    return run(async () => {
      setCancel(null)
      setCancelled(false)
      setDetails(await lookupReservation(identity()))
    })
  }

  const askCost = () =>
    run(async () => {
      const preview = await previewCancellation(identity())
      // Sixt names no cost: nothing is added to the player's bill, so "0" is what we ask them to agree to.
      setCancel({ ...preview, cost: preview.cancellation_cost ?? { amount: 0, currency: details.currency ?? 'EUR' } })
    })

  const confirmCancel = () =>
    run(async () => {
      await cancelReservation(identity(), cancel.cost)
      setCancel(null)
      setCancelled(true)
      setDetails(await lookupReservation(identity()))
    })

  const confirmed = details?.status === 'confirmed'

  return (
    <section className="garage">
      <h1 className="garage__title">My Garage</h1>
      <form className="panel" onSubmit={find}>
        <label className="field"><span>Reservation number</span>
          <input value={who.reservation_number} onChange={set('reservation_number')} autoComplete="off" required /></label>
        <label className="field"><span>Driver's last name</span>
          <input value={who.last_name} onChange={set('last_name')} autoComplete="family-name" required /></label>
        <label className="field"><span>Email</span>
          <input type="email" value={who.email} onChange={set('email')} autoComplete="email" required /></label>
        <button type="submit" className="btn btn--primary btn--wide" disabled={busy}>{busy && !details ? 'Looking…' : 'Find my reservation'}</button>
      </form>

      {error && <p className="notice notice--error" role="alert">{error}</p>}
      {cancelled && <p className="notice" role="status">Your reservation is cancelled.</p>}

      {!details && (
        <aside className="panel garage__hint">
          <h2>Your reservation, one place</h2>
          <p>Enter the number, the driver's last name and the email from your confirmation.</p>
          <p>You can cancel here. We show you the cost first and only cancel after your second yes.</p>
        </aside>
      )}

      {details && (
        <article className="panel garage__card">
          {details.vehicle?.image_url && <img src={details.vehicle.image_url} alt="" />}
          <h2>{details.vehicle?.title ?? 'Your car'}</h2>
          <p className={`garage__status garage__status--${details.status}`}>{details.status}</p>
          <div className="garage__stops">
            <Stop label="Pickup" stop={details.pickup} />
            <Stop label="Return" stop={details.dropoff} />
          </div>
          {details.total_price != null && (
            <p className="garage__total">Total <strong>{money(details.total_price, details.currency ?? 'EUR')}</strong> · pay at pickup</p>
          )}

          {confirmed && !cancel && (
            <button type="button" className="btn btn--ghost btn--wide" onClick={askCost} disabled={busy}>Cancel reservation</button>
          )}
          {cancel && cancel.can_cancel === false && (
            <p className="notice notice--error">This reservation cannot be cancelled{cancel.reason ? `: ${cancel.reason}` : '.'}</p>
          )}
          {cancel && cancel.can_cancel !== false && (
            <div className="garage__cancel">
              <p>
                {cancel.cost.amount > 0
                  ? <>Cancelling costs <strong>{money(cancel.cost.amount, cancel.cost.currency)}</strong>. This cannot be undone.</>
                  : <>Cancelling is free. This cannot be undone.</>}
              </p>
              <button type="button" className="btn btn--primary" onClick={confirmCancel} disabled={busy}>Yes, cancel it</button>
              <button type="button" className="btn btn--ghost" onClick={() => setCancel(null)} disabled={busy}>Keep it</button>
            </div>
          )}
        </article>
      )}
    </section>
  )
}
