// `hidden` tabs are built but not shown in the bar (Lucky Spin opens from Home and Cars, the Battle Pass is not finished).
export const TABS = [
  { id: 'home', label: 'Home', icon: '/assets/nav/home-lock.png', color: 'pink' },
  { id: 'cars', label: 'Cars', icon: '/assets/nav/cars-sportscar.png', color: 'orange' },
  { id: 'spin', label: 'Lucky Spin', icon: '/assets/nav/lucky-spin.png', color: 'purple', hidden: true },
  { id: 'pass', label: 'Battle Pass', icon: '/assets/nav/battle-pass.png', color: 'blue', hidden: true },
  { id: 'garage', label: 'My Garage', icon: '/assets/nav/my-garage.png', color: 'red' },
]

// Transparent-background assets so reels don't show black boxes.
export const REEL_CARS = ['sedan', 'convertible', 'suv', 'hatchback', 'van'].map((type) => ({
  type,
  src: `/assets/cars/rarity/car-${type}-common.png`,
}))
