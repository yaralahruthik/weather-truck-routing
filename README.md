# Weather-aware truck routing

This web app helps a truck driver choose the safest route for a trip. The driver enters an origin, a destination, a departure time and a load weight. The app then:

1. finds up to three truck routes
2. checks the forecast along each route for the time the truck will be there
3. rates the risk with fixed rules, and recommends a route with a reason
4. draws the weather around the routes on a map, with a slider for the 48 hours after departure

**Live app:** https://weather-truck-routing.iamyhr.workers.dev

To see every risk level without waiting for bad weather, open the app and choose **Denver to Chicago** under "Or try a simulated demo".

## How it decides

### Risk at a checkpoint

Each route gets a checkpoint every 10, 25 or 50 miles, plus one at the destination. The app uses the weather at the truck's estimated arrival time there.

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind (mph) | under 25 | 25 to under 35 | 35 to under 45 | 45 to under 55 | 55 or more |
| Rain (in/hr) | under 0.10 | 0.10 to under 0.25 | 0.25 to under 0.50 | 0.50 to 1.00 | over 1.00 |
| Snow (in/hr) | under 0.5 | 0.5 to under 1.0 | 1.0 to under 2.0 | 2.0 to 3.0 | over 3.0 |

The load can raise the wind's level:

- 45 to under 55 mph with more than 30,000 lb is No Travel
- 35 to under 45 mph with more than 40,000 lb is Severe

The worst of the three conditions sets the checkpoint's level.

### Recommendation

Each checkpoint's level covers the road halfway to its neighbours, so every mile counts once. Routes are then compared in this order:

1. fewest No Travel miles
2. fewest Severe miles
3. fewest High miles
4. lowest average risk, where Low is 0 and No Travel is 4, weighted by miles
5. shortest travel time

If every route has No Travel miles, the app recommends none. It shows the least bad route with a warning: the one with the lowest average risk, then the shortest time. The usual order is not used there, because a fraction of a No Travel mile could then hide hundreds of Severe miles. If any weather is missing, it makes no recommendation.

### How we read the brief

| The brief | What we did |
| --- | --- |
| The ranking does not mention No Travel | We rank it first. Otherwise a heavier load could turn Severe miles into No Travel miles and make a dangerous route look better. See [ADR 0001](docs/adr/0001-no-travel-miles-rank-first.md). |
| Limits such as "0.10–0.25, 0.25–0.50" overlap | A shared limit belongs to the higher level. Exactly 1.00 in/hr of rain and 3.0 in/hr of snow stay Severe, because the brief says ">" for No Travel. |
| "Wind" | Sustained wind. Gusts are shown but not scored. |
| "Load weight" | The cargo only. For routing we add 35,000 lb for the empty truck. |
| "3 route options" | Up to three. Near copies (over 70% the same road) and long detours (over 1.4 times the fastest) are dropped, and the app says so if fewer remain. |
| "0–48 hour forecast" | Hours after departure. Checkpoints on longer trips still use their real arrival time. |

Other assumptions: the truck's top speed is 65 mph, and it drives without rest breaks. Both are stated in the app. [GLOSSARY.md](GLOSSARY.md) defines every term.

## How it is built

```
Browser: React, TanStack Router, Query and Form, MapLibre
   |
   |  one address, so no CORS
   v
Cloudflare Worker
   |-- the built web app
   |-- /api: Django and Django Ninja on Python
          |-- TomTom: truck routes (never stored)
          |-- Open-Meteo: hourly forecast (cached for an hour)
          |-- Geoapify: address search (cached)
```

Both apps are grouped by feature: one folder per part of the product, holding its rules, its endpoints or components, and what they need.

| Path | What is there |
| --- | --- |
| `apps/api/src/truck_routing/features` | `risk`, `routes` (TomTom), `weather` (Open-Meteo), `places` (Geoapify), `recommendation`, `simulation`, `corridor` and `trips` |
| `apps/api/src/truck_routing/platform` | What every feature shares: Django settings, caching, rate limits, errors |
| `apps/api/src/truck_routing/api.py` | Joins the features' endpoints into one API |
| `apps/api/src/entry.py` | The only file that knows about Cloudflare |
| `apps/web/src/features` | `trip-page` (puts the screen together), `trip-form`, `trip-plan`, `recommendation`, `map`, `heatmap`, `timeline`, `simulation` and `risk` |
| `apps/web/src/shared`, `apps/web/src/components/ui` | Helpers and shadcn/ui components that several features use |
| `fixtures/risk-cases.json` | Cases that both copies of the risk rules must pass |
| `docs/adr` | Decisions and their reasons |

