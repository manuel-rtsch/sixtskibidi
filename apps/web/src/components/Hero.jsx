// The big banner on a laptop: a loud headline and the car on the right. Hidden on a phone (the banner image is used there).
export default function Hero({ compact = false, sub, children }) {
  return (
    <section className={`hero${compact ? ' hero--compact' : ''}`}>
      <h1 className="hero__title">{children}</h1>
      {sub && <p className="hero__sub">{sub}</p>}
    </section>
  )
}
