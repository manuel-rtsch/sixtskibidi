const BOXES = [
  { id: 'gold', src: '/assets/game/mystery-box-gold.png', label: 'Mystery Ride Box' },
  { id: 'car', src: '/assets/game/mystery-box-car.png', label: 'Mystery Ride Box' },
]

export default function BattlePass({ onOpenBox = () => {} }) {
  return (
    <section className="battle-pass">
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
