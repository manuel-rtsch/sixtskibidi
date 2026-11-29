// Navigation for a laptop: the logo on the left, the pages as pills. Hidden on a phone (the bottom bar is used there).
export default function TopNav({ tabs, activeId, onSelect, onHome }) {
  return (
    <header className="topnav">
      <button type="button" className="topnav__brand" onClick={onHome} aria-label="SIXTSKIBIDI, go to home">
        <span className="topnav__sixt">SIXT</span><span className="topnav__skibidi">SKIBIDI</span>
      </button>
      <nav className="topnav__links" aria-label="Main navigation">
        {tabs.map((tab) => (
          <button key={tab.id} type="button" className="topnav__link" aria-current={tab.id === activeId ? 'page' : undefined} onClick={() => onSelect(tab.id)}>
            {tab.label}
          </button>
        ))}
      </nav>
    </header>
  )
}
