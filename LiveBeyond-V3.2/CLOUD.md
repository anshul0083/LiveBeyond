# LiveBeyond V3.2 on Streamlit Community Cloud

Deploy branch `streamlit-v3.2`, entry point `LiveBeyond-V3.2/streamlit_app.py`, Python 3.13. Use a separate subdomain. No secrets are required.

The Streamlit component bundles the React editor and local photos. The server dispatches allowed actions to FastAPI in process. LangGraph uses rule-based tool selection for this demo. Live pricing, Qwen inference, real bookings and payment are disabled. Practice trips are scoped by a random browser identifier and held temporarily in memory, up to 200 trips per process. Download an itinerary before a restart. The optional weather and destination guide features may fetch public data.

For a local preview install requirements.txt in a clean Python environment and run `streamlit run streamlit_app.py` from this directory. To rebuild the checked-in frontend run `npm ci`, `npm install --no-save esbuild@0.25.12`, then `node build-cloud.cjs`. The numbered photos match api.names in destination order.
