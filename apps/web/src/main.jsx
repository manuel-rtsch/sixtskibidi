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
        </main>
      )}

      <nav className="bottom-nav" aria-label="Main navigation">
        {tabs.map((item, index) => (
          <button key={item.label} className={`nav-item ${item.color} ${active === index ? 'active' : ''}`} onClick={() => setActive(index)}>
            <span className="nav-icon"><img src={item.asset} alt="" /></span>
            <span>{item.label}</span>
          </button>
        ))}
      </nav>
    </div>
  )
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
