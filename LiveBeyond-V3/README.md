# LiveBeyond V3 · Trip studio

Independent preview with a new Streamlit UI and LangGraph planner. The guide modules, local photos and destination data were adapted from [LiveBeyond](https://github.com/anshul0083/LiveBeyond). No original Git history, credentials or ticket database is required.

## Run

Use Python 3.13. From this repository run the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python download_models.py
.venv/bin/python pdf_corpus.py
.venv/bin/python -m streamlit run app.py --server.address localhost --server.port 8504
```

## Preview scope

The LangGraph supervisor validates inputs and runs destination, accommodation, transport and budget checks in parallel. The rule-based critic compares the draft with the guide and schedule templates, checks dietary sources and independently totals the selections. Only derived planning steps can retry, with two corrections per build. A persistent failure stops the update and preserves the previous plan.

Each live search runs a separate supervised graph phase on demand. The supervisor routes to one provider adapter and checks normalized quotes. A round trip can use two phases under one call guard. No repair can invoke a provider. In the local preview expand **Planner timings · this request** to inspect corrections and the latest search. Live selection checks cover quote expiry, group size, dates, flight direction, rental seats and destination-local timing conflicts where data exists. Manual quotes require traveler verification. Conflicts block confirmation until the traveler changes the selections or dates. Suggestions can include flexible days. The guide tab answers questions separately using the existing destination-scoped pipeline. Rebuilding a plan updates the origin used in chat.

Curated lodging, trip ideas and transfer instructions come from the project data. Provider links open external searches. Check all dates, occupants, quotes and availability on the provider's site. The app cannot make a reservation or handle payments. No weather, FX, shared support inbox or automated payment flow is connected. Avoid personal data in chat. The reference guard limits planner node entries. Provider search and review are described below.

## Tests and private report

```sh
.venv/bin/python test_critic.py
.venv/bin/python test_preview.py
.venv/bin/python -m unittest discover -s v3_eval
.venv/bin/python v3_eval/check_preferences.py
.venv/bin/python v3_eval/baseline.py
.venv/bin/python report.py
```

Read the generated .reports/report.md on the local filesystem. No admin report is exposed to public users. Guide checks require the matching guide assets. The 191-case dataset includes 80 workflow specifications, which are still pending integration. The earlier system's timing and support checks do not represent this preview.
The local edition uses MiniLM and optional Qwen 2.5 generation. Existing local assets can be reused without downloading again.


## One repository, two modes

Use app.py for both. With a local Qwen file the default is local. With no Qwen file the default is cloud. To preview the lightweight mode against the same source run:

    LIVEBEYOND_MODE=cloud .venv/bin/python -m streamlit run app.py --server.address localhost --server.port 8505

For a future Streamlit Community Cloud deployment use app.py and requirements.txt. The model directory is excluded from Git. The cloud mode uses verified guide downloads, MiniLM and cited excerpts without llama-cpp. No paid API keys are required. Run cloud_assets.py once for preloaded guide tests. The trip budget is optional and accepts nine currencies. Only USD is compared to the daily guide estimate until exchange rates are connected.

## Manual selections

After building the trip, use the provider search links and return to Your selections. Enter a name and total group price for each chosen service in the trip currency. Only these amounts are counted. Editing or rebuilding clears approval. Changing trip details other than budget clears quotes. The review step is local to the session and never transmits the entered details to providers. Reopening a search does not restore a provider cart. Review prices and complete any purchase directly with the provider. Run `.venv/bin/python test_choices.py` for the selection flow.


## Optional price search

Set SERPAPI_KEY in the server environment or .streamlit/secrets.toml (ignored by Git), then restart Streamlit. Use deployment secrets if hosting. Never put credentials in source or chat. Without a key only manual entry and provider search links are available.

Build a trip and choose a service under Compare travel options. Search and View round trips contact SerpApi on demand. Search inputs include dates, destination, currency and the service-specific airport, adult count or driver age. Google Hotels uses full-stay totals with travelers counted as adults. For Google Flights the trip start is the outbound departure date and the last day is the return departure. One way uses only the trip start date and one search. Hotel nights and rental dates remain independent. Search round trips automatically requests matching returns for the lowest initial estimate. Change outbound lets you compare another departure on the same dates. Select round trip saves both legs using the paired round-trip fare for one adult multiplied by party size. Return results share the outbound cache expiry. Rental dates default to the trip range and can be shortened to any interval of at least one day within it. Daily averages divide the full quote by the rental days. Skyscanner rentals use the same airport at 10 AM local time on both dates, with a driver age specified in the UI. Rental lookup may use two requests. No checkout tokens are followed.

Each click permits one search or up to two calls for round trips or rentals, no retries and a 20-second overall deadline. Individual reads allow five seconds except for rental inventory, which gets up to 18 seconds within that same deadline. The process allows 40 attempts per rolling hour across sessions. This resets at restart and is not a monthly spending cap. Results are reused within the session for ten minutes from retrieval. The provider may also cache searches. Expired selections must be replaced before review. Reconfirm inventory, terms and totals externally. No provider purchase or payment is made.

Run `.venv/bin/python test_live.py` for offline simulations. They do not verify a live provider account.


## Langfuse observability

Local preview keeps the last ten requests for the current Streamlit session in **Observability · recent requests**. Open this panel below the trip and guide tabs. A search phase, plan build, guide question and traveler confirmation each start their own trace. A round trip can generate two search traces. Cached results skip the provider graph. Local timings measure backend operations and exclude browser rendering.

Remote export is off by default. In the Langfuse project settings create a project API key pair and copy its regional host. Set the four variables below as environment variables or top-level entries in .streamlit/secrets.toml alongside any existing provider key. Keep the file private. Use the exact host shown in your project. Restart Streamlit after changing settings.

    LANGFUSE_ENABLED = true
    LANGFUSE_BASE_URL = "https://us.cloud.langfuse.com"
    LANGFUSE_PUBLIC_KEY = "pk-lf-REPLACE"
    LANGFUSE_SECRET_KEY = "sk-lf-REPLACE"

For EU projects use https://cloud.langfuse.com. Use HTTPS for remote servers. Set LANGFUSE_ENABLED to false and restart to disable export. The SDK sends spans asynchronously. The local trace ID confirms creation only. Verify delivery by looking up that ID in the Langfuse project after building a sample trip.

Trace data includes fixed operation names, outcomes, counts, timing and SDK runtime metadata. The app sends no prompts, generated text, provider payloads, dates, itinerary values or raw exception messages as span attributes. The local panel is hidden in cloud mode. The integration does not send scores or run an LLM judge.

Run .venv/bin/python test_observability.py for a memory-only SDK test.
