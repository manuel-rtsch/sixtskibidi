"""Coherent image prompts for the five mobile bottom-navigation assets."""

STYLE = """Create a single square mobile-app navigation icon in the same visual language as a wildly gamified car-rental app inspired by Temu/Aliexpress promotional UI: maximal engagement, colorful, overloaded, playful and glossy. The visual identity must have a clear SIXT orange tendency centered on brand orange #ff5000: make orange the dominant accent and use it for the main subject, primary highlights, main border, or strongest glow. Keep the artwork expressive rather than monochrome; balance the orange with electric blue, hot pink, purple, cyan, yellow and metallic gold. Use bold cartoon outlines, chunky 2D game-UI rendering, dramatic highlights, sparkles, confetti, and a subtle dark-blue arcade backdrop. The icon must be centered, front-facing, highly legible at 64px, with a thick orange/gold sticker-like border and soft shadow. No words, no letters, no numbers, no watermark, no realistic photography, no UI frame, no extra objects touching the edges. Output one isolated icon on a square canvas."""

BANNER_PROMPT = f"""{STYLE}

Create a wide horizontal promotional banner for the app brand "SIXTSKIBIDI". The exact text SIXTSKIBIDI must be large, bold, centered, and clearly readable, rendered as chunky orange #ff5000 and yellow-gold 3D arcade lettering with a deep purple shadow. Surround it with playful car-rental game elements: a tiny orange-red sports car, gold coins, sparkles, confetti, neon pink and cyan accents. Use a rich electric-blue to purple gradient background with a glossy game-promo finish, while keeping orange as the strongest brand accent. Keep the composition wide and uncluttered, with generous padding around the lettering. No other words, no numbers, no watermark, no realistic photography."""

GAME_ASSETS = {
    "dollar-coin": "A glossy SIXT-orange #ff5000 arcade dollar coin with a bold dollar symbol and a distinctive abstract upward-sweeping orange line motif inspired by a modern mobility brand mark, clearly original and not a copied logo. Add gold rim details, yellow highlights, tiny sparkles, and a playful game icon finish.",
    "steering-wheel": "A glossy SIXT-orange #ff5000 racing steering wheel icon, front-facing and centered, with a dark charcoal grip, gold hub, cyan and pink accent buttons, bold cartoon outlines, and energetic sparkles.",
    "flame": "A bold stylized orange flame icon for a reward button, with a hot yellow core, red-orange outer tongues, glossy highlights, and tiny sparks.",
    "lightning": "A powerful stylized orange lightning bolt icon for an action button, with a bright yellow center, electric cyan edge glow, glossy highlights, and energetic sparks.",
}

