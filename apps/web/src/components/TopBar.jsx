export default function TopBar({ onHome, onGarage }) {
  return (
    <header className="top-bar top-bar--overlay">
      <div className="top-bar__stats">
        <span className="pill" aria-label="2,480 coins">
          <img src="/assets/game/dollar-coin.png" alt="" width="28" height="28" />
          <strong>2,480</strong>
        </span>
        <button type="button" className="pill pill--btn pill--ghost" onClick={onGarage} aria-label="Open garage">
          <img src="/assets/game/steering-wheel.png" alt="" width="28" height="28" />
        </button>
        <span className="pill" aria-label="7 day streak">
          <img src="/assets/game/flame.png" alt="" width="28" height="28" />
          <strong>7</strong>
        </span>
      </div>
    </header>
  )
}
