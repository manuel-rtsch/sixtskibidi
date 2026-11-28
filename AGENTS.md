# AGENTS.md — Sixt HackaTUM 2026 (customer MCP)

This project works against the **Sixt Rent Booking Customer Service** MCP server.
Read this before driving the MCP.

## The MCP endpoint

- **URL:** `https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp`
- **Transport:** streamable HTTP (SPDY). Use `POST` with:
  - `Content-Type: application/json`
  - `Accept: application/json, text/event-stream`
- **Auth:** none required. State is "user not logged in" — every session starts empty.
- **Server:** `Sixt Rent Booking Customer Service` v1.0.0, protocol `2025-06-18`.
  (A plain `GET` to the URL returns `404`; that's normal — connect with `POST` + `initialize`.)
- **Rate notes:** offers expire quickly; a draft booking expires ~60 min after `GetOffers`.

## Registering the MCP with pi

Pi is NOT configured for this MCP yet (I've only called it with `curl`). To attach it
to *this project*, create `.pi/mcp.json` (project-scope; read only after project trust is granted):

```json
{
  "mcpServers": {
    "sixt-customer": {
      "url": "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp",
      "description": "Sixt car rental customer booking: search locations, get offers, create and confirm bookings.",
      "exposure": "codemode"
    }
  }
}
```

Then, inside a pi session: `/reload`, or run `pi mcp list` to verify. Tools become
available as `mcp__sixt-customer__<ToolName>` (spaces/odd chars become `_`).

### Attaching MCP servers to projects — options

MCP servers can be attached more than one way:

| Scope | File / command | When to use |
|---|---|---|
| **User-wide** (default) | `~/.pi/agent/mcp.json` or `pi mcp add --url …` | Personal, cross-project servers |
| **Project** | `<project>/.pi/mcp.json` or `pi mcp add -l/--local …` | Servers a project requires; only read after project trust |
| **Override** | Project `.pi/mcp.json` entry with only `enabled`/`exposure`/`toolExposure` | Disable/tweak a user-level server for one project without redeclaring it |
| **OAuth** | `url` + `pi mcp login <server>` | Auth-required remote servers; tokens in `~/.pi/agent/mcp-auth.json` |

So yes — the same MCP can be declared once at user level and enabled/disabled per
project, or declared per-project where the project needs it. For this repo use the
project `.pi/mcp.json` above.

## Tool inventory (14 tools)

Search & booking flow:

1. `SuggestLocations` — free-text search (Stuttgart, Frankfurt, airport, branch…).
   Returns location ids like `BRANCH:<id>` with `next_step: SelectLocation`.
2. `SelectLocation` — pick pickup and return. `location_purpose`: `1`=pickup, `2`=return.
   Returns a `location_selection_id`.
3. `GetOffers` — takes 2 `location_selection_id`s + pickup/return date (ISO `YYYY-MM-DD`)
   + optional times. Returns a matrix of offers with `offer_id` + `offer_matrix_id`.
4. `CreateBooking` — from `offer_matrix_id` + `offer_id` → `booking_id`.
   (Optional `currency`, `language`; keep the currency from GetOffers.)

Configure (each returns ids the next step needs):

5. `GetMileagePlans` → `ConfigureMileagePlan` (`plan_number`)
6. `GetProtectionPackages` → `ConfigureAddOns` (protection package)
7. `GetAddOns` → `ConfigureAddOns` (extras: GPS, child seat, second driver…)
8. `ConfigureDriver` — **required** before the summary; needs driver name, email, phone, birthdate, etc.

Finalize:

9. `GetBookingSummary` → show vehicle, pickup/return, mileage, protection, extras, `total_price`.
10. `ConfirmBooking` — `booking_id` + `confirmed: true`; create the reservation.
    Pass the summary's `total_price` as `agreed_total_price`.

Existing reservations:

11. `GetBooking` — look up by `reservation_id` (devs pass it; ask user for reservation number + driver's last name + email).
12. `CancelBooking` — `reservation_id` + `confirmed`; cancellation is **final** — show cost, get explicit `yes` first.

(Other 2: the `ConfigureAddOns`/`SelectLocation`/`SuggestLocations`/`GetOffers` filters already listed above.)

## Asset generation rule

Image generation is expensive. Never regenerate existing assets unless the user explicitly asks for those assets to be regenerated. When adding or changing assets, generate only the specifically requested new assets; do not run an all-assets generation command by default.

### No rectangular borders on assets

Assets must never show a rectangular border, box, or opaque background around the object.
Every icon/sprite/card PNG must have a real alpha channel: pixels outside the object's own
silhouette (including the rounded corners of cards) are fully transparent. Check the four
corners of every new or regenerated asset (`alpha == 0`), and remove any dark/white/checkerboard
backdrop (flood-fill from the border) before using it in the UI. Full-bleed art (e.g. the
spin header) is the only exception.

## Rules I must follow

- **Never invent ids.** Every tool result names the next step and returns the ids it
  needs (`offer_matrix_id`, `offer_id`, `location_selection_id`, `booking_id`, …).
- **Let the user choose** when several locations/offers match.
- **Show summary + price + terms before ConfirmBooking**; confirm only on an explicit
  `yes`; pass `agreed_total_price`.
- **Pay on arrival.** Nothing is charged in the conversation; the customer pays at pickup.
- **On expiry** (offer/draft booking expired), restart from `GetOffers`.
- One-way rentals (e.g. Stuttgart → Frankfurt) are supported; pickup and return
  locations can differ.

## Quick raw smoke test (no pi config needed)

```bash
curl -sS -X POST "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

Handshake:

```bash
curl -sS -X POST "…/customer/mcp" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"pi","version":"1.0"}}}'
```