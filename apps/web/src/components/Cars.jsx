import { useEffect, useRef, useState } from 'react'
import { askConcierge, askTicket, daysFromNow, fetchLocations, fetchOffers } from '../api.js'
import Hero from './Hero.jsx'
import Icon from './Icon.jsx'
import TicketButton from './TicketButton.jsx'
import { daysBetween, mergeOffers, money } from '../lib/shop.js'

// Munich airport is the default so the page shows cars right away (also works offline in mock mode).
const DEFAULT_PLACE = { location_id: 'BRANCH:11', title: 'München Flughafen' }

const EXAMPLES = [
  'Friday to Sunday, 4 people, Munich airport, electric',
  'Wochenende Frankfurt, Automatik, viel Gepäck',
  'Familie, Stuttgart, ab übermorgen eine Woche',
]

const SEAT_OPTIONS = [4, 5, 7]
const BAG_OPTIONS = [2, 3, 4, 5]

// The concierge may ask for a number that is not in the list (6 seats): show it instead of an empty select.
function NumberSelect({ label, value, onChange, options }) {
  const choices = value && !options.includes(Number(value)) ? [...options, Number(value)].sort((a, b) => a - b) : options
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Any</option>
        {choices.map((n) => <option key={n} value={String(n)}>{n}+</option>)}
      </select>
    </label>
  )
}

function CarCard({ car, days, onBook }) {
  return (
    <article className="car-card">
      <img className="car-card__photo" src={car.image_url} alt={car.title} loading="lazy" />
      <div className="car-card__body">
        <h2 className="car-card__title">{car.title}</h2>
        <ul className="car-card__tags">
          <li>{car.transmission === 'automatic' ? 'Automatic' : 'Manual'}</li>
          <li>{car.passengers} seats</li>
          <li>{car.bags} bags</li>
          {car.is_electric && <li className="tag--green">Electric</li>}
          {car.is_hybrid && <li className="tag--green">Hybrid</li>}
        </ul>
        <div className="car-card__buy">
          <div>
            <strong className="car-card__price">{money(car.price_total, car.currency)}</strong>
            <small>total for {days} {days === 1 ? 'day' : 'days'}</small>
          </div>
          <button type="button" className="btn btn--primary" onClick={() => onBook(car)}>Book</button>
        </div>
      </div>
    </article>
  )
}

