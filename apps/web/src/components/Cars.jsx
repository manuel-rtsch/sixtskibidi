import { useEffect, useRef, useState } from 'react'
import { daysFromNow, fetchLocations, fetchOffers } from '../api.js'
import { daysBetween, mergeOffers, money } from '../lib/shop.js'

// Munich airport is the default so the page shows cars right away (also works offline in mock mode).
const DEFAULT_PLACE = { location_id: 'BRANCH:11', title: 'München Flughafen' }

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

export default function Cars({ onBook }) {
  const [place, setPlace] = useState(DEFAULT_PLACE)
  const [query, setQuery] = useState(DEFAULT_PLACE.title)
  const [suggestions, setSuggestions] = useState([])
  const [pickupDate, setPickupDate] = useState(daysFromNow(1))
  const [returnDate, setReturnDate] = useState(daysFromNow(4))
  const [transmission, setTransmission] = useState('')
  const [electricOnly, setElectricOnly] = useState(false)
  const [minPassengers, setMinPassengers] = useState('')

  const [result, setResult] = useState(null) // { offers, page, totalPages, totalOffers, matrixId, params }
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const lookup = useRef(0) // ignores answers of outdated location lookups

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

  const search = async () => {
    if (!place) return setError('Pick a pickup location from the list.')
    if (returnDate < pickupDate) return setError('The return date must not be before the pickup date.')
    const params = {
      pickup_location_id: place.location_id,
      pickup_date: pickupDate,
      return_date: returnDate,
      transmission,
      electric_only: electricOnly,
      min_passengers: minPassengers,
    }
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
  useEffect(() => {
    search()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const book = (car) =>
    onBook({
      offer: car,
      offerMatrixId: result.matrixId,
      search: { pickup_location_id: result.params.pickup_location_id, pickup_date: result.params.pickup_date, return_date: result.params.return_date },
    })

  const days = result ? daysBetween(result.params.pickup_date, result.params.return_date) : 1

  return (
    <section className="cars">
      <form className="panel search" onSubmit={(e) => { e.preventDefault(); search() }}>
        <label className="field">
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

        <div className="search__row">
          <label className="field">
            <span>Pickup</span>
            <input type="date" value={pickupDate} min={daysFromNow(0)} onChange={(e) => setPickupDate(e.target.value)} required />
          </label>
          <label className="field">
            <span>Return</span>
            <input type="date" value={returnDate} min={pickupDate} onChange={(e) => setReturnDate(e.target.value)} required />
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
          <label className="field">
            <span>Seats</span>
            <select value={minPassengers} onChange={(e) => setMinPassengers(e.target.value)}>
              <option value="">Any</option>
              <option value="4">4+</option>
              <option value="5">5+</option>
              <option value="7">7+</option>
            </select>
          </label>
        </div>

        <label className="check">
          <input type="checkbox" checked={electricOnly} onChange={(e) => setElectricOnly(e.target.checked)} />
          <span>Electric cars only</span>
        </label>

        <button type="submit" className="btn btn--primary btn--wide" disabled={loading}>
          {loading && !result ? 'Searching…' : 'Search cars'}
        </button>
      </form>

      {error && <p className="notice notice--error" role="alert">{error}</p>}

      {result && (
        <>
          <p className="results-info">
            {result.totalOffers === 0 ? 'No cars match your search.' : `${result.totalOffers} cars, cheapest first`}
          </p>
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
    </section>
  )
}
