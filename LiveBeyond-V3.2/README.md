# LiveBeyond V3.2 | Local submission preview

The real task is to propose a priced itinerary for a traveler, recover from missing inventory and stop for a decision. The system never reserves or pays. This is a local preview for the own-use-case, Python and LangGraph track.

## Free preview

Practice is the default. To see actual offers choose Live prices via SerpApi under Search mode and press Plan with AI. The server reads SERPAPI_KEY from the environment or local Streamlit secrets. Remote tracing stays off.

Before each uncached search, the server checks the free SerpApi Account API. Only an active Free Plan with a zero monthly price qualifies. The app stops at 200 requests per provider billing cycle or 50 remaining searches, whichever comes first. The local .free-usage.sqlite counter reserves attempts before dispatch, so a failed request can count locally even if SerpApi does not count it. The counter uses the renewal date reported by SerpApi. Other clients using this account are outside the app's control. Cache lifetimes vary by service as described below.

If the free plan or available quota cannot be confirmed, the planner switches to labeled practice prices. No ticketing, payment or plan upgrades occur. The legacy standalone search endpoint is disabled.

## Run on this Mac

From the LiveBeyond-V3.2 folder, run `sh start-api.sh` and `sh start-web.sh` in separate terminals. Open http://127.0.0.1:3200. Both services bind to loopback. The API listens on 8112.

Keep the adjacent LiveBeyond-V3 and LiveBeyond-V3.1 folders. V3 provides the Python environment, planner, guide, data, local Qwen2.5 1.5B GGUF and optional private settings. Symlinks to V3.1 provide .tools and node_modules. This folder alone is not a portable deployment. Never publish secrets, model caches or dependency directories. Hosted Langfuse export is disabled.

## A two-minute demo

1. Choose Taj Mahal, PHX to AGR, five days, Couple. Select round trip, Morning, a minimum guest score of 4 and a rental car with pickup at 17:00. Enter USD 1,100 for the group and USD 50 for meals, activities and transfers.
2. Select Practice a failed flight search and allow New Delhi. Press Plan with AI. Inspect the proposed alternative airport, estimated transfer distance, recommended services and daily itinerary. Expand Agent activity for the recovery and budget checks.
3. Keep the morning departure or accept the afternoon alternative to save USD 110 for two. Select Change selections, then use Change on each item and lock the highest priced sample option. The planner checks the remaining choices without new searches. Approval pauses when the total exceeds the budget. Unlock items to optimize again.
4. Approve the practice plan. Check the final itinerary, download it or save it in My trips on this browser. Practice approvals release no booking links.
5. Edit the trip and choose Already booked for flights and hotels and clear the rental checkbox for a destination guide. Leave Search mode on Practice for a quota-free demo.

## Five agents sharing one local model

The main proposal uses five LangGraph roles. Each role has a separate instruction, scoped state and a grammar restricted to permitted actions. They share a single local Qwen instance per Python process and serialize inference while independent searches run concurrently. Only requested specialists run. A forced handoff skips inference.

1. The Supervisor chooses the next eligible specialist or destination guide.
2. The Flight Agent prioritizes price or stops, pairs return legs and can retry once using an authorized nearby airport.
3. The Hotel Agent uses the arrival window to compare price or guest score, respecting the requested minimum.
4. The Rental Agent uses the arrival window and party size to compare cost or capacity.
5. The Critic chooses an advisory audit of the optimized proposal. The server independently enforces mandatory checks on every proposal and edit.

LangGraph dispatches ready tasks together. Guide lookup can overlap the flight branch, including a nearby retry. Once that group finishes, hotel and rental searches use the same arrival snapshot. Without a flight request, both can start with the guide. Weather runs alongside the graph when requested. A missing flight leaves subsequent quotes provisional and blocks approval. The merge step combines branch results in stable service order before optimization and review. Every live branch uses the same deadline, duplicate protection, and search allowance.

