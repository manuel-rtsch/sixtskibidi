import { useState } from 'react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'

const tabs = [
  { label: 'Home', asset: '/assets/nav/home-lock.png', color: 'pink' },
  { label: 'Cars', asset: '/assets/nav/cars-sportscar.png', color: 'orange' },
  { label: 'Lucky Spin', asset: '/assets/nav/lucky-spin.png', color: 'purple' },
  { label: 'Battle Pass', asset: '/assets/nav/battle-pass.png', color: 'blue' },
  { label: 'My Garage', asset: '/assets/nav/my-garage.png', color: 'red' },
]

function App() {
  const [active, setActive] = useState(0)
  return (
    <div className="app-shell">
      {active === 0 && (
        <main className="home-content">
          <img className="brand-banner" src="/assets/sixtskibidi-banner.png" alt="SIXTSKIBIDI" />
          <div className="promo-actions">
            <button className="promo-button off-button"><img src="/assets/game/flame.png" alt="" /><span><strong>99% OFF!</strong><small>HOT DEAL</small></span></button>
            <button className="promo-button hurry-button"><img src="/assets/game/lightning.png" alt="" /><span><strong>HURRY UP!</strong><small>LIMITED TIME</small></span></button>
          </div>
        </main>
      )}

      <nav className="bottom-nav" aria-label="Main navigation">
        {tabs.map((item, index) => (
          <button key={item.label} className={`nav-item ${item.color} ${active === index ? 'active' : ''}`} onClick={() => setActive(index)}>
            <span className="nav-icon"><img src={item.asset} alt="" /></span>
            <span className="nav-label">{item.label}</span>
          </button>
        ))}
      </nav>
    </div>
  )
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
