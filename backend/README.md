# SIXTSKIBIDI Backend

FastAPI backend. It fetches locations and offers from the Sixt MCP and exposes them to the
frontend as a simple JSON API. Without network access or without reaching Sixt it runs in
**mock mode**, using real, stored responses.

## Running it

First time only (`.venv` is not in the repo):

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Start the server:

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload                      # mock data (default)
USE_MOCK_MCP=0 .venv/bin/uvicorn app.main:app --reload       # real Sixt MCP, read-only
```

- API: <http://localhost:8000>
- Interactive docs to try the endpoints: <http://localhost:8000/docs>
- If something already runs on port 8000, `ss -ltnp | grep 8000` shows the process. A stale
  mock-mode server is a common reason for "I don't get real data".

Tests (run them from `backend/`, where `pytest.ini` lives):

```bash
.venv/bin/python -m pytest -q
```

The tests need no network and never call the real MCP.

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `USE_MOCK_MCP` | `1` | `0` = real Sixt MCP, anything else = mock data |
| `SIXT_MCP_URL` | hackathon stage URL | address of the MCP server |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | allowed frontend origins (Vite) |
| `ALLOW_SPIN_SEED` | off | `1` = clients may send a `seed` to `/api/spin` (tests, deterministic demos) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, ... (see "Logging") |
| `LLM_PROVIDER` | `mock` | `gateway` = use a real model (see "AI Concierge"), anything else = rule-based, no AI |
| `LLM_MODEL` | none | model id from the gateway's `/v1/models`, required with `gateway` |
| `SIXT_LLM_API_KEY` | none | the gateway key (`SIXT_IMAGE_API_KEY` works too). **Only in the environment, never in a file.** |
| `LLM_BASE_URL` | `https://llm.orange.sixt.com/v1` | OpenAI-compatible gateway |
| `LLM_JSON_MODE` | off | `1` = also send `response_format: json_object` (not every model accepts it; recommended for small local models) |
| `LLM_FALLBACK_MODEL` | none | second model to use when the first is unavailable, normally the local one (`qwen2.5:3b`) |
| `LLM_FALLBACK_BASE_URL` | `http://localhost:11434/v1` | address of the second model (Ollama by default) |
| `LLM_TEMPERATURE` | not sent | e.g. `0` for the same answer every time (some models reject the parameter, so it is only sent when set) |
| `LLM_TIMEOUT` | `30` | seconds to wait for the model; a local model on a CPU needs more (e.g. `120`) |
| `ALLOW_REAL_BOOKING` | off | `1` = `POST /api/bookings/{id}/confirm` may create a **real** reservation at Sixt (needs `USE_MOCK_MCP=0`) |

The MCP needs no API key. Keys never go into files, only into environment variables.

## Endpoints

### `GET /health`

`{"status": "ok"}`

### `GET /api/locations`

Location search (SuggestLocations). The frontend shows the results and the user picks one.

| Parameter | Required | Meaning |
|---|---|---|
| `query` | yes | search text, at least 2 characters, e.g. `Munich` |
| `purpose` | no | `1` = pickup, `2` = return |

```json
{"locations": [
  {"location_id": "BRANCH:11", "title": "München Flughafen", "type": "airport", "is_branch": true}
]}
```

### `GET /api/offers`

Offers for a place and a period. `location_id` comes from `/api/locations`.

| Parameter | Required | Meaning |
|---|---|---|
| `pickup_location_id` | yes | e.g. `BRANCH:11` |
| `return_location_id` | no | empty = return at the pickup location |
| `pickup_date`, `return_date` | yes | `YYYY-MM-DD`, separate, so multi-day rentals work |
| `pickup_time`, `return_time` | no | `HH:MM` |
| `driver_age` | no | 18 to 99, can change the price |
| `transmission` | no | filter: `automatic` or `manual` |
| `electric_only` | no | filter: `true` = only electric cars |
| `min_passengers`, `min_bags` | no | filters: at least this many seats / bags |
| `page` | no | page number, 8 offers per page, cheapest first (default 1) |
| `offer_matrix_id` | for `page` > 1 | taken from the first page's response (`422` if missing) |

