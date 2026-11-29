// One slim bar: the brand (home) on the left, a shortcut to the garage on the right.
export default function TopBar({ onHome, onGarage }) {
  return (
    <header className="top-bar">
      <button type="button" className="brand" onClick={onHome} aria-label="Go to home">
        <img src="/assets/game/steering-wheel.png" alt="" width="26" height="26" />
        <span className="brand__name">SIXT<span>SKIBIDI</span></span>
      </button>
      <button type="button" className="top-bar__garage" onClick={onGarage}>
        <span aria-hidden="true">🔑</span> My Garage
      </button>
    </header>
  )
}
