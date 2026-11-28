export const TABS = [
  { id: 'home', label: 'Home', icon: '/assets/nav/home-lock.png', color: 'pink' },
  { id: 'cars', label: 'Cars', icon: '/assets/nav/cars-sportscar.png', color: 'orange' },
  { id: 'spin', label: 'Lucky Spin', icon: '/assets/nav/lucky-spin.png', color: 'purple' },
  { id: 'pass', label: 'Battle Pass', icon: '/assets/nav/battle-pass.png', color: 'blue' },
  { id: 'garage', label: 'My Garage', icon: '/assets/nav/my-garage.png', color: 'red' },
]

// Transparent-background assets so reels don't show black boxes.
export const REEL_CARS = ['sedan', 'convertible', 'suv', 'hatchback', 'van'].map((type) => ({
  type,
  src: `/assets/cars/rarity/car-${type}-common.png`,
}))