CAR_RARITY_ASSETS = {
    "car-sedan-common": "A common-rarity version of the SIXT-orange sedan: practical compact proportions, a matte grey rarity frame, simple details and restrained highlights. Keep the car itself SIXT orange #ff5000.",
    "car-sedan-rare": "A rare-rarity version of the SIXT-orange sedan: refined proportions, upgraded gold trim, metallic gold rarity frame and brighter highlights. Keep the car itself SIXT orange #ff5000.",
    "car-sedan-epic": "An epic-rarity version of the SIXT-orange sedan: dramatic premium proportions, aerodynamic body kit, glowing accents and abundant sparkles, with a vivid purple rarity frame. Keep the car itself SIXT orange #ff5000.",
    "car-hatchback-common": "A common-rarity version of the SIXT-orange hatchback: friendly compact proportions, a matte grey rarity frame, simple details and restrained highlights. Keep the car itself SIXT orange #ff5000.",
    "car-hatchback-rare": "A rare-rarity version of the SIXT-orange hatchback: sportier proportions, upgraded gold trim, metallic gold rarity frame and brighter highlights. Keep the car itself SIXT orange #ff5000.",
    "car-hatchback-epic": "An epic-rarity version of the SIXT-orange hatchback: exaggerated sporty body kit, glowing accents and abundant sparkles, with a vivid purple rarity frame. Keep the car itself SIXT orange #ff5000.",
    "car-suv-common": "A common-rarity version of the SIXT-orange SUV: sturdy practical proportions, a matte grey rarity frame, simple details and restrained highlights. Keep the car itself SIXT orange #ff5000.",
    "car-suv-rare": "A rare-rarity version of the SIXT-orange SUV: upgraded off-road trim, metallic gold rarity frame, larger tires and brighter highlights. Keep the car itself SIXT orange #ff5000.",
    "car-suv-epic": "An epic-rarity version of the SIXT-orange SUV: imposing lifted proportions, dramatic roof gear, glowing accents and abundant sparkles, with a vivid purple rarity frame. Keep the car itself SIXT orange #ff5000.",
    "car-convertible-common": "A common-rarity version of the SIXT-orange convertible car: compact, friendly and practical, with a matte grey rarity frame, a few simple details, and restrained highlights. Keep the car itself SIXT orange #ff5000.",
    "car-convertible-rare": "A rare-rarity version of the SIXT-orange convertible car: sleeker proportions, upgraded gold trim and brighter highlights, with a metallic gold rarity frame and a few extra sparkles. Keep the car itself SIXT orange #ff5000.",
    "car-convertible-epic": "An epic-rarity version of the SIXT-orange convertible car: dramatic aerodynamic proportions, an expressive spoiler, glowing accents and abundant sparkles, with a vivid purple rarity frame. Keep the car itself SIXT orange #ff5000.",
    "car-van-common": "A common-rarity version of the SIXT-orange passenger van: roomy practical proportions, a matte grey rarity frame, simple details and restrained highlights. Keep the van itself SIXT orange #ff5000.",
    "car-van-rare": "A rare-rarity version of the SIXT-orange passenger van: upgraded touring trim, metallic gold rarity frame, refined proportions and brighter highlights. Keep the van itself SIXT orange #ff5000.",
    "car-van-epic": "An epic-rarity version of the SIXT-orange passenger van: dramatic oversized proportions, neon touring details, glowing accents and abundant sparkles, with a vivid purple rarity frame. Keep the van itself SIXT orange #ff5000.",
}

CAR_ASSETS = {
    "car-sedan": "A sleek SIXT-orange #ff5000 four-door sedan in three-quarter front view, with cyan windows, gold rims, glossy highlights, and a playful speed trail.",
    "car-hatchback": "A compact SIXT-orange #ff5000 hatchback in three-quarter front view, with rounded friendly proportions, cyan windows, gold rims, glossy highlights, and playful speed streaks.",
    "car-suv": "A rugged SIXT-orange #ff5000 SUV in three-quarter front view, with chunky tires, cyan windows, gold rims, glossy highlights, and an adventurous spark burst.",
    "car-convertible": "A flashy SIXT-orange #ff5000 convertible sports car with its roof down in three-quarter front view, cyan windshield, gold rims, glossy highlights, and celebratory sparkles.",
    "car-van": "A roomy SIXT-orange #ff5000 passenger van in three-quarter front view, with cyan windows, gold rims, rounded cartoon styling, glossy highlights, and playful motion lines.",
}

ASSETS = {
    "home-lock": "A cute oversized orange-and-gold padlock with a tiny car-shaped keyhole, glowing orange shackle, pink enamel details, and a small burst of victory stars.",
    "cars-sportscar": "A flashy low SIXT-orange #ff5000 exotic sports car viewed in three-quarter front view, with cyan windows, gold rims, exaggerated cartoon highlights, and orange speed streaks.",
    "lucky-spin": "A colorful casino prize wheel with a gold rim, wedges in pink, yellow, cyan and purple, tiny car prizes around the rim, and a shiny red pointer at the top.",
    "battle-pass": "A golden shield badge with a bright star and a small golden trophy in front, surrounded by a vivid blue XP glow, level-up sparkles, and a purple ribbon.",
    "my-garage": "A cute orange-and-purple garage building with a raised door revealing a shiny orange sports car inside, a gold roof sign shape without text, neon pink trim, and celebratory sparkles."
}


def prompt_for(asset: str) -> str:
    return f"{STYLE}\n\nSubject: {ASSETS[asset]}"
