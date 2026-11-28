const PROMOS = [
  { icon: '/assets/game/flame.png', title: '99% OFF!', subtitle: 'HOT DEAL', variant: 'hot' },
  { icon: '/assets/game/lightning.png', title: 'HURRY UP!', subtitle: 'LIMITED TIME', variant: 'fast' },
]

export default function Home() {
  return (
    <section className="home">
      <img className="home__banner" src="/assets/sixtskibidi-banner.png" alt="SIXTSKIBIDI" width="1536" height="1024" />
      <div className="home__promos">
        {PROMOS.map((p) => (
          <button key={p.title} type="button" className={`promo promo--${p.variant}`}>
            <img src={p.icon} alt="" width="40" height="40" />
            <span className="promo__text">
              <strong>{p.title}</strong>
              <small>{p.subtitle}</small>
            </span>
          </button>
        ))}
      </div>
    </section>
  )
}
