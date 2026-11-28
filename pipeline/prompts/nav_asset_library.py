"""Coherent image prompts for the five mobile bottom-navigation assets."""

STYLE = """Create a single square mobile-app navigation icon in the same visual language as a wildly gamified car-rental app inspired by Temu/Aliexpress promotional UI: maximal engagement, colorful, overloaded, playful and glossy. Use bold cartoon outlines, chunky 2D game-UI rendering, saturated neon colors (electric blue, hot pink, orange, purple, yellow), dramatic highlights, metallic gold accents, sparkles, confetti, and a subtle dark-blue arcade backdrop. The icon must be centered, front-facing, highly legible at 64px, with a thick gold/orange sticker-like border and soft shadow. No words, no letters, no numbers, no watermark, no realistic photography, no UI frame, no extra objects touching the edges. Output one isolated icon on a square canvas."""

ASSETS = {
    "home-lock": "A cute oversized golden padlock with a tiny car-shaped keyhole, glowing lock shackle, orange and pink enamel details, and a small burst of victory stars.",
    "cars-sportscar": "A flashy low red-orange exotic sports car viewed in three-quarter front view, with cyan windows, gold rims, exaggerated cartoon highlights, and speed streaks.",
    "lucky-spin": "A colorful casino prize wheel with a gold rim, wedges in pink, yellow, cyan and purple, tiny car prizes around the rim, and a shiny red pointer at the top.",
    "battle-pass": "A golden shield badge with a bright star and a small golden trophy in front, surrounded by a vivid blue XP glow, level-up sparkles, and a purple ribbon.",
    "my-garage": "A cute blue-purple garage building with a raised door revealing a shiny sports car inside, a gold roof sign shape without text, neon pink trim, and celebratory sparkles.",
}


def prompt_for(asset: str) -> str:
    return f"{STYLE}\n\nSubject: {ASSETS[asset]}"
