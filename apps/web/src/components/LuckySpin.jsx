import { useEffect, useRef, useState } from 'react'
import { REEL_CARS } from '../data.js'

const REEL_COUNT = 3
const LOOPS = 8 // repeats of the car list inside each strip
const STRIP_LENGTH = REEL_CARS.length * LOOPS
const SPIN_LOOPS = 4 // full cycles travelled per spin
const BASE_MS = 2200
const STAGGER_MS = 450
const IDLE_MESSAGE = 'Prize: Lambo for 1€!'
const SPINNING_MESSAGES = ['Spinning…', 'Fingers crossed…', 'Here we go…']

const strip = Array.from({ length: STRIP_LENGTH }, (_, i) => REEL_CARS[i % REEL_CARS.length])
const randomIndex = () => Math.floor(Math.random() * REEL_CARS.length)

function Reel({ position, animating, duration }) {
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
          <img key={i} src={car.src} alt="" width="256" height="256" />
        ))}
      </div>
    </div>
  )
}

export default function LuckySpin() {
  const [positions, setPositions] = useState(() => Array.from({ length: REEL_COUNT }, randomIndex))
  const [spinning, setSpinning] = useState(false)
  const [message, setMessage] = useState(IDLE_MESSAGE)
  const timer = useRef(null)

  useEffect(() => () => clearTimeout(timer.current), [])

  const spin = () => {
    if (spinning) return
    const targets = positions.map(randomIndex)
    setMessage(SPINNING_MESSAGES[Math.floor(Math.random() * SPINNING_MESSAGES.length)])
    setSpinning(true)
    setPositions(positions.map((p, i) => p + SPIN_LOOPS * REEL_CARS.length + ((targets[i] - (p % REEL_CARS.length) + REEL_CARS.length) % REEL_CARS.length)))

    const total = BASE_MS + STAGGER_MS * (REEL_COUNT - 1)
    timer.current = setTimeout(() => {
      // Snap back to the first loop (visually identical) so positions never overflow the strip.
      setPositions((current) => current.map((p) => p % REEL_CARS.length))
      setSpinning(false)
      const won = targets.every((t) => t === targets[0])
      setMessage(won ? 'JACKPOT! Lambo for 1€!' : 'So close, spin again!')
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
            <Reel key={i} position={pos} animating={spinning} duration={BASE_MS + STAGGER_MS * i} />
          ))}
        </div>
        {/* Both frames stay mounted (no reload flicker); only the lever differs. */}
        <img className="machine__frame" src="/assets/game/slot-machine-frame.png" alt="" width="1536" height="1024" />
        <img className="machine__frame machine__frame--pulled" src="/assets/game/slot-machine-frame-pulled.png" alt="" width="1536" height="1024" />
        <h1 className="machine__title">Match 3 to win!</h1>
        <p className="machine__status" aria-live="polite">{message}</p>
        <button type="button" className="machine__lever" onClick={spin} disabled={spinning} aria-label="Pull lever to spin" />
        <button type="button" className="machine__spin" onClick={spin} disabled={spinning} aria-label="Spin for a car">
          <img src="/assets/game/spin-button.png" alt="" width="160" height="160" />
        </button>
      </div>
      </div>
    </section>
  )
}
