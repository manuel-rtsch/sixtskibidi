"""Coherent image prompts for the five mobile bottom-navigation assets."""

STYLE = """Create a single square mobile-app navigation icon in the same visual language as a wildly gamified car-rental app inspired by Temu/Aliexpress promotional UI: maximal engagement, colorful, overloaded, playful and glossy. The visual identity must have a clear SIXT orange tendency centered on brand orange #ff5000: make orange the dominant accent and use it for the main subject, primary highlights, main border, or strongest glow. Keep the artwork expressive rather than monochrome; balance the orange with electric blue, hot pink, purple, cyan, yellow and metallic gold. Use bold cartoon outlines, chunky 2D game-UI rendering, dramatic highlights, sparkles, confetti, and a subtle dark-blue arcade backdrop. The icon must be centered, front-facing, highly legible at 64px, with a thick orange/gold sticker-like border and soft shadow. No words, no letters, no numbers, no watermark, no realistic photography, no UI frame, no extra objects touching the edges. Output one isolated icon on a square canvas."""

NAV_STYLE = """Create a single, very simple mobile-app bottom-navigation icon. It must read instantly at 40px: ONE bold central object, flat-ish chunky 2D game-UI rendering, a thick dark outline, 2-3 colors only plus one soft highlight. SIXT orange #ff5000 is the dominant color, with gold/yellow as the secondary accent. No sparkles, no confetti, no stars, no glow, no background scene, no extra objects, no border or frame, no text. Centered on a fully transparent background with generous padding, no rectangle behind it."""

BANNER_PROMPT = f"""{STYLE}

Create a wide horizontal promotional banner for the app brand "SIXTSKIBIDI". The exact text SIXTSKIBIDI must be large, bold, centered, and clearly readable, rendered as chunky orange #ff5000 and yellow-gold 3D arcade lettering with a deep purple shadow. Surround it with playful car-rental game elements: a tiny orange-red sports car, gold coins, sparkles, confetti, neon pink and cyan accents. Use a rich electric-blue to purple gradient background with a glossy game-promo finish, while keeping orange as the strongest brand accent. Keep the composition wide and uncluttered, with generous padding around the lettering. No other words, no numbers, no watermark, no realistic photography."""

SPIN_HEADER_PROMPT = (
    "A wide full-bleed hero header for the Lucky Spin screen of the SIXTSKIBIDI mobile game, in the style of a "
    "'CAR DEALER PARTY' casino-ad header. Background: a radiant SIXT-orange #ff5000 to yellow sunburst with rays, "
    "confetti, sparkles and floating gold coins, fading to deep navy blue along the bottom edge. "
    "Left side: the exact title text SIXTSKIBIDI stacked or tilted slightly, in huge chunky 3D cartoon lettering "
    "(orange and yellow with cyan accents, thick dark outline and purple shadow), fully readable and never cropped. "
    "Right side: a glossy SIXT-orange sports supercar in dynamic three-quarter view with glowing blue headlights, "
    "speed streaks and coins flying around it. "
    "IMPORTANT: leave clean, low-detail background areas in the top-right corner, the bottom-left corner and the "
    "bottom-right corner, because HTML overlays (a limitless-fun tag, a free-spin badge and a countdown timer) will "
    "be placed there. Do NOT render any other words, numbers, badges, timers or buttons. "
    "TOP SAFE ZONE: the top 20% of the canvas must contain ONLY the plain orange sunburst rays with soft faint confetti and sparkles, "
    "and no title lettering, car, coins or other focal elements, because the app's status/top bar will overlay it. "
    "Place the title, car and coins entirely within the lower 80% of the canvas. "
    "The title must read exactly SIXT on the first line and SKIBIDI on the second line, with a capital letter I (no dots, no lowercase). "
    "Full-bleed rectangular composition that fills the whole canvas edge to edge, no border, no transparent margin."
)

