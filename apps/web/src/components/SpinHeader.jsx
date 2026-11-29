// The banner at the top: the logo and the car. A click goes home. (The fake countdown and the tag were removed.)
export default function SpinHeader({ onHome }) {
  return (
    <header className="spin-header">
      <button type="button" className="spin-header__link" onClick={onHome} aria-label="SIXTSKIBIDI, go to home">
        <img className="spin-header__art" src="/assets/game/spin-header-soft.png" alt="" width="1536" height="1024" />
      </button>
    </header>
  )
}
