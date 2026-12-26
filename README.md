# LiveBeyond — An AI-Powered Travel Intelligence Assistant

Life is bigger than your routine.

LiveBeyond is a Streamlit travel guide for comparing 15 destinations across six continents by season, budget and estimated flight time.

## Cloud edition
This isolated branch defaults to MiniLM + BM25, topic rules, a spelling retry and cited excerpts. It runs without Qwen, llama.cpp or API keys. The full local assistant remains on main. The cloud checkout does not share the local app’s support database, downloads or vector cache.

The first chat fetches the tokenizer, CPU encoder and selected guide over HTTPS. SHA-256 checks reject changed editions before indexing. The app caches files under .models and retries missing downloads after five minutes. With no encoder it uses limited direct topic matching. Missing PDFs leave structured sources available. The gallery works independently.

## Run locally

Clone this repository or download and extract the ZIP. Open a terminal in the folder containing `app.py`. The app was tested with Python 3.13.

On macOS or Linux, create and activate a virtual environment.

    python3 -m venv .venv
    source .venv/bin/activate

On Windows PowerShell, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1`.

Install the dependencies and start Streamlit.

    python -m pip install -r requirements.txt
    python -m streamlit run app.py --server.port 8503 --server.address localhost

Open the local URL printed by Streamlit, usually http://localhost:8503.

To warm the cache for all destinations, run `python cloud_assets.py`. The optional full model path requires a separate installation of llama-cpp-python and huggingface-hub followed by `python download_models.py`. Leave this disabled on small hosts.

### Hosting checklist

Use branch `cloud-deployment`, entry point `app.py` and Python 3.13. Test external downloads and cold starts on the target host before announcing a link. For a persistent review queue, supply a dedicated PostgreSQL connection URL as the environment variable `LIVEBEYOND_DATABASE_URL` (or a top-level Streamlit secret) with TLS enabled. The operator CLI needs the same variable and access to the livebeyond_tickets table. Do not commit credentials. Verify ticket creation, reply and retrieval across a restart. Without a configured database, the demo uses .support/cloud.sqlite3 and a hosted restart can lose tickets. No one is automatically notified. Define retention and review staffing before public use.

## Explore destinations

Choose a continent to reveal the Place dropdown. Keep All places to compare destinations or pick one to narrow the gallery and both charts. Changing continents clears the place selection. Travel month and maximum daily cost still apply. Click a photo or View Details & Chat to see the map and travel notes. Reset filters restores all 15 destinations.

Use the charts below the gallery to compare daily costs, flight times and trip lengths. Search for a departure airport by city, airport name or IATA code. Phoenix (PHX) is the default. Details and charts use great-circle distance to the airport listed for each destination, divided by 850 km/h plus 30 minutes for takeoff and landing. The same airport gives zero hours. These estimates exclude connections and layovers and do not indicate service availability. Airport coordinates come from airportsdata. The original avg_flight_hours column is unused. Budgets are approximate USD per traveler per day. The gallery uses Unsplash URLs with local backup photos. Map tiles require internet access.

## Ask about a destination

Select a continent and place, or open **View Details & Chat**. Use **Overview** to adjust the group size and trip length. Ask a question there to continue in **AI Assistant**, or open **Stays** and **Map & Safety**. The **Emergency** shortcut remains available on all four tabs. **Explore destinations** returns to the gallery. Ask “Which months are recommended?” or “How much should I budget per day?” Expand Sources to compare the answer with the named fields in destinations.csv. Each place keeps up to ten exchanges in the current browser session. Clear chat removes that place’s history.

The LangChain pipeline in travel_rag.py splits each CSV row into five topic documents, caches vectors locally, filters by place and retrieves up to three facts. The CSV is a small planning guide. It cannot verify live prices, visas or opening hours. Citations point to guide fields and do not independently validate their accuracy.

### How the assistant interprets follow-ups

Select Taj Mahal, ask “What draws so many visitors here?” and expand **Search details**. For a rewritten search you can inspect the topic, method and destination-specific query. The original wording remains in the chat. Citations come from the retrieved records.

The local MiniLM encoder in `intent.py` compares an eligible question with example sentences grouped by intent. A semantic rewrite requires cosine similarity of at least 0.56 and a lead of at least 0.06 over the next intent. These are heuristic thresholds. The selected intent supplies a question template, and the selected destination fills in the subject. The vector search uses that question and BM25 retains the original keywords too.

Explicit landmark rules can resolve ambiguous wording. Otherwise uncertain matches fall back to the existing retrieval logic. Safety, human requests, route calculations and unsupported live questions keep their own handling. The assistant uses `landmarks.csv` for sourced history and significance records. It does not resolve arbitrary references to people or objects from earlier answers.

### Spelling, shorthand and clarification

For a vague question like “How much?” the assistant asks what cost you mean. Try replying “daily” or “total”. Short hotel follow-ups can reuse the previous question.

After a miss, the lightweight retry normalizes shorthand and common transpositions. An optional installed Qwen model can instead rewrite with up to two recent questions. No paid API is involved. The retry adds local processing time. Expand **Search details** to compare the original and accepted rewrite and see the elapsed time.

The app checks for changes to details such as numbers, airport codes and dietary preferences before searching again. The answer still needs guide evidence. If refinement fails, the original result goes through the usual support workflow. These checks are heuristic and can miss a change in meaning. A confident but incorrect first answer will bypass the retry.

## Run checks

The committed evaluation CSVs were produced on main with Qwen. Re-run the scripts to measure this edition. The answer checks with `--generate` evaluate cited excerpts in the default configuration.

    python evaluate_rag.py
    python evaluate_rag.py --generate
    python test_chat.py
    python test_intent.py
    python test_landmarks.py
    python test_dining.py
    python evaluate_guides.py --generate
    python evaluate_support.py
    python test_refinement.py
    python evaluate_refinement.py

The last command runs 100 scripted questions with refinement disabled and enabled, saving [before](refinement_before.csv) and [after](refinement_after.csv) results. Both runs use the same guide and routing vocabulary and temporary ticket databases. The check scores the expected handoff or clarification, or a cited answer with the expected topic and text fragment. It cannot measure user satisfaction or verify every claim. Latency includes model startup on first use.

The first command checks retrieval, the second adds model answers and refusals, and the third exercises the Streamlit interface. See [the learning guide](output/pdf/LiveBeyond-RAG-Guide.pdf) for design decisions, limitations and examples.

## Week 2 lab

See the [source directory](output/pdf/LiveBeyond-Sources.pdf) for each place’s reading, selected pages, example question and dining links. The original learning guide describes the first bridge pilot. The expanded library has 16 PDFs for 15 places. Travel boards, tourism businesses and independent authors cover different topics. Some guides are regional or older editions. Use the publisher links to check details before travelling.

Use `python cloud_assets.py` to populate every reading in advance. Third-party PDFs stay in .models/guides and are excluded from the ZIP. The 15 additions are listed in guide_sources.json with checksums. If an edition changes, review its pagination and contents before updating the manifest. PyMuPDF extracts selected pages in text order. The Bali tour uses sorted extraction and stops before the schedule. Each page is split into windows of up to 120 MiniLM tokens with 24 overlapping tokens. Page boundaries preserve citations. The index builds on the first question. The original bridge reading uses pypdf.

In **AI Assistant**, open **More** and select **Local food** or **Vegetarian cafés** to search the destination’s separate dining.csv records. This separates local specialities that may contain meat from vegetarian suggestions. The topic filter, MiniLM and BM25 select the records. The chat shows the saved wording with source links to avoid inventing ingredients. Some entries use customer reports. These are suggestions for mixed menus as well as vegetarian businesses. The app cannot check availability or guarantee dietary suitability.

The downloader also fetches the [Wright Center teaching guide](https://www.goldengate.org/assets/1/6/the-golden-gate-bridge-the-wright-center-for-science-education.pdf) for local study. The index uses PDF pages 42 and 45–48. In North America → Golden Gate Bridge, open **AI Assistant** and then **Readings** and compare the same question with Include PDF readings off and on. Try “Where did Roebling send workers for training before cable spinning?” Expand Search details to inspect cosine, BM25 and final scores. The CSV-only trial may create a local review ticket.

To change a reading, review and update its URL, page selection and digest in guide_sources.json. Keep source permissions in mind. Scans require OCR first. This demo recomputes lexical scores within the selected place and is intended for small corpora.

### Local human review

Unanswered questions automatically create local SQLite tickets under .support/ by default. No email or notifications are sent. The operator on this computer runs these commands in the project environment.

    python support.py list
    python support.py reply TICKET_ID

Replace TICKET_ID with the actual ID and type the answer at the prompt. Travelers can check their ticket in the same destination's chat. Keep the ID private. Clearing chat does not delete tickets. This local prototype has no account authentication, retention policy or production help desk integration.

### Resolution benchmark

Run `python evaluate_support.py` for 20 labeled queries, with synthetic handoffs isolated in a temporary database. See [results](support_results.csv). Passing requires the expected source and an answer fragment for a bot resolution, or a working ticket for a handoff. This is a regression test, not a human satisfaction survey.

## Airport directions in chat

Ask “How do I get there?” to use the sidebar departure airport, or “How do I get there from JFK?” to override it for one question. A single “via” is interpreted as the departure point. If a city matches multiple airports, the chat prefers the selected airport when it matches and otherwise asks for an IATA code. Travel estimates use the same formula as the charts. Use the flight search link to check actual connections and availability. Run `python test_routes.py` for offline route checks.

## Plan a group trip

Choose Family or Couple in the details panel. The planner multiplies the guide’s daily allowance by travelers and days, using the same per-person allowance for children and adults. It excludes flights and does not check room prices or capacity. The 30 suggestions in lodging.csv each link to a property or travel reference. Use Compare hotels to see both suggestions for a place. Hotel recommendations are curated lookups, separate from the vector index. Live inventory and bookings are outside this guide.

    python test_lodging.py

## Safety and emergency contacts

Each destination has a local-dial emergency police number, a precaution and two reference links in safety.csv. Shared emergency lines are labeled with instructions to request police. The Safety shortcut uses a direct lookup without model generation or ticketing. These records are static. Check both official links before changing or publishing the data and run `python test_safety.py`. Never call emergency lines for testing.