export default function Cars({ onBook, onSpin, intro, introFile, onIntroUsed, startMode }) {
  const [place, setPlace] = useState(DEFAULT_PLACE)
  const [query, setQuery] = useState(DEFAULT_PLACE.title)
  const [suggestions, setSuggestions] = useState([])
  const [pickupDate, setPickupDate] = useState(daysFromNow(1))
  const [returnDate, setReturnDate] = useState(daysFromNow(4))
  const [pickupTime, setPickupTime] = useState('') // optional; a flight ticket fills it (landing plus time for the bags)
  const [returnTime, setReturnTime] = useState('')
  const [transmission, setTransmission] = useState('')
  const [electricOnly, setElectricOnly] = useState(false)
  const [minPassengers, setMinPassengers] = useState('')
  const [minBags, setMinBags] = useState('')

  const [result, setResult] = useState(null) // { offers, page, totalPages, totalOffers, matrixId, params }
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const lookup = useRef(0) // ignores answers of outdated location lookups

  const [sentence, setSentence] = useState('')
  const [asking, setAsking] = useState(false)
  // Two ways to search: tell the AI what you need, or set every filter yourself. The form is shared, so switching keeps the values.
  // 'ai' | 'manual'. Home can open the form directly (startMode), and so can ?mode=manual in the address.
  const [mode, setMode] = useState(() => (startMode === 'manual' || new URLSearchParams(location.search).get('mode') === 'manual' ? 'manual' : 'ai'))
  const [concierge, setConcierge] = useState(null) // { reply, ai, assumptions, alternatives, intent }

  // Location suggestions while typing (debounced).
  useEffect(() => {
    const text = query.trim()
    if (text.length < 2 || text === place?.title) {
      setSuggestions([])
      return undefined
    }
    const ticket = ++lookup.current
    const timer = setTimeout(async () => {
      try {
        const found = await fetchLocations(text)
        if (ticket === lookup.current) setSuggestions(found.locations.slice(0, 6))
      } catch {
        if (ticket === lookup.current) setSuggestions([])
      }
    }, 300)
    return () => clearTimeout(timer)
  }, [query, place])

  const pick = (location) => {
    setPlace(location)
    setQuery(location.title)
    setSuggestions([])
  }

  const formParams = (location = place) => ({
    pickup_location_id: location.location_id,
    pickup_date: pickupDate,
    return_date: returnDate,
    pickup_time: pickupTime,
    return_time: returnTime,
    transmission,
    electric_only: electricOnly,
    min_passengers: minPassengers,
    min_bags: minBags,
  })

  const runSearch = async (params) => {
    setLoading(true)
    setError('')
    try {
      const data = await fetchOffers(params)
      setResult({
        offers: data.offers, page: data.page, totalPages: data.total_pages,
        totalOffers: data.total_offers, matrixId: data.offer_matrix_id, params,
      })
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const search = () => {
    if (!place) return setError('Pick a pickup location from the list.')
    if (returnDate < pickupDate) return setError('The return date must not be before the pickup date.')
    return runSearch(formParams())
  }

  const loadMore = async () => {
    setLoading(true)
    setError('')
    try {
      // Same search and filters as the first page, plus the page number and the matrix id.
      const data = await fetchOffers({ ...result.params, page: result.page + 1, offer_matrix_id: result.matrixId })
      setResult((current) => ({ ...current, offers: mergeOffers(current.offers, data.offers), page: data.page }))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  // Show cars right away.
  // A sentence from the Home page goes to the concierge, otherwise the default search runs. Once per visit.
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    if (introFile) {
      onIntroUsed?.()
      readTicket(introFile)
    } else if (intro) {
      setSentence(intro)
      onIntroUsed?.()
      ask(intro)
    } else {
      search()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // --- AI concierge: a sentence becomes the form, then the search runs -------------------------

  // What the concierge understood (from a sentence or a flight ticket) fills the form, then the search runs.
  const applyAnswer = async (answer) => {
    const s = answer.search
    setConcierge({ reply: answer.reply, ai: answer.ai, model: answer.model, assumptions: answer.assumptions, alternatives: answer.alternatives, intent: answer.intent })
    setPickupDate(s.pickup_date)
    setReturnDate(s.return_date)
    setPickupTime(s.pickup_time ?? '')
    setReturnTime(s.return_time ?? '')
    setTransmission(s.transmission ?? '')
    setElectricOnly(s.electric_only)
    setMinPassengers(s.min_passengers ? String(s.min_passengers) : '')
    setMinBags(s.min_bags ? String(s.min_bags) : '')
    if (answer.location) {
      pick(answer.location)
      await runSearch({
        pickup_location_id: s.pickup_location_id, pickup_date: s.pickup_date, return_date: s.return_date,
        pickup_time: s.pickup_time ?? '', return_time: s.return_time ?? '',
        transmission: s.transmission ?? '', electric_only: s.electric_only,
        min_passengers: s.min_passengers ?? '', min_bags: s.min_bags ?? '',
      })
    } else {
      setPlace(null) // the concierge asks where to pick up the car
      setQuery('')
    }
  }

  const ask = async (given) => {
    const text = (typeof given === 'string' ? given : sentence).trim()
    if (!text || asking) return
    setAsking(true)
    setError('')
    try {
      await applyAnswer(await askConcierge(text, concierge?.intent))
    } catch (e) {
      setError(e.message)
    } finally {
      setAsking(false)
    }
  }

  // A picture of a flight ticket: the model reads landing time and airport, the backend plans the pickup.
  const [reading, setReading] = useState(false)
  const readTicket = async (file) => {
    if (!file || asking) return
    setAsking(true)
    setReading(true)
    setError('')
    try {
      await applyAnswer(await askTicket(file))
    } catch (e) {
      setError(e.message)
    } finally {
      setReading(false)
      setAsking(false)
    }
  }

  const chooseAlternative = (location) => {
    pick(location)
    runSearch(formParams(location))
  }

  const book = (car) =>
    onBook({
      offer: car,
      offerMatrixId: result.matrixId,
      search: {
        pickup_location_id: result.params.pickup_location_id, pickup_date: result.params.pickup_date, return_date: result.params.return_date,
        pickup_time: result.params.pickup_time || undefined, return_time: result.params.return_time || undefined,
      },
    })

  // The slot machine draws from the same place and dates as the search the player is looking at.
  const feelLucky = () => onSpin({
    pickup_location_id: result.params.pickup_location_id,
    pickup_date: result.params.pickup_date,
    return_date: result.params.return_date,
    pickup_time: result.params.pickup_time || undefined,
    return_time: result.params.return_time || undefined,
    // The same filters as the list: the slot machine only draws cars that fit (unset ones are left out).
    transmission: result.params.transmission || undefined,
    electric_only: result.params.electric_only || undefined,
    min_passengers: Number(result.params.min_passengers) || undefined,
    min_bags: Number(result.params.min_bags) || undefined,
  })

  const days = result ? daysBetween(result.params.pickup_date, result.params.return_date) : 1

  return (
    <section className="cars">
      <Hero sub="Tell us in one sentence what you need. The AI does the searching, you do the spinning.">
        Find your <em>ride</em>. Skip the <em>slop</em>.
      </Hero>
      <div className="cars__side">
      <div className="mode-switch" role="tablist" aria-label="How do you want to search?">
        <button type="button" role="tab" aria-selected={mode === 'ai'} className={mode === 'ai' ? 'is-active' : ''} onClick={() => setMode('ai')}>
          <Icon name="sparkles" /> AI search
        </button>
        <button type="button" role="tab" aria-selected={mode === 'manual'} className={mode === 'manual' ? 'is-active' : ''} onClick={() => setMode('manual')}>
          <Icon name="sliders" /> Manual search
        </button>
      </div>

      {mode === 'ai' && (
      <form className="panel concierge" onSubmit={(e) => { e.preventDefault(); ask() }}>
        <label className="field">
          <span>Tell me what you need</span>
          <textarea
            rows="2" value={sentence} maxLength={500} placeholder={EXAMPLES[0]}
            onChange={(e) => setSentence(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask() } }}
          />
        </label>
        <div className="concierge__chips">
          <TicketButton onFile={readTicket} disabled={asking} />
          {!concierge && EXAMPLES.map((example) => (
            <button key={example} type="button" onClick={() => setSentence(example)}>{example}</button>
          ))}
        </div>
        {reading && <p className="notice" role="status">Reading your ticket…</p>}
        <button type="submit" className="btn btn--primary btn--wide" disabled={asking || !sentence.trim()}>
          {asking ? 'Thinking…' : 'Find my car'}
        </button>
        {concierge && (
          <div className="concierge__reply" role="status">
            {concierge.ai && (
              <small className="concierge__badge">AI{concierge.model ? ` · ${concierge.model.split('/').pop()}` : ''}</small>
            )}
            <p>{concierge.reply}</p>
            {concierge.assumptions.length > 0 && (
              <ul>{concierge.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
            )}
            {concierge.alternatives.length > 0 && (
              <div className="concierge__chips" aria-label="Other locations">
                {concierge.alternatives.map((location) => (
                  <button key={location.location_id} type="button" onClick={() => chooseAlternative(location)}>{location.title}</button>
                ))}
              </div>
            )}
          </div>
        )}
      </form>
      )}

      {mode === 'manual' && (
      <form className="panel search" onSubmit={(e) => { e.preventDefault(); search() }}>
        <label className="field field--place">
          <span>Pickup &amp; return location</span>
          <input
            type="text" value={query} autoComplete="off" placeholder="City, airport or station"
            onChange={(e) => { setQuery(e.target.value); setPlace(null) }}
          />
          {suggestions.length > 0 && (
            <ul className="suggestions" role="listbox">
              {suggestions.map((s) => (
                <li key={s.location_id}>
                  <button type="button" onClick={() => pick(s)}>{s.title}</button>
                </li>
              ))}
            </ul>
          )}
        </label>

        <div className="search__row search__row--dates">
          <label className="field">
            <span>Pickup</span>
            <input type="date" value={pickupDate} min={daysFromNow(0)} onChange={(e) => setPickupDate(e.target.value)} required />
          </label>
          <label className="field">
            <span>Return</span>
            <input type="date" value={returnDate} min={pickupDate} onChange={(e) => setReturnDate(e.target.value)} required />
          </label>
        </div>

        <div className="search__more">
        <div className="search__row">
          <label className="field">
            <span>Pickup time</span>
            <input type="time" value={pickupTime} onChange={(e) => setPickupTime(e.target.value)} />
          </label>
          <label className="field">
            <span>Return time</span>
            <input type="time" value={returnTime} onChange={(e) => setReturnTime(e.target.value)} />
          </label>
        </div>
        <div className="search__row">
          <label className="field">
            <span>Gearbox</span>
            <select value={transmission} onChange={(e) => setTransmission(e.target.value)}>
              <option value="">Any</option>
              <option value="automatic">Automatic</option>
              <option value="manual">Manual</option>
            </select>
          </label>
          <NumberSelect label="Seats" value={minPassengers} onChange={setMinPassengers} options={SEAT_OPTIONS} />
          <NumberSelect label="Bags" value={minBags} onChange={setMinBags} options={BAG_OPTIONS} />
        </div>

        <label className="check">
          <input type="checkbox" checked={electricOnly} onChange={(e) => setElectricOnly(e.target.checked)} />
          <span>Electric cars only</span>
        </label>
        </div>

        <button type="submit" className="btn btn--primary btn--wide search__go" disabled={loading}>
          {loading && !result ? 'Searching…' : 'Search cars'}
        </button>
      </form>
      )}
      </div>

      <div className="cars__main">
      {error && <p className="notice notice--error" role="alert">{error}</p>}

      {result && (
        <>
          <p className="results-info">
            {result.totalOffers === 0 ? 'No cars match your search.' : `${result.totalOffers} cars, cheapest first`}
          </p>
          <button type="button" className="btn btn--ghost btn--wide" onClick={feelLucky}>
            <Icon name="dice" /> Feeling lucky? Let the slot machine pick
          </button>
          <div className="car-list">
            {result.offers.map((car) => (
              <CarCard key={car.offer_id} car={car} days={days} onBook={book} />
            ))}
          </div>
          {result.page < result.totalPages && (
            <button type="button" className="btn btn--ghost btn--wide" onClick={loadMore} disabled={loading}>
              {loading ? 'Loading…' : 'Show more cars'}
            </button>
          )}
        </>
      )}
      </div>
    </section>
  )
}
