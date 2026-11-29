import { useState } from 'react'
import { TABS } from './data.js'
import { daysFromNow } from './api.js'
import TopNav from './components/TopNav.jsx'
import SpinHeader from './components/SpinHeader.jsx'
import BottomNav from './components/BottomNav.jsx'
import Home from './components/Home.jsx'
import LuckySpin from './components/LuckySpin.jsx'
import BattlePass from './components/BattlePass.jsx'
import Garage from './components/Garage.jsx'
import Cars from './components/Cars.jsx'
import Checkout from './components/Checkout.jsx'
import ComingSoon from './components/ComingSoon.jsx'

const BUILT_TABS = ['home', 'cars', 'spin', 'pass', 'garage']

export default function App() {
  const [activeId, setActiveId] = useState(new URLSearchParams(location.search).get('tab') || 'home')
  // The car the player is booking right now: { offer, offerMatrixId, search }. It replaces the tab content.
  const [checkout, setCheckout] = useState(null)
  // The search the player had on the Cars page; the Lucky Spin draws its cars from it.
  const [spinSearch, setSpinSearch] = useState(null)
  // A sentence typed on the Home page: the Cars page hands it to the concierge once, then forgets it.
  const [intro, setIntro] = useState(null)
  const [introFile, setIntroFile] = useState(null) // a flight ticket picked on the Home page
  // Which search the Cars page opens with: the AI box or the manual form (the tab the player clicked on Home).
  const [startMode, setStartMode] = useState('ai')
  const tab = TABS.find((t) => t.id === activeId)

  const spinWith = (search) => {
    setSpinSearch(search)
    setActiveId('spin')
  }

  const go = (id) => {
    setCheckout(null)
    setStartMode('ai')
    setActiveId(id)
  }

  return (
    <div className="app-shell">
      <div className="app-bg" aria-hidden="true"><div className="app-bg__blur" /></div>
      <TopNav tabs={TABS.filter((t) => !t.hidden)} activeId={activeId} onSelect={go} onHome={() => go('home')} />
      <SpinHeader onHome={() => go('home')} />
      <main className="app-main">
        {checkout && <Checkout {...checkout} onClose={() => setCheckout(null)} />}
        {!checkout && activeId === 'home' && (
          <Home
            onAsk={(text) => { setIntro(text); setActiveId('cars') }}
            onTicket={(file) => { setIntroFile(file); setStartMode('ai'); setActiveId('cars') }}
            onBrowse={() => go('cars')}
            onManual={() => { setStartMode('manual'); setActiveId('cars') }}
            onSpin={() => spinWith({ pickup_location_id: 'BRANCH:11', pickup_date: daysFromNow(1), return_date: daysFromNow(4) })}
          />
        )}
        {/* The Cars page stays mounted behind the checkout (hidden), so "back" shows the same search, not a new one. */}
        {activeId === 'cars' && (
          <div hidden={Boolean(checkout)}>
            <Cars startMode={startMode} onBook={setCheckout} onSpin={spinWith} intro={intro} introFile={introFile} onIntroUsed={() => { setIntro(null); setIntroFile(null) }} />
          </div>
        )}
        {!checkout && activeId === 'garage' && <Garage />}
        {!checkout && activeId === 'spin' && <LuckySpin key={JSON.stringify(spinSearch)} search={spinSearch} onBook={setCheckout} />}
        {!checkout && activeId === 'pass' && <BattlePass />}
        {!checkout && !BUILT_TABS.includes(activeId) && <ComingSoon tab={tab} />}
      </main>
      <BottomNav tabs={TABS.filter((t) => !t.hidden)} activeId={activeId} onSelect={go} />
    </div>
  )
}