SLOT_FRAME_PROMPT = (
    "A WIDE LANDSCAPE slot-machine front panel for the SIXTSKIBIDI mobile car-rental game, shown perfectly front-on and "
    "symmetrical, filling the canvas width almost edge to edge. Glossy SIXT-orange #ff5000 and gold body with thick "
    "gold trim, chunky cartoon outlines, glowing yellow marquee bulbs along the top edge, small stars and confetti. "
    "Centered in the panel is ONE large perfectly RECTANGULAR window (slightly rounded corners, about 80% of the panel width "
    "and 50% of its height) with a thick gold bezel. The window interior must be a FLAT, SOLID, PURE WHITE (#ffffff) fill: "
    "no reels, no cars, no gradients, no shading, no reflections, no glare, no shadow inside it, so it can be cut out. "
    "Above the window: an empty blank dark-blue title plaque (no text). Below the window: a wide empty recessed dark-blue "
    "tray for a button (no button). A small red-ball lever on the right outer edge. "
    "No words, no letters, no numbers, no watermark. Transparent background outside the machine, with no scene and no floor."
)

GAME_ASSETS = {
    "dollar-coin": "A glossy SIXT-orange #ff5000 arcade dollar coin with a bold dollar symbol and a distinctive abstract upward-sweeping orange line motif inspired by a modern mobility brand mark, clearly original and not a copied logo. Add gold rim details, yellow highlights, tiny sparkles, and a playful game icon finish.",
    "steering-wheel": "A glossy SIXT-orange #ff5000 racing steering wheel icon, front-facing and centered, with a dark charcoal grip, gold hub, cyan and pink accent buttons, bold cartoon outlines, and energetic sparkles.",
    "flame": "A bold stylized orange flame icon for a reward button, with a hot yellow core, red-orange outer tongues, glossy highlights, and tiny sparks.",
    "lightning": "A powerful stylized orange lightning bolt icon for an action button, with a bright yellow center, electric cyan edge glow, glossy highlights, and energetic sparks.",
    "slot-machine-container": "A wide portrait-oriented arcade slot-machine cabinet for a mobile car-rental game, inspired by colorful casino game interfaces: deep electric-blue body, thick gold and orange trim, a large rounded three-reel window, chrome highlights, glowing bulbs, playful confetti, and a small side lever. Leave the central reel window clean and empty for UI overlays. No words, no letters, no numbers, no cars, no buttons, no watermark. Output a single isolated machine cabinet on a transparent or very dark navy background, designed to sit behind HTML/CSS controls.",
    "mystery-box-gold": "A portrait rounded-rectangle game card button for a mobile car-rental game, with a thick gold and orange border and a rich purple-to-violet gradient interior with a soft radial glow, sparkles, and small stars. Centered in the upper 75%: one large glossy golden gift box with a big golden bow and ribbon, star patterns on the sides, shiny highlights, and a few floating sparkles. The bottom 25% of the card interior is a clean, plain dark-purple area left EMPTY for an HTML text label. No words, no letters, no numbers, no watermark. The card fills the canvas with transparent area only outside its rounded corners.",
    "mystery-box-car": "A portrait rounded-rectangle game card button for a mobile car-rental game, with a thick gold and orange border and a rich purple-to-violet gradient interior with a soft radial glow, sparkles, and small stars. Centered in the upper 75%: one large glossy golden mystery crate/gift box, bigger and more luxurious than a plain gift, with a golden bow, and a big bold white-and-gold question mark on its front. A dark, mysterious silhouette of a sports car peeks out from behind the box on the right side. The bottom 25% of the card interior is a clean, plain dark-purple area left EMPTY for an HTML text label. No words, no letters, no numbers other than the single question-mark symbol, no watermark. The card fills the canvas with transparent area only outside its rounded corners.",
    "bp-trophy": "A single glossy golden trophy cup (pokal) with two handles, a bright star on the cup, a small orange gem on the base, shiny highlights and tiny sparkles. Isolated object on a fully transparent background, no backdrop, no frame, no card, no rectangle.",
    "bp-gift": "A single glossy gift box in SIXT orange #ff5000 with a yellow ribbon and a big bow, bold cartoon outline, shiny highlights and tiny sparkles. Isolated object on a fully transparent background, no backdrop, no frame, no card, no rectangle.",
    "bp-gift-golden": "A single luxurious all-golden gift box with a golden ribbon and bow, star patterns on its sides, strong shiny highlights and a few sparkles, looking more valuable than a normal gift. Isolated object on a fully transparent background, no backdrop, no frame, no card, no rectangle.",
    "bp-level-shield": "A single glossy golden-orange shield badge with a bright white-yellow star in the middle, a thick gold rim, small wings-like side accents and sparkles. No text. Isolated object on a fully transparent background, no backdrop, no frame, no card, no rectangle.",
    "spin-button": "A single large circular arcade SPIN button for a mobile slot machine, isolated and centered on a square transparent background. Use a glossy gold and orange casino medallion with a thick dark-blue outline, crown and coin details, colorful blue and pink accents, and the exact readable words SPIN plus 1 SPIN = 1 RENTAL! inside the button. The button must be fully visible from edge to edge with generous transparent padding, no clipping, no neighboring buttons, no sprite sheet, no background glow or scene, no other objects, no watermark. Preserve a true circular silhouette and clean alpha around the entire object; output exactly one button asset suitable for CSS background-image use."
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
    "home-lock": "A simple chunky orange house icon with a gold roof and a small round door, nothing else.",
    "cars-sportscar": "A simple side-view low orange sports car silhouette with a dark window and two gold wheels, nothing else.",
    "lucky-spin": "A simple round prize wheel with 6 wedges alternating orange and yellow, a gold rim and a small dark pointer at the top, nothing else.",
    "battle-pass": "A simple golden shield with a single bold orange star in the middle, nothing else.",
    "my-garage": "A simple chunky orange garage building with a raised door and a small orange car inside, nothing else.",
}


