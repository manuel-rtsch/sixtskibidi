export default function ComingSoon({ tab }) {
  return (
    <section className="coming-soon">
      <img src={tab.icon} alt="" width="160" height="160" />
      <h1>{tab.label}</h1>
      <p>Coming soon</p>
    </section>
  )
}
