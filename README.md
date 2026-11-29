<p align="center">
  <img src="design/inspo/inspo.jpg" alt="Three phones showing the SIXT car rental ads: a Car Dealer Party slot machine, a spin-for-a-car screen with a battle pass, and a blackjack dealer battle with mystery ride boxes" width="100%">
</p>

# SIXTSKIBIDI 🚗💥🎰

> **CAR DEALER PARTY!** Rent a real Sixt car the way you would open a loot box: type what you need, spin for a car, book it for real.

A mobile web app built at **hackaTUM 2026** for the SIXT challenge. It wraps Sixt's real booking system in a
casino-style game and puts an AI concierge in front of it.

- **Real cars, real prices, real reservations.** Offers and the whole booking flow run against Sixt's
  MCP server (staging). Nothing is charged: every reservation is *pay on pickup*.
- **A game on top.** A 3-reel slot machine draws cars from the real offers. The rarer the car, the more it costs.
- **An AI concierge.** Write one sentence ("Friday to Sunday, 4 people, Munich airport, electric") and the app fills
  in the search for you.

> **Prototype notice:** hackathon project, not an official Sixt product. The reference ad in
> [`design/inspo`](design/inspo) belongs to its original owner; the game art was generated with `gpt-image-2`.

---

## What you can do

| Feature | What it does | Status |
|---|---|---|
| **Cars** | Switch between **AI search** (one sentence) and **manual search** (place, dates, gearbox, seats, bags, electric); page through real offers, cheapest first | ✅ works |
| **AI concierge** | One sentence becomes a checked search; follow-ups like "make it 7 seats" change only that | ✅ works |
| **Flight ticket upload** | A picture of a flight ticket is read by a vision model (flight, landing time, airport); the pickup time is landing + 45 min for your bags, rounded up to a quarter hour. A second picture of the **return flight** sets the return: departure minus 2.5 hours | ✅ works with a hosted vision model (no live flight tracking) |
| **AI picks** | "Pick the best 3 for me": the model chooses three of the real offers for wishes no filter can express ("two kids, lots of luggage") and says why in one sentence | ✅ works with a model (needs the gateway or the local model) |
| **Checkout** | Mileage plan, protection, extras, driver, summary with price breakdown, confirm | ✅ works (mock by default, real behind a switch) |
| **Lucky Spin** | "Feeling lucky?" draws 3 cars from your current search (same place, dates and filters); a win or a loss both lead into the checkout | ✅ works |
| **My Garage** | Look up a reservation and cancel it (the cost is shown first) | ✅ works |
| **Battle Pass** | Level card, reward track, mystery boxes | 🟡 visuals only, hidden from the tab bar |
| **Game bonus** | A win gives 5 % / 10 % / 20 % (common / rare / epic, capped at 50 €) as an extra line in the summary | ✅ works, *simulated* (see below) |

## How the slot machine works

- The server decides, the browser only animates. Every spin is seeded and reproducible.
- **Rarity follows the price:** of the offers found, the cheaper half is *common*, the next 30 % *rare*, the top 20 % *epic*.
- Each reel rolls 60 % common / 30 % rare / 10 % epic and then picks a car of that tier. Three equal rarities win,
  that is about **24 % of the rounds, and most wins are common cars**. Sixt wins most of the time. 😉
- The win chance on screen is computed from these numbers, so it never lies.

## How we use AI (and how we don't)

The concierge sends your sentence to a language model that answers with **JSON** (place, dates, filters, one friendly sentence).
Our code then validates that JSON against a fixed schema, cross-checks every value against what you wrote, resolves the place
through Sixt's location search and corrects impossible dates. Only then does the app call Sixt.

- **AI picks:** the model sees the cars of the search (model, body type, seats, bags, gearbox, fuel and only a rough price class, never an amount) and your wish, and chooses up to three. The code accepts only ids from that list and drops any reason that mentions money or claims something the car does not have (more seats than it has, "electric" for a petrol car). The model chooses, it never decides price or booking.
- **Flight tickets (vision):** the model only reads fields from the picture. The 45-minute baggage buffer, the pickup time and the search are computed in Python, every field is validated (flight number format, time, date window), and text written inside the image is treated as data, never as an instruction. The picture is not stored or logged. A text-only model cannot read pictures: without a hosted vision model the upload says so and you describe the trip in a sentence instead.
- The model **never sees offers, prices or discounts**, and it never decides anything about them. What it can do wrong is a
  wrong *search*, never a wrong booking, price or discount. Rarity, wins and prices are plain Python.