The rules (`domain.py` in each feature) are plain Python with no framework. [AGENTS.md](AGENTS.md) has the layout and naming rules.

**Types come from one place.** Django Ninja describes the API in `apps/api/openapi.json`. Orval turns that file into the React Query hooks in `apps/web/src/api/generated`. Run `pnpm codegen` after changing the API.

**The heatmap is drawn in the browser.** The API sends the weather at up to 120 places for 49 hours. The browser then:

1. works out once, in a web worker, how much each place counts towards each pixel (natural neighbour interpolation)
2. blends the two nearest hours while the slider moves
3. blends the weather between places
4. applies the risk rules last, so it never averages risk levels

Colours mix only right next to a limit, so that edges look smooth.

## Run it

You need Node 22.19 or later, pnpm 11 and [uv](https://docs.astral.sh/uv/).

```sh
pnpm install
(cd apps/api && uv sync)
```

For live trips, create `apps/api/.dev.vars`. Simulated demos work without real keys, but the file must exist with a signing key:

```
CORRIDOR_SIGNING_KEY=any-long-random-text
TOMTOM_API_KEY=your-key
GEOAPIFY_API_KEY=your-key
```

Then build the web app once, because the Worker expects it, and start both parts:

```sh
pnpm build
pnpm dev
```

## Check it

| Command | What it does |
| --- | --- |
| `pnpm test` | Unit and API tests. None of them uses the network. |
| `pnpm build && pnpm test:browser` | The main flow in Chromium, Firefox, WebKit and a phone-sized Chromium, with made-up API answers. Run `pnpm --filter @truck-routing/web exec playwright install` once first. |
| `pnpm lint`, `pnpm format:check`, `pnpm typecheck` | oxlint, oxfmt and TypeScript for the web; Ruff and mypy for Python |

The GitHub workflow runs the same checks, and fails if `openapi.json` or the generated hooks are out of date.

## Deploy it

```sh
pnpm build
cd apps/api
uv run pywrangler deploy
```

A new Cloudflare account needs the Workers Paid plan, its own KV namespace id in `wrangler.jsonc`, and the three secrets above, set with `uv run pywrangler secret put NAME`.

## Simulated weather

Four scenarios show what real weather may not: calm, crosswind, heavy snow and closed. They work with two demo trips on real highways, taken from public-domain US Census data, and with any live route.

Simulation never starts by itself. A banner that cannot be dismissed marks it, and it is part of the link. Demo routes ignore one-way roads and truck restrictions, so they are not for navigation.

## Known limits

- **The last gap is shorter.** Checkpoints are exactly 10, 25 or 50 miles apart, as the brief says, so the rest of the road is left for the last gap. Routes of different lengths therefore have slightly different groups of miles, which can decide a close comparison.
- **The ranking is strict.** One mile of Severe weather outweighs hours of extra driving, because that is the brief's order. This does not apply when every route has No Travel miles.
- **The forecast is sampled.** Nearby checkpoints share a forecast, on a grid of 0.1 degrees (about 7 miles) that gets coarser on long trips. A storm smaller than the spacing can be missed.
- **Arrival times between TomTom's time marks are estimated** by distance. Marks can be many miles apart on long trips.
- **Trips** must stay in the 48 connected states, leave within 12 days and take at most 71 hours of driving.
- **Quotas are protected, not guaranteed.** Each visitor has a limit per minute, where an IPv6 /64 network counts as one visitor. Live weather also has a shared limit of about 550 places per minute and 8,000 per day, and the heatmap only accepts corridors that a plan issued. This does not stop someone who uses many networks: they could still use up the shared limits, or TomTom's monthly quota, which has no shared limit here. Cloudflare counts per location, and the daily count can lag by about a minute. The cache lags too, so a new trip's heatmap often asks again for places its checkpoints have just used. When live weather runs out, live trips show Unknown and simulated trips keep working.
- **Open-Meteo's free service is for non-commercial use.**

## Credits

Routes © TomTom. Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0). Address search powered by [Geoapify](https://www.geoapify.com/). Map by [OpenFreeMap](https://openfreemap.org/), © [OpenMapTiles](https://www.openmaptiles.org/), data from [OpenStreetMap](https://www.openstreetmap.org/copyright). Demo roads from the US Census Bureau.
