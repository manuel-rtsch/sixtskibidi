import { useEffect, useRef, useState } from 'react'
import { REEL_CARS } from '../data.js'
import { daysFromNow, playSlot } from '../api.js'
import { daysBetween, money } from '../lib/shop.js'
import Icon from './Icon.jsx'

const REEL_COUNT = 3
const LOOPS = 8 // repeats of the car list inside each strip
const STRIP_LENGTH = REEL_CARS.length * LOOPS
const SPIN_LOOPS = 4 // full cycles travelled per spin
const BASE_MS = 2200
const STAGGER_MS = 450
const IDLE_MESSAGE = 'Prize: Lambo for 1€!'
const SPINNING_MESSAGES = ['Spinning…', 'Fingers crossed…', 'Here we go…']
const ERROR_MESSAGE = 'Spin failed, try again' // details go to the browser console

// The status field is one line and about 22 characters wide ("JACKPOT! Lambo for 1€!" fits).
// Longer texts are cut with an ellipsis instead of overflowing the frame.
const STATUS_MAX = 22
const fit = (text) => (text.length > STATUS_MAX ? `${text.slice(0, STATUS_MAX - 1).trimEnd()}…` : text)

const strip = Array.from({ length: STRIP_LENGTH }, (_, i) => REEL_CARS[i % REEL_CARS.length])
// Only used for the reels' starting positions. The result of a spin comes from the backend.
const randomIndex = () => Math.floor(Math.random() * REEL_CARS.length)

// Without a search from the Cars page (tab opened directly) a spin searches Munich airport (BRANCH:11).
const demoSearch = () => ({
  pickup_location_id: 'BRANCH:11',
  pickup_date: daysFromNow(1),
  return_date: daysFromNow(4),
})

// Position of a body type ("suv", "sedan", ...) in the reel strip.
const typeIndex = (body) => Math.max(0, REEL_CARS.findIndex((car) => car.type === body))

// `sprites` maps strip cell -> image, to show the drawn rarity (the strip itself is all "common").
function Reel({ position, animating, duration, sprites }) {
  return (
    <div className="reel">
      <div
        className="reel__strip"
        style={{
          '--strip-length': STRIP_LENGTH,
          transform: `translateY(${(-position / STRIP_LENGTH) * 100}%)`,
          transition: animating ? `transform ${duration}ms cubic-bezier(0.18, 0.7, 0.2, 1)` : 'none',
        }}
      >
        {strip.map((car, i) => (
          <img key={i} src={sprites[i] ?? car.src} alt="" width="256" height="256" />
        ))}
      </div>
    </div>
  )
}

