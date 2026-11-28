const BOXES = [
  { id: 'gold', src: '/assets/game/mystery-box-gold.png', label: 'Mystery Ride Box' },
  { id: 'car', src: '/assets/game/mystery-box-car.png', label: 'Mystery Ride Box' },
]

const LEVEL = 14
const MAX_LEVEL = 50
const XP = 340
const XP_MAX = 500

const REWARDS = [
  { id: 'car', icon: '/assets/cars/rarity/car-convertible-common.png', label: 'Car', done: true },
  { id: 'suv', icon: '/assets/cars/rarity/car-suv-rare.png', label: 'SUV', done: true },
  { id: 'trophy', icon: '/assets/game/bp-trophy.png', label: 'Trophy', done: true },
  { id: 'gift', icon: '/assets/game/bp-gift.png', label: 'Gift', done: true },
  { id: 'gold', icon: '/assets/game/bp-gift-golden.png', label: 'Jackpot', done: false },
]

export default function BattlePass({ onOpenBox = () => {} }) {
  return (
    <section className="battle-pass">
      <div className="bp-card">
        <div className="bp-card__head">
          <img src="/assets/game/bp-level-shield.png" alt="" width="56" height="56" />
          <div className="bp-card__progress">
            <div className="bp-card__row">
              <strong>Level {LEVEL} / {MAX_LEVEL}</strong>
              <span>{XP} / {XP_MAX} XP</span>
            </div>
            <div className="bp-bar" role="progressbar" aria-valuenow={XP} aria-valuemin="0" aria-valuemax={XP_MAX}>
              <div className="bp-bar__fill" style={{ width: `${(XP / XP_MAX) * 100}%` }} />
            </div>
          </div>
          <img src="/assets/game/bp-gift-golden.png" alt="" width="48" height="48" />
        </div>
        <div className="bp-card__title">Battle Pass · Season 3</div>
        <ol className="bp-track">
          {REWARDS.map((r) => (
            <li key={r.id} className={`bp-reward${r.done ? ' bp-reward--done' : ''}`}>
              <img src={r.icon} alt={r.label} width="48" height="48" />
              {r.done && <span className="bp-reward__check" aria-hidden="true">✓</span>}
            </li>
          ))}
        </ol>
      </div>
      <div className="mystery-boxes">
        {BOXES.map((box) => (
          <button
            key={box.id}
            type="button"
            className="mystery-box"
            onClick={() => onOpenBox(box.id)}
            aria-label={`${box.label} - unlock for 5 euros`}
          >
            <img src={box.src} alt="" width="1024" height="1536" />
            <span className="mystery-box__label">
              {box.label}
              <small>Unlock for 5€!</small>
            </span>
          </button>
        ))}
      </div>
    </section>
  )
}
