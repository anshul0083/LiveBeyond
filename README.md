# LiveBeyond

Life is bigger than your routine.

LiveBeyond is a Streamlit travel guide for comparing 15 destinations across six continents by season, budget and estimated flight time.

## Run locally

Clone this repository or download and extract the ZIP. Open a terminal in the folder containing `app.py`. The app was tested with Python 3.13.

On macOS or Linux, create and activate a virtual environment.

    python3 -m venv .venv
    source .venv/bin/activate

On Windows PowerShell, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1`.

Install the dependencies and start Streamlit.

    python -m pip install -r requirements.txt
    python -m streamlit run app.py

Open the local URL printed by Streamlit, usually http://localhost:8501.

## Explore destinations

Choose a continent to reveal the Place dropdown. Keep All places to compare destinations or pick one to narrow the gallery and both charts. Changing continents clears the place selection. Travel month and maximum daily cost still apply. Click a photo or View Details to see the map and travel notes. Reset filters restores all 15 destinations.

Use the charts below the gallery to compare daily costs, flight times and trip lengths. Search for a departure airport by city, airport name or IATA code. Phoenix (PHX) is the default. Details and charts use great-circle distance to the airport listed for each destination, divided by 850 km/h plus 30 minutes for takeoff and landing. The same airport gives zero hours. These estimates exclude connections and layovers and do not indicate service availability. Airport coordinates come from airportsdata. The original avg_flight_hours column is unused. Budgets are approximate USD per traveler per day. The gallery uses Unsplash URLs with local backup photos. Map tiles require internet access.
