import Icon from './Icon.jsx'
import { useEffect, useRef, useState } from 'react'
import * as api from '../api.js'
import {
  NO_PROTECTION_ID, addonQuantities, allRequiredAccepted, changedAddons, consentIds, money, noticeTerms,
  phoneLooksValid, requiredTerms, stripLinks, textMessageTerms,
} from '../lib/shop.js'

const STEPS = [
  { id: 'mileage', title: 'Mileage' },
  { id: 'protection', title: 'Protection' },
  { id: 'extras', title: 'Extras' },
  { id: 'driver', title: 'Driver' },
  { id: 'summary', title: 'Review' },
]

const DEMO_DRIVER = {
  first_name: 'Max', last_name: 'Mustermann', email: 'max.mustermann@example.com',
  phone_number: '+49 151 12345678', date_of_birth: '1999-05-17',
}

/** Loads data when the step opens (and again when `deps` change). */
function useLoad(load, deps) {
  const [state, setState] = useState({ data: null, error: '' })
  useEffect(() => {
    let alive = true
    load()
      .then((data) => alive && setState({ data, error: '' }))
      .catch((e) => alive && setState({ data: null, error: e.message }))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return state
}

function StepFrame({ title, hint, data, error, problem, busy, disabled, onNext, nextLabel = 'Continue', onBack, children }) {
  return (
    <section className="step">
      <h2 className="step__title">{title}</h2>
      {hint && <p className="step__hint">{hint}</p>}
      {!data && !error && <p className="notice">Loading…</p>}
      {error && <p className="notice notice--error" role="alert">{error}</p>}
      {data && children}
      {problem && <p className="notice notice--error" role="alert">{problem}</p>}
      <div className="step__actions">
        {onBack && <button type="button" className="btn btn--ghost" onClick={onBack} disabled={busy}>Back</button>}
        <button type="button" className="btn btn--primary step__next" onClick={onNext} disabled={busy || disabled || !data}>
          {busy ? 'Saving…' : nextLabel}
        </button>
      </div>
    </section>
  )
}

function Option({ selected, onSelect, title, subtitle, price }) {
  return (
    <button type="button" className={`option${selected ? ' option--on' : ''}`} onClick={onSelect} aria-pressed={selected}>
      <span className="option__main">
        <strong>{title}</strong>
        {subtitle && <small>{subtitle}</small>}
      </span>
      {price && <span className="option__price">{price}</span>}
    </button>
  )
}

/** Runs a save action; on success the step moves on, on failure the message is shown. */
function useSave() {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const run = async (action) => {
    setBusy(true)
    setProblem('')
    try {
      await action()
    } catch (e) {
      setProblem(e.message)
      setBusy(false)
    }
  }
  return { busy, problem, run }
}

function MileageStep({ id, onTotals, next }) {
  const { data, error } = useLoad(() => api.getMileagePlans(id), [id])
  const [choice, setChoice] = useState(null)
  const { busy, problem, run } = useSave()
  const current = data?.plans.find((p) => p.selected)?.plan_number
  const selected = choice ?? current

  return (
    <StepFrame
      title="How far will you drive?" hint="Sixt has picked a package for you, change it if you like."
      data={data} error={error} problem={problem} busy={busy}
      onNext={() => run(async () => {
        if (selected !== current) onTotals(await api.chooseMileage(id, selected))
        next()
      })}
    >
      {data?.plans.map((plan) => (
        <Option
          key={plan.plan_number} selected={plan.plan_number === selected} onSelect={() => setChoice(plan.plan_number)}
          title={plan.title}
          subtitle={plan.extra_km_cost ? `+${money(plan.extra_km_cost, data.currency)} for every extra km` : plan.description}
          price={plan.price?.label ?? 'Included'}
        />
      ))}
    </StepFrame>
  )
}

function ProtectionStep({ id, onTotals, next, back }) {
  const { data, error } = useLoad(() => api.getProtection(id), [id])
  const [choice, setChoice] = useState(null)
  const { busy, problem, run } = useSave()
  const current = data?.packages.find((p) => p.selected)?.id ?? NO_PROTECTION_ID
  const selected = choice ?? current

  return (
    <StepFrame
      title="Protection" hint="Optional. The more stars, the smaller your deductible."
      data={data} error={error} problem={problem} busy={busy} onBack={back}
      onNext={() => run(async () => {
        if (selected !== current) {
          onTotals(await api.chooseProtection(id, selected === NO_PROTECTION_ID ? null : selected))
        }
        next()
      })}
    >
      {data?.packages.map((pack) => (
        <Option
          key={pack.id} selected={pack.id === selected} onSelect={() => setChoice(pack.id)}
          title={`${pack.name}${pack.stars ? ` ${'★'.repeat(pack.stars)}` : ''}`}
          subtitle={[pack.deductible, ...pack.features.slice(0, 2)].filter(Boolean).join(' · ')}
          price={pack.price.label}
        />
      ))}
    </StepFrame>
  )
}

function ExtrasStep({ id, onTotals, next, back }) {
  const { data, error } = useLoad(() => api.getAddons(id), [id])
  const [changes, setChanges] = useState(null)
  const { busy, problem, run } = useSave()
  const quantities = changes ?? (data ? addonQuantities(data.addons) : {})
  const set = (code, value) => setChanges({ ...quantities, [code]: value })

  return (
    <StepFrame
      title="Extras" hint="Optional. Add what you need, skip the rest."
      data={data} error={error} problem={problem} busy={busy} onBack={back}
      onNext={() => run(async () => {
        const items = changedAddons(data.addons, quantities)
        if (items.length) onTotals(await api.chooseAddons(id, items))
        next()
      })}
    >
      {data?.addons.map((addon) => {
        const quantity = quantities[addon.charge_code] ?? 0
        const max = addon.max_quantity ?? 9
        return (
          <div key={addon.charge_code} className={`option option--row${quantity ? ' option--on' : ''}`}>
            <span className="option__main">
              <strong>{addon.name}</strong>
              <small>{addon.price.label}</small>
            </span>
            <span className="stepper">
              <button type="button" onClick={() => set(addon.charge_code, quantity - 1)} disabled={quantity <= 0} aria-label={`Fewer ${addon.name}`}>−</button>
              <output>{quantity}</output>
              <button type="button" onClick={() => set(addon.charge_code, quantity + 1)} disabled={quantity >= max} aria-label={`More ${addon.name}`}>+</button>
            </span>
          </div>
        )
      })}
    </StepFrame>
  )
}

const DRIVER_FIELDS = [
  ['first_name', 'First name', 'text', 'given-name'],
  ['last_name', 'Last name', 'text', 'family-name'],
  ['email', 'Email', 'email', 'email'],
  ['phone_number', 'Phone (with country code)', 'tel', 'tel'],
  ['date_of_birth', 'Date of birth', 'date', 'bday'],
]

function DriverStep({ id, onTotals, next, back }) {
  const [form, setForm] = useState({ first_name: '', last_name: '', email: '', phone_number: '', date_of_birth: '' })
  const [localProblem, setLocalProblem] = useState('')
  const { busy, problem, run } = useSave()

  const submit = () => {
    if (Object.values(form).some((value) => !value.trim())) return setLocalProblem('Please fill in all fields.')
    if (!phoneLooksValid(form.phone_number)) {
      return setLocalProblem('phone number: must include the country code, e.g. +49 151 12345678')
    }
    setLocalProblem('')
    return run(async () => {
      onTotals(await api.setDriver(id, { ...form, first_name: form.first_name.trim(), last_name: form.last_name.trim() }))
      next()
    })
  }

  return (
    <StepFrame
      title="Who is driving?" hint="The driver's details go on the reservation."
      data={{}} problem={localProblem || problem} busy={busy} onBack={back} onNext={submit}
    >
      {DRIVER_FIELDS.map(([name, label, type, autoComplete]) => (
        <label key={name} className="field">
          <span>{label}</span>
          <input
            type={type} value={form[name]} autoComplete={autoComplete}
            placeholder={name === 'phone_number' ? '+49 151 12345678' : undefined}
            onChange={(e) => setForm({ ...form, [name]: e.target.value })}
          />
        </label>
      ))}
      <button type="button" className="link" onClick={() => setForm(DEMO_DRIVER)}>Fill in demo data</button>
    </StepFrame>
  )
}

function SummaryStep({ id, onTotals, onDone, back }) {
  const [reload, setReload] = useState(0)
  const { data: summary, error } = useLoad(() => api.getSummary(id), [id, reload])
  const [textMessage, setTextMessage] = useState('no')
  const [accepted, setAccepted] = useState(new Set())
  const { busy, problem, run } = useSave()
  const [priceNote, setPriceNote] = useState('')

  useEffect(() => {
    if (summary) onTotals(summary)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [summary])

  const confirm = () => run(async () => {
    setPriceNote('')
    try {
      onDone({ ...(await api.confirmBooking(id, summary.total_price, consentIds(summary.terms, { textMessage, accepted }))), game_bonus: summary.game_bonus })
    } catch (e) {
      if (e.status === 409 && e.body?.total_price) {
        // The price moved since the player looked at it: show the new summary first.
        setPriceNote(`The price changed to ${money(e.body.total_price, e.body.currency)}. Please check the summary and confirm again.`)
        setReload((n) => n + 1)
        throw new Error('')
      }
      throw e
    }
  })

  const terms = summary?.terms ?? []
  const { yes, no } = textMessageTerms(terms)
  const toggle = (consentId) => {
    const next = new Set(accepted)
    next.has(consentId) ? next.delete(consentId) : next.add(consentId)
    setAccepted(next)
  }
  const fmt = (amount) => money(amount, summary.currency)
  const stop = (s) => [s.location, [s.date, s.time].filter(Boolean).join(' ')].filter(Boolean).join(' · ')

  return (
    <StepFrame
      title="Review and book" data={summary} error={error} problem={priceNote || problem} busy={busy} onBack={back}
      disabled={!summary || !allRequiredAccepted(terms, accepted)}
      nextLabel={summary ? `Confirm booking · ${fmt(summary.total_price)}` : 'Confirm booking'}
      onNext={confirm}
    >
      {summary && (
        <>
          <div className="panel summary">
            <p><b>{summary.vehicle.title}</b> <small>{summary.vehicle.subtitle}</small></p>
            <p><small>Pickup</small><br />{stop(summary.pickup) || '—'}</p>
            <p><small>Return</small><br />{stop(summary.dropoff) || '—'}</p>
            <p><small>Mileage</small><br />{summary.mileage?.name ?? '—'}</p>
            <p><small>Protection</small><br />{summary.protection?.name ?? 'No extra protection'}</p>
            {summary.extras.length > 0 && (
              <p><small>Extras</small><br />{summary.extras.map((e) => `${e.quantity} × ${e.name}`).join(', ')}</p>
            )}
            {summary.driver && <p><small>Driver</small><br />{summary.driver.first_name} {summary.driver.last_name}</p>}
          </div>

          <div className="panel breakdown">
            {summary.price_breakdown.filter((s) => s.type !== 'TOTAL').map((section) => (
              <div key={section.type} className="breakdown__section">
                <h3>{section.title}</h3>
                {section.lines.map((line) => (
                  <p key={line.description} className={line.amount < 0 ? 'breakdown__line breakdown__line--discount' : 'breakdown__line'}>
                    <span>{line.description}</span><span>{fmt(line.amount)}</span>
                  </p>
                ))}
              </div>
            ))}
            <p className="breakdown__total"><span>Total (incl. tax)</span><strong>{fmt(summary.total_price)}</strong></p>
            {summary.game_bonus && (
              <>
                <p className="breakdown__line breakdown__line--discount">
                  <span><Icon name="gift" /> {summary.game_bonus.name}</span><span>−{fmt(summary.game_bonus.amount)}</span>
                </p>
                <p className="breakdown__total"><span>You pay at pickup</span><strong>{fmt(summary.game_bonus.total_after_bonus)}</strong></p>
                <small>The game bonus is a simulated reward. Sixt confirms the total above.</small>
              </>
            )}
            {summary.payment_plan.toLowerCase().includes('pickup') && (
              <small>Nothing is charged now. You pay at pickup.</small>
            )}
          </div>

          {(yes || no) && (
            <fieldset className="panel choice">
              <legend>Updates about your rental</legend>
              {yes && (
                <label className="check"><input type="radio" name="text-message" checked={textMessage === 'yes'} onChange={() => setTextMessage('yes')} /><span>{stripLinks(yes.text)}</span></label>
              )}
              {no && (
                <label className="check"><input type="radio" name="text-message" checked={textMessage === 'no'} onChange={() => setTextMessage('no')} /><span>{stripLinks(no.text)}</span></label>
              )}
            </fieldset>
          )}

          {requiredTerms(terms).map((term) => (
            <label key={term.consent_id} className="check panel">
              <input type="checkbox" checked={accepted.has(term.consent_id)} onChange={() => toggle(term.consent_id)} />
              <span>{stripLinks(term.text)}</span>
            </label>
          ))}
          {noticeTerms(terms).map((term) => (
            <p key={term.consent_id} className="fineprint">{stripLinks(term.text)}</p>
          ))}
        </>
      )}
    </StepFrame>
  )
}

function DoneStep({ reservation, onClose }) {
  const demo = reservation.reservation_number.startsWith('MOCK')
  return (
    <section className="step step--done">
      <h2 className="step__title">You're booked!</h2>
      <p className="reservation">{reservation.reservation_number}</p>
      <p>Total {money(reservation.total_price, reservation.currency)}. Nothing was charged, you pay at pickup.</p>
      {reservation.game_bonus && (
        <p className="notice"><Icon name="gift" /> Game bonus (simulated): you would pay {money(reservation.game_bonus.total_after_bonus, reservation.currency)} at pickup.</p>
      )}
      {demo && <p className="notice">Demo mode: this reservation was not created at Sixt.</p>}
      <button type="button" className="btn btn--primary btn--wide" onClick={onClose}>Back to cars</button>
    </section>
  )
}

export default function Checkout({ offer, offerMatrixId, search, gameProof, onClose }) {
  const [booking, setBooking] = useState(null)
  const [totals, setTotals] = useState({ total_price: offer.price_total, currency: offer.currency })
  const [stepIndex, setStepIndex] = useState(0)
  const [error, setError] = useState('')
  const [reservation, setReservation] = useState(null)
  const started = useRef(false)

  // One draft per checkout (the guard keeps React's double effect in development from creating two).
  useEffect(() => {
    if (started.current) return
    started.current = true
    api.createBooking(offerMatrixId, offer.offer_id, search, gameProof)
      .then((draft) => {
        setBooking(draft)
        setTotals({ total_price: draft.total_price, currency: draft.currency })
      })
      .catch((e) => setError(e.message))
  }, [offerMatrixId, offer.offer_id, search, gameProof])

  const onTotals = (t) => setTotals({ total_price: t.total_price, currency: t.currency })
  const next = () => setStepIndex((i) => Math.min(i + 1, STEPS.length - 1))
  const back = stepIndex > 0 ? () => setStepIndex((i) => i - 1) : undefined
  const step = STEPS[stepIndex].id
  const props = { id: booking?.booking_id, onTotals, next, back }

  return (
    <section className="checkout">
      <header className="checkout__head">
        <button type="button" className="link" onClick={onClose}>← Cars</button>
        <div className="checkout__car">
          <img src={offer.image_url} alt="" width="96" height="64" />
          <div>
            <strong>{offer.title}</strong>
            <small>Total</small>
            <span className="checkout__total">{money(totals.total_price, totals.currency)}</span>
          </div>
        </div>
      </header>

      {!reservation && (
        <ol className="steps" aria-label="Checkout steps">
          {STEPS.map((s, i) => (
            <li key={s.id} className={i === stepIndex ? 'steps__item steps__item--on' : i < stepIndex ? 'steps__item steps__item--done' : 'steps__item'}>
              {s.title}
            </li>
          ))}
        </ol>
      )}

      {error && <p className="notice notice--error" role="alert">{error}</p>}
      {!booking && !error && <p className="notice">Preparing your booking…</p>}

      {booking && !reservation && (
        <>
          {step === 'mileage' && <MileageStep key={step} {...props} />}
          {step === 'protection' && <ProtectionStep key={step} {...props} />}
          {step === 'extras' && <ExtrasStep key={step} {...props} />}
          {step === 'driver' && <DriverStep key={step} {...props} />}
          {step === 'summary' && <SummaryStep key={step} {...props} onDone={setReservation} />}
        </>
      )}
      {reservation && <DoneStep reservation={reservation} onClose={onClose} />}
    </section>
  )
}