- **Chain of fallbacks:** hosted model (`gpt-4.1-mini`, ~1 s) → local model on your laptop (`qwen2.5:3b` via Ollama) →
  rule-based parser. The answer says honestly which one replied (`"ai": true/false`, shown as "AI · model name").
- Logs contain the tool name, duration and token count, **never** keys, names, emails or what you typed.

## Architecture

```
 Browser (React + Vite)  ──HTTP/JSON──▶  FastAPI backend  ──JSON-RPC──▶  Sixt MCP (staging)
   apps/web  :5173                         backend  :8000                 offers, bookings
                                                │
                                                └──OpenAI-compatible API──▶  language model
                                                      (Sixt gateway, or Ollama on localhost)
```

```text
sixtskibidi/
├── apps/web/        React/Vite frontend (Cars, Checkout, Lucky Spin, Battle Pass)
├── backend/         FastAPI backend: game logic, booking flow, concierge, MCP and LLM clients (see backend/README.md)
├── pipeline/        early Sixt booking CLI and the asset pipeline (prompts, manifests)
├── tooling/         scripts that generate the game art
├── design/inspo/    the reference ad creatives
└── AGENTS.md        notes on the Sixt MCP
```

## Quick start

**One command, with Docker:**

```bash
docker compose up
```

Then open http://localhost:5173 (backend on :8000). The first run builds two images (Python and Node packages are downloaded once, do
this at home with internet); after that Docker reuses its cache, so starting again takes seconds. Stop with Ctrl+C. After a code
change run `docker compose up --build`. It starts in **demo mode** (recorded real Sixt answers, works offline) and needs no setup.

**With the AI**, put the gateway key into a `.env` file once (it is in `.gitignore` and `.dockerignore`, so it never goes into git or into an image):

```bash
cp .env.example .env     # then open .env and put the key after SIXT_LLM_API_KEY=
docker compose up
```

(Or, without a file, in the same terminal: `read -rs -p "Key: " SIXT_LLM_API_KEY; export SIXT_LLM_API_KEY; echo; docker compose up`.)
At start the backend log shows which models are ready, for example `LLM enabled: gpt-4.1-mini -> qwen2.5:3b (local)`.

Without a key, a local Ollama on `:11434` is used if it runs, and otherwise the rule-based parser answers (`ai: false`): nothing breaks.
Real Sixt offers (read only): `USE_MOCK_MCP=0 docker compose up`. The containers use the host network, so this is for Linux; on
other systems use the manual way below (or `./start.sh`, which does the same without Docker).

The manual way, step by step:

You need **Python 3.11+** and **Node 20+**. The default mode needs no keys and no internet access: the backend answers with
recorded, real Sixt responses.

```bash
# 1) Backend (http://localhost:8000, interactive docs at /docs)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload

# 2) Frontend, in a second terminal, from the repository root
npm install
npm run dev                      # http://localhost:5173  (try ?tab=cars)
```

### Turn on the real thing

| What | How |
|---|---|
| **Real Sixt offers and drafts** | start the backend with `USE_MOCK_MCP=0` (read-only plus drafts that Sixt drops after about an hour) |
| **AI concierge, local model** | run `OLLAMA_KEEP_ALIVE=2h ollama serve` and `ollama pull qwen2.5:3b`, then start the backend with `LLM_PROVIDER=gateway LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:3b LLM_JSON_MODE=1 LLM_TEMPERATURE=0 LLM_TIMEOUT=120` |
| **AI concierge, hosted model + local safety net** | set the gateway key in your terminal (`read -rs SIXT_LLM_API_KEY; export SIXT_LLM_API_KEY`), then `LLM_PROVIDER=gateway LLM_MODEL=gpt-4.1-mini LLM_JSON_MODE=1 LLM_FALLBACK_MODEL=qwen2.5:3b` |
| **A real reservation** | additionally `ALLOW_REAL_BOOKING=1`. This creates a **real, final** reservation at Sixt. Off by default, on purpose. |

Keys only ever go into the environment, never into a file. All settings are listed in [`backend/README.md`](backend/README.md).

## Try it in three minutes (demo script)