This is the endpoint for a catalogue page ("Cars"): search, filter, then page through the results.
To get the next page, send the **same search and filters** again plus `page` and the `offer_matrix_id`
from the first response. If the user changes the search or a filter, start again at page 1.

```json
{"page": 1, "total_pages": 12, "total_offers": 93, "offer_matrix_id": "856bc43a-...",
 "offers": [{
  "offer_id": "MBMR-11-11", "title": "Fiat 500", "group_type": "SEDAN",
  "transmission": "manual", "passengers": 2, "bags": 2,
  "price_total": 78.98, "currency": "EUR",
  "is_electric": false, "is_hybrid": false,
  "image_url": "https://www.sixt.com/.../fiat-500-hatch-2d-white-2023-JV.png"
}]}
```

**Pages overlap by one offer.** The Sixt server repeats the last offer of a page as the first offer
of the next page (seen on the real server, several times). When appending pages in the UI, drop
offers whose `offer_id` is already in the list.
A search without matches returns `"offers": []` with `total_offers: 0` (not an error).
Prices and cars depend on the date, and they also change between calls: the Sixt offers are live.
In mock mode the 36 stored cars are paged and filtered the same way.
`image_url` is the original Sixt photo, not the stylized AI image.

### `POST /api/spin`

One spin of the slot machine. Takes the same search fields as `/api/offers` as a JSON body and
draws one car from the offers of that search.

```json
{"pickup_location_id": "BRANCH:11", "pickup_date": "2026-12-02", "return_date": "2026-12-05"}
```

Optional body fields: `return_location_id`, `pickup_time`, `return_time`, `driver_age`, and
`seed` (only if `ALLOW_SPIN_SEED=1`, otherwise `403`).

```json
{
  "rarity": "rare",
  "car": {"offer_id": "UDAC-11-11", "title": "Lucid Air GT/ Touring", "price_total": 209.99, "...": "..."},
  "body": "sedan",
  "sprite": "/assets/cars/rarity/car-sedan-rare.png",
  "seed": 3622792653,
  "offer_matrix_id": "72765e8f-812d-4dde-b2cc-9dc1ee619041",
  "odds": {"common": 60, "rare": 30, "epic": 10}
}
```

- `sprite` is a path on the **frontend** server (`apps/web/public/assets/cars/rarity/`), not on the backend.
- `offer_matrix_id` and `car.offer_id` are what `CreateBooking` will need later.
- `odds` is the chance per spin in percent, handy for an odds table in the UI.
- The first spin of a search takes about 2 s (it fetches the offer pool from Sixt). Further spins
  of the same search come from the cache (about 0.2 s), so a respin is just another `POST`.
- The server rolls the seed itself and returns it, so a spin can be reproduced.

**How the draw works** (all in `app/game/`, deterministic and seeded, no LLM involved):

1. *Pool:* 5 pages of `GetOffers` (start, quarter, middle, three quarters, end). The pages are sorted
   by price, so the pool covers cheap to expensive cars.
2. *Tiers by price rank:* cheapest 50 % = `common`, next 30 % = `rare`, most expensive 20 % = `epic`.
   Cars with the same price always share a tier. Tiers adapt to every location automatically.
3. *Draw:* roll the rarity (60 % common, 30 % rare, 10 % epic), then a random car of that tier.
4. *Sprite:* `group_type` is mapped to one of 5 bodies (`app/game/bodies.py`), the sprite is
   `car-{body}-{rarity}.png`.

Constants to tune: `WEIGHTS` and `TIER_PERCENT` in `app/game/rarity.py`.

### `POST /api/slot`

One round of the slot machine with **three reels**. Same request body as `/api/spin`. The server
decides the verdict, the frontend only animates it.