# spin-header-v2: re-composition of spin-header.png (edit endpoint).
SPIN_HEADER_V2_PROMPT = (
    "Re-compose this exact banner artwork (same SIXT SKIBIDI title lettering and style, same orange hypercar, same coins, "
    "confetti, sunburst and colour palette) with a NEW LAYOUT: "
    "(1) Move the whole title (SIXT on line 1, SKIBIDI on line 2), the car and the coins UP so the content sits in the "
    "upper-middle of the canvas; the title starts near the top-left, only a small margin from the top edge. "
    "(2) The BOTTOM 30% of the canvas must contain NO title, car, coins or objects: only calm, smooth, soft out-of-focus "
    "sunburst glow and colour (deep navy, magenta, electric blue, orange) fading gently darker toward the bottom edge, "
    "with at most a few very faint tiny sparkles; it must be easy to blur. "
    "(3) The TOP-RIGHT corner (about 45% of the width and 18% of the height) must be kept free of the car, the coins and "
    "the title: only plain sunburst rays and faint confetti there. The top-left corner may contain the title. "
    "Keep the letters crisp and spelled exactly SIXT / SKIBIDI with a capital I. No other text, no watermark, "
    "keep it full-bleed with no border."
)


# Page backdrop continuing the bottom edge of spin-header-v2.png (edit endpoint).
SPIN_BACKDROP_PROMPT = (
    "This image is the bottom strip of a vibrant festive banner (deep navy with magenta, electric blue and orange glows) "
    "at the very top of a tall portrait canvas; the rest of the canvas is flat navy placeholder. "
    "Continue the artwork seamlessly DOWNWARD from the exact bottom edge of that strip, filling the entire canvas: "
    "the glows and colours at the strip's bottom edge flow outward and smoothly diffuse into large soft, heavily blurred "
    "gradient blobs of magenta, electric blue, violet and a little warm orange, over a deep navy background, "
    "gradually darkening to solid deep navy #0f1138 at the very bottom. Pure smooth out-of-focus colour gradients only: "
    "no objects, no cars, no text, no shapes, no hard edges, no lines, no confetti, no border. "
    "Do not change the strip at the top; the first rows below it must continue its colours with no visible seam."
)

# Continuation strip source: bottom-edge generator reads this header file.
SPIN_BACKDROP_SOURCE = "spin-header-v2.png"
