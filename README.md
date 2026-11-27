<p align="center">
  <img src="assets/img/inspo.jpg" alt="Three phones showing the SIXT car rental ads: a Car Dealer Party slot machine, a spin-for-a-car screen with a battle pass, and a blackjack dealer battle with mystery ride boxes" width="100%">
</p>

# SIXTSKIBIDI 🚗💥🎰

> **CAR DEALER PARTY!** — the only car rental site with a battle pass, a slot machine, and a legally distinct Lamborghini.

A fully static, zero-build, maximum-slop parody landing page. It takes the ad creatives in
[`assets/img/inspo.jpg`](assets/img/inspo.jpg) — three phones showing a casino-fied car rental app —
and rebuilds that energy as a real website: confetti, countdowns, mystery boxes, fake jackpots,
four thousand cookies, and an unreadable terms link.

**Status: scaffolding only.** This repo currently contains the layout, the source image, and this
README. No HTML, CSS, or JS has been written yet.

---

## Why does this exist?

The image is a screenshot of three SIXT mobile ads: a "CAR DEALER PARTY!" slot machine,
"100% FREE SPIN", a Battle Pass (Season 3, Level 14/50), a blackjack "Dealer Battle" promising
an upgrade for a double-down, "MIETRABATTE vs. WETTEN", and Mystery Ride Boxes for 5€.
It is a car rental funnel wearing a gacha game's skin.

This project asks the obvious question: **what if the website committed even harder?**

> **Disclaimer:** This is a parody. Not affiliated with, endorsed by, or legally acknowledged by
> SIXT SE, Lamborghini, blackjack, or the concept of renting a car. Do not show up at a rental
> counter at 3 a.m. asking about the battle pass.

---

## Project layout

```text
sixtskibidi/
├── index.html                  # planned — single-page site (hero, spin, battle pass, duel, boxes, receipts, FAQ)
├── css/
│   └── style.css               # planned — all styling, no framework, no build step
├── js/
│   └── main.js                 # planned — countdown, slot machine, toasts, modal, cookie banner, easter egg
├── assets/
│   ├── favicon.svg             # planned — flaming S coin
│   └── img/
│       ├── inspo.jpg           # web-optimized reference (2000×1116, ~500 KB)
│       └── inspo-original.jpg  # original 2752×1536, 3.3 MB, untouched
└── README.md
```

No `package.json`, no bundler, no node_modules. If you can open a file, you can run it.

---

## Planned page

One long, loud scroll:

| Section | What it does |
| --- | --- |
| **Ticker** | Infinite marquee: `99% OFF • LIMITLESS FUN! • HURRY UP • NO CAP` |
| **Header** | Logo, fake app nav, notification bell with `99+`, sticky CTA |
| **Hero** | Stacked "CAR DEALER PARTY!" display type, spinning `100% FREE SPIN` badge, live-ish countdown that resets forever, floating coins |
| **Lucky Spin** | Playable 3-reel slot machine. Always pays out in disappointment. Transparent odds table: `0.0001% Lambo / 99.9999% Fiat Panda` |
| **Battle Pass** | Season 3, Level 14/50, XP bar, reward nodes, `MIETEN FREISCHALTEN` upsell |
| **Dealer Battle** | Dealer vs. you. "I DOUBLE DOWN FOR AN UPGRADE!" Buttons for `MIETRABATTE` and `WETTEN`; dealer always draws 21 |
| **Mystery Ride Box** | Two identical boxes, 5€ each, same reward pool, pity system is a lie |
| **Receipts** | The original ad screenshot, presented as a leaked design doc |
| **FAQ** | Is this real? Can I get a Lambo for 1€? Why does a rental site have a battle pass? |
| **Hurry Up** | Fake email capture + final countdown + another 99% OFF badge |
| **Footer** | Parody notice, 8,000-word legal fine print in Comic Sans, "SIXT-free since 2025" |

Floating on top of all of it: a cookie banner where both buttons are "Accept all", a mobile-style
bottom tab bar, toasts, coin rain, and an easter egg for typing **`skibidi`**.

---

## Design direction

- **Palette:** SIXT orange, casino gold, deep indigo, hot pink, toxic lime, cyan.
- **Type:** `Bangers` for the yelling, `Outfit` for the reading, `Comic Neue` for the legal text.
  Loaded from Google Fonts with local fallbacks (`Impact`, `Comic Sans MS`).
- **Shape language:** thick borders, hard offset shadows, skewed stickers, gradient glows,
  dashed coupon borders, everything slightly rotated.
- **Motion:** reels, marquee, floating coins, progress fill, button shake. All of it respects
  `prefers-reduced-motion`.
- **Accessibility that survives the joke:** semantic landmarks, real buttons, visible focus,
  alt text on the screenshot, and the slot machine still works from the keyboard.

---

## Running it (once the page exists)

There is nothing to install. Any static server works:

```bash
python3 -m http.server 6969
# http://localhost:6969
```

Double-clicking `index.html` should also work, since there is no fetch-based data loading.

---

## Deploying

Drop the repo root on **GitHub Pages**, **Netlify**, **Cloudflare Pages**, or **Vercel** as a
static site. No build command, no output directory, no environment variables. Ship the slop.

---

## Roadmap

- [x] Move the source image into `assets/img/`
- [x] Make a web-optimized copy for the page
- [x] Write the README
- [ ] `index.html`
- [ ] `css/style.css`
- [ ] `js/main.js`
- [ ] `assets/favicon.svg`
- [ ] Spin physics that feel illegal
- [ ] Season 4

---

## Fine print

Parody project. All memes are used under the fair-use doctrine of "it was right there."
The source image remains the property of its original owner. See the site's future cookie banner,
which will use 4,321 cookies to explain this more slowly.