// What the player can do with the result: book the won car, or (no match) any of the three cars.
function Result({ round, search, days, onBook }) {
  // Only the won car carries the bonus; the proof is signed by the server for exactly that car.
  const book = (car) => onBook({ offer: car, offerMatrixId: round.offer_matrix_id, search, gameProof: round.won ? round.bonus?.proof : undefined })
  const cars = round.won ? [round.prize] : round.reels
  return (
    <div className={`spin-result${round.won ? ' spin-result--won' : ''}`} role="status">
      <h2>{round.won ? `You won a ${round.prize.rarity} car!` : 'No match this time'}</h2>
      {round.won && round.bonus && (
        <p className="spin-result__bonus"><Icon name="gift" /> Game bonus: <strong>−{money(round.bonus.amount, round.bonus.currency)}</strong> ({round.bonus.percent}%) when you book this car within {round.bonus.expires_in_minutes} minutes. <small>Simulated reward.</small></p>
      )}
      <p>{round.won ? 'Book it now.' : 'You can still book one of these three cars at the normal price, or spin again.'}</p>
      <ul>
        {cars.map((reel, i) => (
          <li key={`${reel.car.offer_id}-${i}`}>
            <img src={reel.car.image_url} alt="" width="72" height="48" />
            <span>
              <strong>{reel.car.title}</strong>
              <small className={`rarity rarity--${reel.rarity}`}>{reel.rarity}</small>
              <small>{money(reel.car.price_total, reel.car.currency)} for {days} {days === 1 ? 'day' : 'days'}</small>
            </span>
            <button type="button" className="btn btn--primary" onClick={() => book(reel.car)}>Book</button>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function LuckySpin({ search, onBook }) {
  const [round, setRound] = useState(null) // the last finished round
  const searchRef = useRef(search ?? demoSearch())
  const [positions, setPositions] = useState(() => Array.from({ length: REEL_COUNT }, randomIndex))
  const [spinning, setSpinning] = useState(false)
  const [message, setMessage] = useState(IDLE_MESSAGE)
  const [sprites, setSprites] = useState(() => Array.from({ length: REEL_COUNT }, () => ({})))
  const [waiting, setWaiting] = useState(false) // waiting for the backend, reels not moving yet
  const timer = useRef(null)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      clearTimeout(timer.current)
    }
  }, [])

  const spin = async () => {
    if (spinning || waiting) return
    setWaiting(true)
    setRound(null)
    setMessage(SPINNING_MESSAGES[Math.floor(Math.random() * SPINNING_MESSAGES.length)])

    // The server draws the three cars and decides whether the player won.
    let round
    try {
      round = await playSlot(searchRef.current)
    } catch (error) {
      console.error('Spin failed:', error.message)
      if (alive.current) {
        setMessage(ERROR_MESSAGE)
        setWaiting(false)
      }
      return
    }
    if (!alive.current) return

    const targets = round.reels.map((reel) => typeIndex(reel.body))
    const landings = positions.map((p, i) => p + SPIN_LOOPS * REEL_CARS.length + ((targets[i] - (p % REEL_CARS.length) + REEL_CARS.length) % REEL_CARS.length))
    // Show the drawn rarity on the cell where each reel stops. The cell it starts on keeps its image.
    setSprites((current) => current.map((cells, i) => ({ [positions[i]]: cells[positions[i]], [landings[i]]: round.reels[i].sprite })))
    setSpinning(true)
    setPositions(landings)

    const total = BASE_MS + STAGGER_MS * (REEL_COUNT - 1)
    timer.current = setTimeout(() => {
      // Snap back to the first loop (visually identical) so positions never overflow the strip.
      setPositions((current) => current.map((p) => p % REEL_CARS.length))
      setSprites(round.reels.map((reel, i) => ({ [targets[i]]: reel.sprite })))
      setSpinning(false)
      setWaiting(false)
      setRound(round)
      setMessage(round.won ? fit(`JACKPOT! ${round.prize.car.title}`) : 'So close, spin again!')
    }, total + 50)
  }

  return (
    <section className="spin">
      <div className="free-spin">
        <strong>100%</strong>
        <span>Free spin!</span>
      </div>

      <div className="machine-fit">
      <div className={`machine${spinning ? ' machine--spinning' : ''}`}>
        {/* Reels sit BEHIND the frame; the frame's transparent window reveals them. */}
        <div className="machine__reels" role="img" aria-label="Slot reels">
          {positions.map((pos, i) => (
            <Reel key={i} position={pos} animating={spinning} duration={BASE_MS + STAGGER_MS * i} sprites={sprites[i]} />
          ))}
        </div>
        {/* Both frames stay mounted (no reload flicker); only the lever differs. */}
        <img className="machine__frame" src="/assets/game/slot-machine-frame.png" alt="" width="1536" height="1024" />
        <img className="machine__frame machine__frame--pulled" src="/assets/game/slot-machine-frame-pulled.png" alt="" width="1536" height="1024" />
        <h1 className="machine__title">Match 3 to win!</h1>
        <p className="machine__status" aria-live="polite">{message}</p>
        <button type="button" className="machine__lever" onClick={spin} disabled={spinning || waiting} aria-label="Pull lever to spin" />
        <button type="button" className="machine__spin" onClick={spin} disabled={spinning || waiting} aria-label="Spin for a car">
          <img src="/assets/game/spin-button.png" alt="" width="160" height="160" />
        </button>
      </div>
      </div>
      {!round && (
        <aside className="panel spin-info">
          <h2>How it works</h2>
          <p>Three cars are drawn from your current search. <strong>Match all three rarities</strong> and you win a game bonus on that car.</p>
          <ul>
            <li><span className="rarity">common</span> 5% off</li>
            <li><span className="rarity rarity--rare">rare</span> 10% off</li>
            <li><span className="rarity rarity--epic">epic</span> 20% off</li>
          </ul>
          <p><small>Capped at 50 €, valid for 60 minutes. The bonus is simulated: Sixt confirms its own price. No match? You can still book any of the three cars.</small></p>
        </aside>
      )}
      {round && (
        <Result round={round} search={searchRef.current} onBook={onBook}
          days={daysBetween(searchRef.current.pickup_date, searchRef.current.return_date)} />
      )}
    </section>
  )
}