```json
{
  "reels": [
    {"rarity": "common", "car": {"title": "Seat Ibiza", "...": "..."}, "body": "sedan",
     "sprite": "/assets/cars/rarity/car-sedan-common.png"},
    {"rarity": "common", "car": {"...": "..."}, "body": "suv", "sprite": "/assets/cars/rarity/car-suv-common.png"},
    {"rarity": "rare", "car": {"...": "..."}, "body": "sedan", "sprite": "/assets/cars/rarity/car-sedan-rare.png"}
  ],
  "won": false,
  "prize": null,
  "seed": 3622792653,
  "offer_matrix_id": "72765e8f-812d-4dde-b2cc-9dc1ee619041",
  "odds": {"common": 60, "rare": 30, "epic": 10},
  "win_chance": 24.4,
  "win_share": {"common": 88.5, "rare": 11.1, "epic": 0.4}
}
```

- **Each reel is its own spin** (rarity first, then a car of that tier). The three cars are
  different (drawn without replacement), unless the pool has fewer than three cars.
- **You win if all three reels have the same rarity.** Then `prize` is one of the three cars,
  picked at random; otherwise `prize` is `null`. The body type does not have to match.
- `win_chance` and `win_share` are computed from the weights, so they stay correct if the weights
  change: with 60/30/10 you win about 24 % of the rounds, and 88.5 % of the wins are `common` cars
  ("Sixt wins most of the time"). They ignore side effects of very small pools.
- `offer_matrix_id` and `prize.car.offer_id` are what `CreateBooking` will need later.

`/api/spin` (a single reel) is still available.

### AI Concierge: `POST /api/concierge`

The player writes what they need, the backend turns it into a checked search.

```json
{"text": "Ab Freitag 4 Leute mit viel Gepäck, München Flughafen, bis Sonntag, am liebsten elektrisch"}
```
```json
{
  "reply": "Looking for an electric car for 4+ people with room for 4+ bags at München Flughafen from Fri 04 Dec to Sun 06 Dec.",
  "ai": false,
  "search": {"pickup_location_id": "BRANCH:11", "pickup_date": "2026-12-04", "return_date": "2026-12-06",
             "electric_only": true, "min_passengers": 4, "min_bags": 4, "transmission": null, "pickup_time": null, "return_time": null},
  "location": {"location_id": "BRANCH:11", "title": "München Flughafen", "...": "..."},
  "alternatives": [{"title": "München Hauptbahnhof", "...": "..."}],
  "assumptions": [],
  "intent": {"location_query": "München airport", "...": "..."}
}
```

- `search` is exactly the parameter set of `GET /api/offers`: pass it on to show the cars.
- For a follow-up ("make it 7 seats"), send the previous answer's `intent` as `previous`: only what the player changes is
  replaced. Missing dates are filled in (tomorrow, 3 days) and listed in `assumptions`; a place Sixt does not know gives
  `pickup_location_id: null` and a question in `reply`.
- **`ai: true` means a language model understood the sentence, `ai: false` means the rule-based fallback did** (fixed patterns
  for German and English, no AI). The fallback is used without a model, when the model fails, is rate limited or answers
  something unusable.
- **The model only says what is searched.** It never sees or returns prices, offers or discounts. Whatever it returns is
  validated against a fixed schema (`SearchIntent`), places are resolved by our own location search, and dates are corrected.
  The reply text is cut to 300 characters.
- **The model is cross-checked against the sentence ("grounding").** Small models invent filters, flip negations and miscalculate
  dates (a 3B model returned `manual` for "no manual please"). So the rule-based parser always runs too: what it finds with
  certainty in the text (dates, counts, known cities, negations) wins, and a value only the model has is accepted only if the
  sentence has a cue for it (a weekday for a date, a number next to "Koffer"/"people" for a count, the place must appear in
  the sentence). The model fills the gaps: places the rules do not know, free phrasing, and the reply sentence.
  The prompt contains a calendar of the next 10 days so the model never calculates dates, and two examples generated by the rules.
