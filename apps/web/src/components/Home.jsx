import { useState } from 'react'
import Hero from './Hero.jsx'
import Icon from './Icon.jsx'
import TicketButton from './TicketButton.jsx'

const EXAMPLES = [
  'Friday to Sunday, 4 people, Munich airport, electric',
  'Wochenende Frankfurt, Automatik, viel Gepäck',
  'Familie, Stuttgart, ab übermorgen eine Woche',
]

// The start of the rental: say what you need in one sentence, or let the slot machine decide.
export default function Home({ onAsk, onBrowse, onManual, onSpin, onTicket }) {
  const [sentence, setSentence] = useState('')
  const send = () => {
    const text = sentence.trim()
    if (text) onAsk(text)
  }
  return (
    <section className="home">
      <Hero sub="Tell us in one sentence what you need. The AI does the searching, you do the spinning.">
        Find your <em>ride</em>. Skip the <em>slop</em>.
      </Hero>
      <h1 className="home__headline">Where to next?</h1>
      <div className="home__bar">
      <div className="mode-switch" role="tablist" aria-label="How do you want to search?">
        <button type="button" role="tab" aria-selected="true" className="is-active"><Icon name="sparkles" /> AI search</button>
        <button type="button" role="tab" aria-selected="false" onClick={onManual}><Icon name="sliders" /> Manual search</button>
      </div>
      <form className="panel concierge" onSubmit={(e) => { e.preventDefault(); send() }}>
        <label className="field">
          <span>Tell me what you need</span>
          <textarea
            rows="3" value={sentence} maxLength={500} placeholder={EXAMPLES[0]}
            onChange={(e) => setSentence(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
          />
        </label>
        <div className="concierge__chips">
          <TicketButton onFile={onTicket} />
          {EXAMPLES.map((example) => (
            <button key={example} type="button" onClick={() => setSentence(example)}>{example}</button>
          ))}
        </div>
        <button type="submit" className="btn btn--primary btn--wide" disabled={!sentence.trim()}>Find my car</button>
      </form>
      </div>
      <div className="home__actions">
        <button type="button" className="btn btn--ghost" onClick={onBrowse}>Browse cars</button>
        <button type="button" className="btn btn--ghost" onClick={onSpin}><Icon name="dice" /> Feeling lucky?</button>
      </div>
      <ul className="home__usps">
        <li><small>Say it, don't type it</small><strong>One sentence becomes a checked search</strong></li>
        <li><small>Real Sixt cars</small><strong>Live offers and real bookings, pay at pickup</strong></li>
        <li><small>Spin for a bonus</small><strong>Match three rarities, win a game bonus</strong></li>
      </ul>
    </section>
  )
}
