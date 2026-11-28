export default function TopBar({ onHome, onGarage, overlay = false }) {
  return (
    <header className={`top-bar${overlay ? ' top-bar--overlay' : ''}`}>
      <div className="brand">
        <button type="button" className="avatar" onClick={onGarage} aria-label="Open garage">
          <img src="/assets/game/steering-wheel.png" alt="" width="36" height="36" />
        </button>
        <button type="button" className="brand__home" onClick={onHome} aria-label="Go to home">
          <span className="brand__name">
            SIXT<span>SKIBIDI</span>
          </span>
        </button>
      </div>
      <div className="top-bar__stats">
        <span className="pill" aria-label="2,480 coins">
          <img src="/assets/game/dollar-coin.png" alt="" width="28" height="28" />
          <strong>2,480</strong>
        </span>
        <span className="pill" aria-label="7 day streak">
          <img src="/assets/game/flame.png" alt="" width="28" height="28" />
          <strong>7</strong>
        </span>
      </div>
    </header>
  )
}