Specialists propose initial picks. The optimizer compares the full inventory and can override those picks for a better overall fit. Initial selections break ties. Date comparisons use fixed routing without more model calls. Weather and guide lookups remain tools. Agent activity records the original decisions, followed by edits and the current validation outcome.

- **Budget.** optimize.py checks combinations of the returned shortlists against timing rules and the group budget including any user allowance. Low cost favors cheaper offers. Convenience favors fewer stops then better hotel ratings. Best value adds a ranking penalty of 8% per connection and 4% per hotel rating point below five. These weights never change quoted prices. Missing services keep a plan incomplete. Meals, activities and transfers are unpriced unless the traveler supplies an allowance.
- **State.** The graph carries trip details, quote evidence, completed actions, unresolved services and an event list. Each proposal has a random draft identifier. POST /revise locks a returned option or unlocks it with a null index. Changes invalidate the previous identifier and preserve the original expiry. Only a passing proposal can be approved. The server stores the exact snapshot for at most ten minutes of approval validity. Restarts invalidate tickets. Approved snapshots can be saved locally.
- **Recovery.** With permission the agent can try one configured alternative within 250 km of the destination. A failed hotel search falls back to an unpriced guide suggestion. A feasible rental change is proposed when needed. Missing services, failed checks and excess budget block approval.
- **Limits.** A 20-second orchestration timeout, six provider calls per run, duplicate-request protection and a graph recursion cap limit work. Waiting for review is separate. An already running local inference may finish after timeout. Only one proposal runs at a time.
- **Handoff.** POST /agent returns a proposal. POST /decision consumes a ticket and approval flag. The server rechecks the snapshot and expiry. Only an approved live proposal returns provider search links. The traveler confirms final terms and pays externally. No booking tool is available to the model.
- **Observability.** Agent activity shows tool outcomes and elapsed time. Langfuse spans include agent.propose, agent.supervisor, tool steps and agent.handoff if enabled. The displayed history records actions and outcomes only.

## Verification

Run `sh py32 -m unittest -v test_agent test_cache32 test_roles` for the regression cases and `node preview-test.cjs` with both services running for desktop and mobile browser checks. Both use simulated inventory. The live-adapter test substitutes provider responses at the HTTP boundary.

The separate, explicitly metered verify_live.py check was already run once. It consumed three searches for PHX to SFO and returned five hotel options but no complete round trip. Approval was blocked. The exact flight failure was not isolated. Do not rerun without a new quota decision. A full live success and verification against the remaining assignment pages are still outstanding.

## Preferences and optional recommendations

Departure windows use local outbound time. Morning starts at 05:00, afternoon at 12:00, evening at 17:00 and late night at 22:00. Hotel ratings are minimum guest review scores out of five. Already booked skips that search and cost. Unavailable preferences require manual confirmation. A matching plan above budget remains blocked until revised.

The planner shows at most one compatible alternative from the current shortlist. It can bring the trip within budget, save at least 10% on a service, remove connections, save two hours outbound using provider durations, or improve the guest score for up to 5% more. Accepting locks that choice and triggers fresh checks. Keeping the current selection dismisses the tip for this revision. No new provider searches are made by either action.

## Date flexibility

Exact dates are the default. Select ±1, ±3 or ±7 days before Plan with AI. The planner checks future start dates in order of distance, later then earlier. Each comparison uses the original trip length, traveler preferences, airport and group allowance. The recommendation requires complete offers, a lower total within budget and a passing review. Practice mode uses a simulated discount that peaks two days later.

All live comparisons share six provider calls and a 20-second deadline with the original plan. A round trip with a hotel can use three requests per date. Adding a car can leave too little quota to check any alternative. The review shows actual coverage. Manually revising an item removes the previous date comparison. Using recommended dates replaces the draft, rechecks it and requires a separate approval.

## Weather

