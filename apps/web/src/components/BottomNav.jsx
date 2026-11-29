export default function BottomNav({ tabs, activeId, onSelect }) {
  return (
    <nav className="bottom-nav" aria-label="Main navigation" style={{ '--tabs': tabs.length }}>
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          className={`nav-item nav-item--${tab.color}`}
          aria-current={tab.id === activeId ? 'page' : undefined}
          onClick={() => onSelect(tab.id)}
        >
          <span className="nav-item__icon">
            <img src={tab.icon} alt="" width="46" height="46" />
          </span>
          <span>{tab.label}</span>
        </button>
      ))}
    </nav>
  )
}
