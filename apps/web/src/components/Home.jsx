import { useState } from 'react'

const EXAMPLES = [
  'Friday to Sunday, 4 people, Munich airport, electric',
  'Wochenende Frankfurt, Automatik, viel Gepäck',
  'Familie, Stuttgart, ab übermorgen eine Woche',
]

// The start of the rental: say what you need in one sentence, or let the slot machine decide.
export default function Home({ onAsk, onBrowse, onSpin }) {
  const [sentence, setSentence] = useState('')
  const send = () => {
    const text = sentence.trim()
    if (text) onAsk(text)
  }
  return (
    <section className="home">
      <h1 className="home__headline">Where to next?</h1>
      <form className="panel concierge" onSubmit={(e) => { e.preventDefault(); send() }}>
        <label className="field">
          <span>✨ Tell me what you need</span>
          <textarea
            rows="3" value={sentence} maxLength={500} placeholder={EXAMPLES[0]}
            onChange={(e) => setSentence(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
          />
        </label>
        <div className="concierge__chips">
          {EXAMPLES.map((example) => (
            <button key={example} type="button" onClick={() => setSentence(example)}>{example}</button>
          ))}
        </div>
        <button type="submit" className="btn btn--primary btn--wide" disabled={!sentence.trim()}>Find my car</button>
      </form>
      <div className="home__actions">
        <button type="button" className="btn btn--ghost" onClick={onBrowse}>Browse cars</button>
        <button type="button" className="btn btn--ghost" onClick={onSpin}>🎰 Feeling lucky?</button>
      </div>
    </section>
  )
}