When Include free weather forecast is checked the preview can make one separate Open-Meteo forecast request using only destination coordinates and weather parameters. It runs alongside travel searches within the planning deadline. The itinerary shows local daily lows and highs in Celsius and maximum precipitation probability when available. Date switches reuse matching forecast days. Saved trips retain the original retrieval date. Plans without the weather option, distant trips and unavailable forecasts use seasonal notes. The public endpoint is for this noncommercial preview. See https://open-meteo.com/en/terms before commercial use.

## Airline preferences and simulated flight bookings

Expand Preferred airlines to pick one or more carriers. Any airline clears the restriction. All practice routes, flight numbers, schedules and prices are fictional. A choice outside the preferred set requires explicit confirmation. The planner compares date alternatives against the same preferences. Manual flight selections take precedence.

Approving a checked practice plan with a flight creates one local DEMO reference for the selected outbound and optional return. The reference appears in the payment preview, saved itinerary and text download. It has no value for travel. No airline, ticketing or payment service is contacted. Declining or skipping flights creates no reference.

## Two-level cache

V3.2 checks an in-process LRU of 40 entries before using the Upstash HTTPS REST API. Only a miss requires a provider call. SerpApi misses still require a free account check and local quota reservation. Flights expire after 10 minutes, hotels after 15, rental results and airport lookups after 30 and weather after 60. Local destination metadata refreshes at the UTC day boundary or on restart. Approval windows remain at most ten minutes. No traveler profiles or payment data enter Redis.

Optional Redis support uses requirements-cache.txt installed into .cache-deps. The server reads ~/.config/livebeyond-v32/redis.json with url, token and secret (a Fernet key). Keep this private and outside source control. Redis receives opaque keyed identifiers and encrypted, filtered results. Use the same secret to share entries between trusted instances. Unconfigured instances use local memory only. After a connection failure the app skips remote reads and writes for 60 seconds. The temporary starter database must be claimed within 72 hours to keep it. Do not add a payment method.

GET /api/cache-metrics on port 3200 shows per-process counters. Avoided reads include weather, and do not measure actual bill savings. The automated tests mock remote requests.

## Phase 1 saved trips

The local Apple Silicon preview already has PostgreSQL installed. On another compatible Mac with the adjacent dependencies above, run `sh setup-trips.sh` once before starting the API. The API starts the local PostgreSQL server on a private Unix socket under .pg-data. To stop it after stopping the API, use `.pg-local/node_modules/@embedded-postgres/darwin-arm64/native/bin/pg_ctl -D "$PWD/.pg-data" stop`. Keep the data directory private and out of Git. An optional server environment variable LIVEBEYOND_DATABASE_URL selects an existing PostgreSQL connection instead. Changing databases does not migrate trips.

1. Select Practice with sample offers. Include a flight or a hotel and skip the other service.
2. Finalize, then choose Save to My trips. Save within 30 minutes of approval and before restarting the API.
3. From My trips, open the saved trip. Under Complete this trip, choose an additional service and review it. Existing simulated bookings stay fixed and count toward the budget. Dates, currency and destination remain fixed. Review conflicting times or budget warnings before continuing.
4. Finalize, then select Save changes to trip. The server writes the new simulated booking and updates the itinerary in one transaction. Stale edits cannot replace a newer saved version. Open Edit trip to choose **Flights, hotels & rental cars** or **Update trip details**. Both keep the trip ID and require fresh approval and saving. Live estimates require an explicit refresh. Unchanged simulated bookings retain their references.

The private lb_private schema contains trips and bookings. A random browser credential in local storage scopes access to saved records. Use the same browser profile and URL. Clearing browser storage loses access. This local preview has no account recovery or cross-device login. Legacy browser-only snapshots remain readable. Live estimates and older browser snapshots do not support incremental simulation. No external reservations, payment data or real booking confirmations are stored.

Run `sh py32 -m unittest test_journeys` against the local database and `node journey-test.cjs` with both preview services running to test both booking orders. These tests use simulated prices.