- To switch the model on: `LLM_PROVIDER=gateway LLM_MODEL=<id>` and the key in `SIXT_LLM_API_KEY` (see the table above).
- **Local model (no key, no budget, works offline):** with [Ollama](https://ollama.com) running
  (`OLLAMA_KEEP_ALIVE=2h ollama serve`, `ollama pull qwen2.5:3b`):
  `LLM_PROVIDER=gateway LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:3b LLM_JSON_MODE=1 LLM_TEMPERATURE=0 LLM_TIMEOUT=120`.
  For a `localhost` address no key is needed, and an `SIXT_LLM_API_KEY` from the environment is deliberately **not** sent there.
  On a laptop CPU a request takes about 5 to 8 seconds (the first one up to 30 s while the model loads).
- **Chain: gateway, then local model, then rules.** With `LLM_FALLBACK_MODEL` set the backend tries the models in order. If one
  is unavailable (network, HTTP error, budget, rate limit) it is skipped for 60 seconds so that nobody waits for the same
  failure again; a single unusable answer (not JSON) does not put a model on hold. If all fail, the rule-based parser answers
  (`ai: false`). The response names the model that really answered: `"model": "gpt-4.1-mini"`, shown in the UI as "AI · gpt-4.1-mini".
- **Which model?** Measured on the three example sentences through the whole pipeline (2026-11-28): `gpt-4.1-mini` 0.8 s,
  `claude-haiku-5.5` 1.4 s, `vertex_ai/gemini-3.5-flash-lite` 1.4 s, all with correct facts; the local `qwen2.5:3b` about 6 s.
  The reply text of the model is checked too: Cyrillic, CJK and so on, and anything about money (€, %, discount, free, price)
  are rejected and replaced by a generated sentence.
- Recommended demo setup (gateway first, local model as a safety net):
  `LLM_PROVIDER=gateway LLM_MODEL=gpt-4.1-mini LLM_JSON_MODE=1 LLM_FALLBACK_MODEL=qwen2.5:3b LLM_TEMPERATURE=0 LLM_TIMEOUT=120`
  plus the key in `SIXT_LLM_API_KEY` and `ollama serve` running. (`LLM_TEMPERATURE=0` is accepted by `gpt-4.1-mini`; drop it if a
  model rejects it.)
- Any other OpenAI-compatible service works by setting `LLM_BASE_URL`, `LLM_MODEL` and the key (for example Groq or Google's
  OpenAI-compatible endpoint). The team gateway key was used up (HTTP 429, `budget_exceeded`) on 2026-11-28.
  The client (`app/llm/client.py`) calls the OpenAI-compatible `POST {base}/chat/completions`, caps itself at 30 requests a
  minute (the team shares 60) and caches identical questions for 10 minutes. Logs contain the model, duration and token
  count, never the key or what the player typed.

### Flight ticket: `POST /api/concierge/ticket`

A picture of a flight ticket becomes a search with a pickup time that fits the landing ("multimodal trip planning").

```json
{"image_base64": "<PNG, JPEG or WebP, Base64, at most 6 MB>", "mime_type": "image/png"}
```

The answer is a normal concierge answer (`reply`, `ai`, `model`, `search`, `location`, `alternatives`, `assumptions`, `intent`)
plus `ticket`: `flight_number`, `arrival_airport`, `arrival_date`, `arrival_time`, `terminal`, `pickup_time`, `buffer_minutes`.
`search.pickup_time` is set, so `GET /api/offers` and the booking get the time as well.

Who does what:

- **The model** reads the picture and returns fixed fields (flight number, destination airport, arrival date and time,
  terminal). It never returns a pickup time, a price or anything else.
- **The code** (`app/services/ticket.py`) validates every field (flight number format, `HH:MM`, a date between yesterday and a
  year ahead, text length), computes the pickup (`landing + BAGGAGE_BUFFER_MIN` = 45 minutes, rounded up to a quarter hour, may
  cross midnight), finds the airport with the location search (an airport code is the fallback) and builds the search. A one-way
  ticket has no return date, so 3 days are assumed and listed in `assumptions`.
- **Text inside the image is data.** The prompt says so, and since only the fixed fields are accepted and validated, an
  instruction written on a "ticket" cannot change anything else.
- **Privacy:** the picture is neither stored, cached nor logged, and the log never contains the flight number or other
  contents. Only "ticket ok", the model name, the location and the pickup time are logged.

Status codes: `422` the picture is unreadable or shows no landing time (the message says what to upload instead), `503` no
model that can read pictures is available (no gateway model configured; the local 3B model cannot read pictures), the request
body is invalid when the type or size is wrong.

**Return flight:** the same endpoint with `"purpose": "return"` and `"previous"` (the `intent` of the arrival answer) reads the
DEPARTURE of the return flight and completes the search: `return_time = departure - RETURN_BUFFER_MIN` (150 minutes to hand the car
back and get to check-in, rounded down to a quarter hour, may fall on the day before). The answer has `return_ticket` instead of
`ticket`. It is refused with 422 if there is no earlier search ("upload your arrival ticket first") or if the flight leaves before the
pickup. If the return flight leaves from another airport than the pickup place, that is listed in `assumptions` (one return place per search).

Not built: flight tracking (no data source for delays). Try it with a real model:

```bash
cd backend
read -rs -p "Gateway-Key: " SIXT_LLM_API_KEY; export SIXT_LLM_API_KEY; echo
LLM_PROVIDER=gateway LLM_MODEL=gpt-4.1-mini LLM_JSON_MODE=1 LLM_TEMPERATURE=0 \
  .venv/bin/python scripts/try_ticket.py scripts/sample-ticket.png
```

`scripts/sample-ticket.png` is a fictional boarding pass (drawn from `scripts/sample-ticket.html`).

### AI picks: `POST /api/curate`

The model chooses the best cars of a search for wishes that no filter can express ("two kids and lots of luggage", "something sporty").

```json
{"pickup_location_id": "BRANCH:225", "pickup_date": "2026-12-12", "return_date": "2026-12-15", "pickup_time": "15:30",
 "electric_only": false, "min_passengers": 4, "wish": "two kids and lots of luggage"}
```

The search fields are the same as for `GET /api/offers` (filters optional), `wish` is 1 to 300 characters. Answer:
`{"ai": true, "model": "...", "picks": [{"car": {...}, "reason": "..."}], "offer_matrix_id": "..."}` with at most 3 picks. The
`offer_matrix_id` is the one of the pool, so a pick is booked like a won car (`POST /api/bookings`).

- **The model sees** model name, body type, seats, bags, gearbox, fuel and a price class (budget, standard, premium) for up to 60 cars
  sampled across all prices. It never sees an amount.
- **The code checks** every pick (`app/services/curator.py`): the id must be one of the cars the model was shown, duplicates are dropped,
  at most 3. The reason is dropped (the car stays, without a sentence) if it mentions money, discounts or foreign scripts, or if it claims
  more seats or bags than the car has, "electric" or "hybrid" for another fuel, or the wrong gearbox. Text in the wish is data.
- **The wishes are not logged.** `503` if no model is configured or reachable (rules cannot replace this choice). `404` if no car matches the
  filters. A garbage answer gives `picks: []`, not an error.

### Booking flow: `/api/bookings/...`

Turns a chosen car into a reservation. It does not matter where the car came from (the Cars page,
`/api/spin` or `/api/slot`): all it needs is `offer_matrix_id` and `offer_id`.
Two implementations behind the same contract (`app/schemas_booking.py`):

- **Mock** (default, `USE_MOCK_MCP=1`): state in memory, nothing is ever booked. It uses the **real**
  packages, add-ons, ids and terms that Sixt returned for a draft (stored in `tests/fixtures/booking/`);
  only the prices are simplified (no taxes and fees).
- **Real** (`USE_MOCK_MCP=0`, `McpBookingService`): calls the Sixt MCP (`CreateBooking` to
  `GetBookingSummary`). These steps only create **drafts**, which Sixt discards after about 60 minutes.
  `app/services/booking_map.py` translates Sixt's answers into our models.

**Confirming for real is switched off by default.** `ConfirmBooking` creates a real, final reservation, so
`POST .../confirm` answers `403` unless the backend is started with `ALLOW_REAL_BOOKING=1` (and
`USE_MOCK_MCP=0`). The guard is the very first check; nothing is sent to Sixt before it. Before
`ConfirmBooking` the service re-checks everything itself (driver complete, price as shown, terms).
The shape of Sixt's answer to `ConfirmBooking` has never been seen (we never confirmed one for testing),
so the first real confirmation should be done deliberately and its result checked.

Differences to the mock that the real server has: it does not enforce the add-on `max_quantity` (we
do), the minimum driver age depends on the vehicle (`422`: "the driver is too young for this vehicle"),
and the last booking step is only possible for stations that need no stored payment method.

| Step | Request | Notes |
|---|---|---|
| 1. Draft | `POST /api/bookings` `{offer_matrix_id, offer_id, search?}` | `201`, returns `booking_id`, `vehicle`, `total_price`. Drafts expire after about 60 min. `search` (same fields as `/api/spin`) is only used by the mock to fill the summary. |
| 2. Mileage | `GET /api/bookings/{id}/mileage-plans`, `PUT .../mileage-plan` `{plan_number}` | The first plan is **preselected** (like at Sixt), the user may switch. If `auto_selected` is true there is only one plan. |
| 3. Protection | `GET .../protection`, `PUT .../protection` `{package_id}` | Optional. `null` clears the choice; Sixt also has a package "No extra protection" (`999999`). |
| 4. Extras | `GET .../addons`, `PUT .../addons` `{items: [{charge_code, quantity}]}` | extras not mentioned stay, quantity 0 removes one |
| 5. Driver | `PUT .../driver` | first/last name, email, phone **with country code** (`+49 ...`), date of birth (18+) |
| 6. Summary | `GET .../summary` | vehicle, pickup/dropoff, choices, `price_breakdown`, `total_price`, `terms`, `payment_plan`. Always show it before confirming. |
| 7. Confirm | `POST .../confirm` `{confirmed: true, agreed_total_price, consent_ids}` | final. Returns `reservation_number`. Payment is on pickup. |

Every change (steps 2 to 5) returns the new `total_price`, `currency` and `missing_driver_fields`.

**Prices:** only `total_price` is binding. The prices of single lines (`price`: `{label, amount, unit}`)
are hints, net, per day or one-time (`unit`: `day`, `one_time`, `day_and_driver`); taxes and fees come on
top and Sixt may add its own discounts (see `price_breakdown`, a `DISCOUNT` section appears when there
is one). Show `label` as it is and the `total_price` as the sum.

Confirming only works when: `confirmed` is `true`, all driver fields are set, `agreed_total_price`
equals the current total (otherwise `409` with the new `total_price`, show the summary again), and every
term with `required: true` is in `consent_ids`. At the moment Sixt marks no term as required: the
text-message choice (`TEXT_MESSAGE_V2` or `NO_SMS`, send at most one) is optional, and the privacy and
terms notice (`confirmation: "none"`) is only shown.

Sixt told us for Munich airport that no payment method is needed (`payment_required_at_booking: false`);
other stations may require one stored in the Sixt profile, which we do not have.

Typical frontend flow: `POST /api/bookings`, then the steps in order (the user may skip protection
and extras), then `GET summary`, then `POST confirm` after an explicit "yes".

### My Garage: `/api/reservations/...`

Look up and cancel a reservation. Sixt needs **reservation number, last name and email exactly as on the
reservation**, there is no list of "my" reservations. Everything is a `POST` with a JSON body so that name and
email never end up in a URL (and in server logs). Body of all three: `{reservation_number, last_name, email}`.

| Endpoint | Extra body fields | Result |
|---|---|---|
| `POST /api/reservations/lookup` | | `status` (`confirmed`/`cancelled`), vehicle, pickup/dropoff, driver, total |
| `POST /api/reservations/cancel-preview` | | `can_cancel`, `cancellation_cost {amount, currency}`, `reason`. Cancels nothing. |
| `POST /api/reservations/cancel` | `confirmed: true`, `agreed_amount`, `agreed_currency` | `cancelled: true`. **Final.** |

Cancelling is two steps, like confirming a booking: show the cost from `cancel-preview`, and only after an
explicit "yes" send `cancel` with exactly that amount. If the cost changed in the meantime the answer is `409`
with the current `cancellation_cost`.

- `404`: no reservation for these details. The message does not say whether number, name or email was wrong.
  With real Sixt it also says to wait a minute: a reservation confirmed moments ago can take up to a minute to appear.
- `409`: already cancelled, cannot be cancelled, or the cost changed.
- **Real cancelling is switched off by default** (`403`), with the same switch as confirming:
  `ALLOW_REAL_BOOKING=1`. Before the final call the service looks the reservation up and asks for the cost again.
- **Mock:** works on the reservations that the mock booking flow confirmed. Cancelling is free when pickup is at
  least 2 days away, otherwise 20 % of the total.
- **Not verified against real data:** we never saw a real reservation, so the shape of Sixt's `GetBooking` and
  `CancelBooking` answers is an assumption (read tolerantly in `booking_map.normalize_reservation`). After the first
  real reservation, store its answers as fixtures and tighten the tests.

### Errors

| Status | Meaning |
|---|---|
| `403` | `/api/spin`, `/api/slot`: a `seed` was sent but `ALLOW_SPIN_SEED` is not set |
| `404` | `/api/spin`, `/api/slot`: Sixt has no offers for this search. Bookings: unknown or expired `booking_id` |
| `403` | also `POST /api/bookings/{id}/confirm`: real booking is disabled (`ALLOW_REAL_BOOKING` not set) |
| `409` | Bookings: already confirmed, not ready (`missing` lists what is left), or the price changed (`total_price`) |
| `422` | invalid input: wrong format, return before pickup, unknown location id, or a location that is not a branch |
| `502` | the Sixt MCP reports an error or cannot be reached (`detail` gives the reason) |

In mock mode `/api/offers` always returns the same Munich offers, whichever id you pass.

## Using it from the frontend

The server allows requests from the Vite dev server (`http://localhost:5173`), so the frontend can
call it directly, no proxy needed:

```js
const API = 'http://localhost:8000'

async function spin(search) {
  const res = await fetch(`${API}/api/spin`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(search),   // { pickup_location_id, pickup_date, return_date, ... }
  })
  if (!res.ok) throw new Error(await errorMessage(res))
  return res.json()                 // { rarity, car, body, sprite, seed, offer_matrix_id, odds }
}

async function errorMessage(res) {
  const { detail } = await res.json()
  // Our own errors have a string `detail`. FastAPI's validation errors (422 for a malformed
  // request) have a list of objects, each with a `msg`.
  return typeof detail === 'string' ? detail : detail.map((d) => d.msg).join(', ')
}
```

- `spin.sprite` can go straight into `<img src={spin.sprite} />`. It is served by the Vite dev
  server from `apps/web/public/`, not by the backend.
- `car.image_url` is Sixt's own photo, hosted on sixt.com.
- Dates are `YYYY-MM-DD`, times `HH:MM`. Locations come from `/api/locations`: show the
  suggestions, let the user pick one and send its `location_id`.
- Without the backend running, calls fail with a network error. Mock mode (the default) needs no
  Sixt access.

## Logging

The server prints one line per event to the terminal it runs in (`LOG_LEVEL=DEBUG` for more,
`LOG_LEVEL=WARNING` for less). Logger names are `sixtskibidi.game`, `sixtskibidi.mcp` and
`sixtskibidi.booking`.

```
19:37:07 INFO sixtskibidi.game: slot seed=1634120239 search=BRANCH:11 2026-11-29..2026-12-02 pool=36 reels=[common:VW Arteon Shooting Brake | common:Mazda CX-80 | common:VW Tiguan Allspace] won=True prize='VW Arteon Shooting Brake'
19:37:08 INFO sixtskibidi.mcp: MCP GetOffers ok in 640 ms
19:37:20 WARNING sixtskibidi.booking: confirm BLOCKED (ALLOW_REAL_BOOKING is not set) booking=3adc2b62-...
```

- **Every spin and slot round is logged once, when it is drawn.** Use this to see what the page really
  got: reloading a response in the browser's network tab sends the request again and draws a new round.
  With the `seed` from the line you can replay a round (`ALLOW_SPIN_SEED=1`).
- **MCP calls** are logged with tool name and duration only, never their arguments (the driver step
  carries email, phone and date of birth). Nothing personal and no key is ever logged.
- **Booking:** drafts, confirmations and, loudly, anything around a real confirmation
  (`confirm BLOCKED`, `sending ConfirmBooking`, `REAL RESERVATION CREATED number=...`).

## Structure

```
backend/
  app/
    main.py            app, CORS, error handling (McpError -> 502, InvalidLocation -> 422)
    config.py          settings from environment variables
    schemas.py         API models (the contract with the frontend): Car, Location, ...
    cache.py           TTLCache (in-memory cache whose entries expire after a while)
    logging_setup.py   sets up the `sixtskibidi` logger (LOG_LEVEL)
    api/               endpoints (health, locations, offers)
    services/          business logic: one interface each, with a mock and an MCP variant
    mcp/
      client.py        McpClient: calls MCP tools via `tools/call`
      deps.py          shared client and caches
  tests/               pytest; tests/fixtures/ holds real MCP responses
```

### How switching between mock and real works

Each endpoint gets its service through `Depends(...)` (e.g. `get_offer_service` in
`app/api/offers.py`). There, `USE_MOCK_MCP` decides whether the mock or the MCP variant is used.
Both have the same method, so the rest of the app does not notice the difference.
A new endpoint follows the same pattern: interface, mock backed by a fixture, MCP service, tests.

### Caches

- Location suggestions: 1 hour (key: lower-cased search text and purpose)
- `location_selection_id`: 10 minutes (how long it is really valid is unknown)
- Offers are **not** cached, the server lets them expire quickly.

The cache lives in the memory of one process. If several processes ever had to share it,
`cache.py` is the place for Redis.

## The Sixt MCP in short

- Call tools with JSON-RPC `tools/call`, with the tool in `params.name` and its parameters in
  `params.arguments`. The payload is in `result.structuredContent`. Do **not** send the tool name
  as the RPC `method` (error: `JSON RPC not handled: "SuggestLocations" unsupported`).
- Booking order: SuggestLocations, SelectLocation, GetOffers, CreateBooking, GetMileagePlans,
  ConfigureMileagePlan, GetProtectionPackages, ConfigureAddOns, GetAddOns, ConfigureAddOns,
  ConfigureDriver, GetBookingSummary, ConfirmBooking.
- Only the part up to GetOffers is implemented. **Nothing gets booked**: `CreateBooking` and
  everything after it is not wired up yet.
- Offers and drafts expire quickly (a draft after about 60 minutes).

## Not built yet

The real booking service (CreateBooking to ConfirmBooking against the Sixt MCP), "My Garage"
(look up and cancel a reservation: GetBooking, CancelBooking), respin currency (the balance lives in
the frontend for now) and discount. An image cache for AI images is probably not needed: the
frontend ships its own rarity sprites.