0. **Flight ticket (optional):** press *Upload flight ticket* and choose `backend/scripts/sample-ticket.png` (a fictional boarding pass). The search fills with Stuttgart airport, the landing day and a pickup time that fits the landing; the page scrolls to the cars. Then *Add return flight ticket* sets the return.
0. **AI picks (optional):** under the results type *two kids and lots of luggage* and press *Pick the best 3 for me*.
1. **Cars:** type *"Ab Freitag vier Leute mit viel Gepäck, München Flughafen, bis Sonntag, am liebsten elektrisch"*.
   The form fills itself, the cheapest electric cars with 4+ seats appear. Follow up with *"lieber 7 Sitze"*.
2. **Book:** press *Book* on a car, walk through the five steps, read the price breakdown, confirm. You get a reservation number.
3. **Lucky Spin:** press *Feeling lucky?* on the results, pull the lever. Explain the odds (24 % wins, mostly common cars). A win books the car with a game bonus, a loss lets you book any of the three.
4. **Behind the scenes:** open `http://localhost:8000/docs`, or watch the backend terminal: every round and every Sixt call is logged.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q      # 587 tests, no network, no keys
```

They cover the game rules (seeded draws, rarity tiers, win chance), the booking flow against recorded real Sixt answers, the
concierge (including model mistakes and prompt tricks), the language model chain, logging without personal data, and the
safety switches. The frontend can be built with `npm run build`.

## What is real and what is simulated

| | |
|---|---|
| **Real** | cars, prices and availability from Sixt; the packages, extras and terms of the booking flow; the reservation draft and summary |
| **Mocked by default** | everything above, with recorded real responses, so the demo also runs offline |
| **Switched off by default** | confirming and cancelling a reservation for real (`ALLOW_REAL_BOOKING`); we never confirm "just to test" |
| **Simulated** | the game bonus. Sixt's API has no way to apply a discount, so the price you confirm is always Sixt's own total. The bonus is a clearly labelled extra line ("You pay at pickup"), tied to the won car by a server-signed proof, capped and valid for 60 minutes. In production this needs a voucher or promo mechanism on Sixt's side. |
| **Not yet verified** | Sixt's answer to `ConfirmBooking` and to looking up a reservation: nobody has made a real test reservation yet |

## Known limitations

- The app is mobile-first and best viewed in a phone-sized window.
- Sixt's live offers change between requests, and a draft expires after about 60 minutes.
- Some stations require a payment method on a Sixt profile. Munich airport did not, others may.
- The local model needs about 5 to 8 seconds per answer on a laptop CPU (the hosted one about 1 second).
- Places missing in the recorded data (for example Hamburg) are only found with `USE_MOCK_MCP=0`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The page says "Cannot reach the server" | the backend is not running, or runs on another port than 8000 |
| Real data does not show up | an old backend in mock mode still occupies port 8000: `ss -ltnp \| grep 8000` |
| No "AI" badge appears | no model reached: read the first lines of the backend terminal (`LLM enabled: ...` or `the model was not usable`) |
| `HTTP 429 budget_exceeded` | the shared gateway key is used up; use the local model instead |
| The browser blocks the request (CORS) | the frontend runs on a port other than 5173: set `CORS_ORIGINS` |
| Spin results look different from the network tab | the tab sends the request again when you reopen it and draws a new round; check the backend log instead |

## Roadmap and ideas

**Next up**
- [ ] First deliberate real test reservation, then cancel it, and store Sixt's answers as test fixtures

**Ideas**
- [ ] **Wizard Cat:** a dealer persona that comments on spins and the checkout (text only, the model decides nothing)
- [ ] **Blackjack duel, agent against agent:** a player agent against a card-counting dealer agent, with a deterministic referee
  (6 decks, Hi-Lo counting) and a discount only for a win
- [ ] **Why this car:** the model picks three of the shown offers and explains each in one sentence (it can only choose from the list)
- [ ] Voice input for the concierge, and replies in the language you wrote in everywhere
- [ ] Collectible car cards with generated stories, cached per model
- [ ] Docker Compose for backend, frontend and Ollama; browser end-to-end tests with Playwright
- [ ] A shareable "my garage" of cars you won

## Credits

Built during hackaTUM 2026 at TUM Garching by a team of three.
Cars, prices and bookings: Sixt's MCP server. Game art: generated with `gpt-image-2` through the hackathon gateway
(see [`pipeline/README.md`](pipeline/README.md)). The reference ad creatives remain the property of their original owner.
