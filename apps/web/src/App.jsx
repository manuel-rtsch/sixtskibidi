import { useState } from 'react'
import { TABS } from './data.js'
import TopBar from './components/TopBar.jsx'
import BottomNav from './components/BottomNav.jsx'
import Home from './components/Home.jsx'
import LuckySpin from './components/LuckySpin.jsx'
import BattlePass from './components/BattlePass.jsx'
import ComingSoon from './components/ComingSoon.jsx'

export default function App() {
  const [activeId, setActiveId] = useState(new URLSearchParams(location.search).get('tab') || 'home')
  const tab = TABS.find((t) => t.id === activeId)

  return (
    <div className="app-shell">
      <TopBar overlay={activeId === 'spin'} onHome={() => setActiveId('home')} onGarage={() => setActiveId('garage')} />
      <main className="app-main">
        {activeId === 'home' && <Home />}
        {activeId === 'spin' && <LuckySpin />}
        {activeId === 'pass' && <BattlePass />}
        {!['home', 'spin', 'pass'].includes(activeId) && <ComingSoon tab={tab} />}
      </main>
      <BottomNav tabs={TABS} activeId={activeId} onSelect={setActiveId} />
    </div>
  )
}
