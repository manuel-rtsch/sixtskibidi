import { useEffect, useState } from 'react'

const MIN_SECONDS = 4 * 60 + 12
const MAX_SECONDS = 4 * 60 + 48
const randomSeconds = () => MIN_SECONDS + Math.floor(Math.random() * (MAX_SECONDS - MIN_SECONDS + 1))

const pad = (n) => String(n).padStart(2, '0')
const format = (total) => `${pad(Math.floor(total / 3600))}:${pad(Math.floor((total % 3600) / 60))}:${pad(total % 60)}`

export default function SpinHeader() {
  const [remaining, setRemaining] = useState(randomSeconds)

  useEffect(() => {
    const id = setInterval(() => setRemaining((r) => (r > 1 ? r - 1 : randomSeconds())), 1000)
    return () => clearInterval(id)
  }, [])

  return (
    <header className="spin-header">
      <img className="spin-header__art" src="/assets/game/spin-header-soft.png" alt="SIXTSKIBIDI" width="1536" height="1024" />
      <span className="spin-header__tag">Limitless fun!</span>
      <div className="spin-header__timer">
        <time aria-label="Time left" dateTime={`PT${remaining}S`}>{format(remaining)}</time>
        <small>Get your ride now!</small>
      </div>
    </header>
  )
}
