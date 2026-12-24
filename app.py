"""Run with: streamlit run app.py"""
import base64
import calendar
from urllib.parse import urlsplit
from html import escape
from pathlib import Path

from routes import airport_data, flight_hours
import pandas as pd
import plotly.express as px
import streamlit as st

from chat_panel import render_chat
from lodging import stays
from safety import render_safety

PAGE_TITLE = "LiveBeyond — An AI-Powered Travel Intelligence Assistant"
st.set_page_config(page_title=PAGE_TITLE, page_icon="🌐", layout="wide")
places = pd.read_csv(Path(__file__).with_name("destinations.csv"))
places["months"] = places.best_months.str.split(r"\s*,\s*")
months = set(places.months.explode())
ceiling = int(places.daily_budget_usd.max())
state = st.session_state
state.setdefault("selected", None)


@st.cache_data
def photo_background(url):
    """Keep the gallery usable if the browser cannot reach Unsplash."""
    photo_id = Path(urlsplit(url).path).name
    backup = Path(__file__).parent / "photos" / f"{photo_id}.jpg"
    safe_url = url.replace('"', '%22').replace('<', '%3C')
    background = f'url("{safe_url}")'
    if backup.is_file():
        encoded = base64.b64encode(backup.read_bytes()).decode("ascii")
        background += f', url("data:image/jpeg;base64,{encoded}")'
    return background


@st.cache_resource
def airport_directory():
    airports = airport_data()
    labels = {}
    for code, airport in sorted(airports.items()):
        location = ", ".join(dict.fromkeys(
            airport[key] for key in ("city", "subd", "country") if airport[key]
        ))
        labels[code] = f"{code} · {location} — {airport['name']}"
    return airports, labels


airports, airport_labels = airport_directory()


def select_place(index):
    state.selected = index
    state.scroll_to_details = index is not None


def reset_place():
    state.pop("place", None)
    select_place(None)


def reset_filters():
    for key in ("region", "month", "budget"):
        state.pop(key, None)
    reset_place()


st.html("""
<style>
.stMainBlockContainer {max-width:1380px;padding:3.6rem 4% 3rem}
[data-testid="stSidebar"] {background:#f2f6f5}
[data-testid="stSidebar"] [data-baseweb="select"]>div {background:white;border:1px solid #dce5e2}
.brand {display:flex;align-items:center;gap:10px;font:bold 30px Georgia;color:#075d57}
.guide {color:#10746b;font:italic 18px/1.4 Georgia,serif}
.stMain h1 {font:bold clamp(28px,3.2vw,44px)/1.15 Georgia,serif;letter-spacing:-.6px;color:#163934;padding:0;text-wrap:balance}
.chat-intro {display:flex;align-items:center;gap:16px;padding:18px 22px;margin-top:14px;
  background:linear-gradient(105deg,#edf8f4,#e1f2ef);border:1px solid #c7e4dd;
  border-radius:16px;color:#27534f;font:15px/1.5 system-ui,sans-serif}
.chat-intro .chat-symbol {flex:none;width:46px;height:46px;display:grid;place-items:center;
  border-radius:50%;background:#09685f;position:relative}
.chat-symbol::before {content:"•••";font:bold 12px/16px Arial;letter-spacing:1px;
  color:white;border:1.6px solid white;border-radius:6px;text-align:center;width:23px}
.chat-symbol::after {content:"";position:absolute;left:32%;top:calc(50% + 7px);
  background:#09685f;width:5px;height:5px;border-left:2px solid white;
  transform:skewY(-38deg);border-bottom:2px solid white}
.chat-intro .chat-heading {display:block;font:bold 21px/1.25 Georgia,serif;
  color:#123e39;margin-bottom:4px}
@media(max-width:640px){.chat-intro {padding:14px;gap:12px;align-items:flex-start;font-size:14px}
  .chat-intro .chat-symbol {width:38px;height:38px}
  .chat-intro .chat-heading {font-size:18px}}
.safety-info {display:flex;align-items:center;gap:22px;padding:18px 20px;
  background:#fffaf4;color:#293e3b;border:1px solid #ecdbca;border-radius:14px;font:14px/1.5 system-ui,sans-serif}
.safety-info strong {display:block;font-size:15px;margin-bottom:3px}
.safety-call {flex:0 0 30%;border-right:1px solid #e8d9cb;padding-right:16px}
.safety-call a {display:block;width:fit-content;color:#9b3526!important;font:bold 28px/1.35 system-ui;
  text-decoration:underline;text-underline-offset:4px;text-decoration-thickness:1px}
.safety-call span {display:block;margin-top:5px;font-size:13px}
.safety-links {display:flex;flex-wrap:wrap;gap:5px 16px;margin-top:8px}
.safety-links a {color:#09675c!important;font-size:13px}
@media(max-width:650px){.safety-info{display:block;padding:15px}
  .safety-call{border:0;border-bottom:1px solid #e8d9cb;padding:0 0 12px;margin-bottom:12px}}
.st-key-hotel_pick {background:white;color:#163934;border:1px solid #c7e4dd;border-radius:14px}
.st-key-details {background:#edf8f5;border:1px solid #99cec3;scroll-margin-top:60px}
[class*="st-key-card_"] {background:white;border:1px solid #dde6e4;border-radius:15px;
  box-shadow:0 3px 12px #123b420a;padding:0!important;overflow:hidden}
[class*="st-key-photo_"] button {aspect-ratio:1.7;height:auto;border:none;border-radius:0;
  background-position:center;background-size:cover;transition:filter .2s}
[class*="st-key-photo_"] button:hover {filter:brightness(.9)}
[class*="st-key-photo_"] button p {position:absolute;clip-path:inset(50%)}
.caption {padding:0 16px;color:#163934;font:bold clamp(17px,1.55vw,22px) Georgia;line-height:1.2}
.country {display:flex;align-items:center;gap:5px;font:14px sans-serif;color:#536e69;margin-top:7px}
[class*="st-key-open_"] {padding:0 16px 16px}
[class*="st-key-open_"] button,.st-key-close button {background:#09685f;color:white;border:0;min-height:42px}
[class*="st-key-open_"] button p {font-weight:600}
[class*="st-key-open_"] button:hover,.st-key-close button:hover {background:#064b46;color:white}
@media(prefers-color-scheme:dark){[data-testid="stSidebar"],.st-key-hotel_pick,.st-key-details,.stMain h1,
[data-testid="stSidebar"] [data-baseweb="select"]>div {background:inherit;color:inherit}
.brand,.guide {color:#48ac9f}}
</style>
""")
with st.sidebar:
    st.html('<div class="brand">◈ LiveBeyond</div>')
    st.divider()
    codes = list(airport_labels)
    origin = st.selectbox("Departure airport", codes, index=codes.index("PHX"),
                          format_func=airport_labels.get, key="origin")
    st.caption("Search by city, airport name or three-letter code.")
    arrivals = places.nearest_airport.str.extract(r"\(([A-Z]{3})\)$", expand=False)
    places["flight_hours"] = arrivals.map(lambda code: flight_hours(origin, code))
    st.subheader("Filters")
    region = st.selectbox("Continent", ["All continents", *sorted(places.continent.unique())],
                          key="region", on_change=reset_place)
    eligible = places
    destination = None
    if region != "All continents":
        eligible = places[places.continent == region]
        place = st.selectbox("Place", ["All places", *sorted(eligible.place_name.unique())],
                             key="place", on_change=select_place, args=(None,))
        if place != "All places":
            eligible = eligible[eligible.place_name == place]
            destination = eligible.iloc[0]
    month = st.selectbox("Best Month to Visit", ["Any month"] +
                         [m for m in calendar.month_name if m in months], key="month")
    budget = st.slider("Max daily budget (USD)", 0, ceiling, ceiling, format="$%d", key="budget")
    st.button("Reset filters", icon=":material/restart_alt:", on_click=reset_filters, width="stretch")

if month != "Any month":
    eligible = eligible[eligible.months.map(lambda names: month in names).astype(bool)]
results = eligible[eligible.daily_budget_usd <= budget]
if state.selected not in eligible.index:
    select_place(None)

st.title(PAGE_TITLE)
st.html('<div class="guide">Life is bigger than your routine.</div>')
if state.selected is None and destination is None and not results.empty:
    st.html("""
    <aside class="chat-intro" aria-label="Travel chatbot">
      <span class="chat-symbol" aria-hidden="true"></span>
      <div><strong class="chat-heading">Chat with your travel assistant</strong>
        Choose <strong>View Details &amp; Chat</strong> on any destination to ask about
        family stays, romantic getaways, trip costs or how to get there.</div>
    </aside>
    """)
if state.selected is not None and state.selected not in results.index:
    selected = eligible.loc[state.selected]
    st.info(f"**{selected.place_name}** has an estimated minimum budget of "
            f"**${selected.daily_budget_usd} per day** per traveler.")
    st.button("Clear selection", on_click=select_place, args=(None,))
group = plan = None
if state.selected in results.index or (destination is not None and not results.empty):
    row = places.loc[state.selected] if state.selected is not None else destination
    with st.container(key="details", border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            heading = st.container(gap=None)
            close = st.container(width="content")
        heading.subheader(row.place_name)
        heading.caption(f":material/location_on: {row.city_or_region}, {row.country}")
        if state.selected is not None:
            close.button("Close Details", key="close", on_click=select_place, args=(None,))
        else:
            close.button("All places", on_click=reset_place)
        render_safety(row.place_name)
        options = stays(row.place_name)
        controls, lodging = st.columns([1, 1], gap="medium")
        with controls:
            group = st.radio("Traveling as", ["Family", "Couple"], horizontal=True, key="party_type")
            with st.container(horizontal=True, gap="small"):
                count, duration = st.container(), st.container()
            people = count.number_input("Travelers", 1, 30, 4 if group == "Family" else 2,
                                        key=f"people_{group}")
            days = duration.number_input("Trip days", 1, 90, int(row.ideal_trip_days),
                                         key=f"days_{row.name}")
            daily = int(row.daily_budget_usd)
            plan = (people, days, daily)
            st.metric("Estimated group budget", f"${daily * people * days:,} USD")
            st.caption(f"${daily} × {people} travelers × {days} days. Same allowance for children and adults. "
                       "Excludes airfare. Hotel rates may differ.")
        with lodging:
            with st.container(border=True, key="hotel_pick"):
                st.html(f'<div class="guide">{"FAMILY STAY" if group == "Family" else "COUPLES’ RETREAT"}</div>')
                if group in options:
                    hotel = options[group]
                    st.subheader(hotel["hotel"])
                    st.caption(hotel["area"])
                    st.write(hotel["reason"])
                    st.link_button("View property details", hotel["url"], icon=":material/open_in_new:")
                    st.caption("Check rates and room capacity for your dates.")
                else:
                    st.write("No lodging recommendation yet.")
        with st.expander("Map, seasons and travel directions"):
            left, right = st.columns([3, 2])
            with left:
                st.markdown("**Best time to visit**")
                st.write(", ".join(row.months))
                st.write(row.season_notes)
                st.markdown("**How to get there**")
                st.write(row.nearest_airport)
                st.write(row.how_to_get_there)
                arrival = arrivals.at[row.name]
                if origin != arrival:
                    st.caption(f"{origin} to {arrival} · {row.flight_hours:g} hr estimated from distance. "
                               "Excludes connections and layovers. Nonstop service may be unavailable.")
            with right:
                st.map(places.loc[[row.name], ["latitude", "longitude"]],
                       zoom=10, height=290, color="#087369")
    if state.pop("scroll_to_details", False):
        st.html("""<script>requestAnimationFrame(() =>
        document.querySelector('.st-key-details')?.scrollIntoView({block:'start'}))</script>""",
                unsafe_allow_javascript=True)

if plan is None:
    if state.selected is not None or destination is not None:
        render_safety(places.at[state.selected, "place_name"] if state.selected is not None else destination.place_name)
    st.caption(f"Showing {len(results)} of {len(places)} destinations")
area = f"in {region}" if region != "All continents" else "across all continents"
if destination is not None and results.empty:
    if eligible.empty:
        st.info(f"**{place}** isn't recommended in {month}. "
                f"Recommended months: {', '.join(destination.months)}.")
    elif state.selected is None:
        st.info(f"**{place}** has an estimated minimum budget of "
                f"**${destination.daily_budget_usd} per day** per traveler.")
elif eligible.empty:
    st.info(f"No destinations {area} list {month} as a recommended month. Try another month.")
elif results.empty:
    cheapest = eligible.loc[eligible.daily_budget_usd.idxmin()]
    if state.selected is None or eligible.at[state.selected, "daily_budget_usd"] > cheapest.daily_budget_usd:
        when = f" in {month}" if month != "Any month" else ""
        st.info(f"Estimated budgets {area}{when} start at **${cheapest.daily_budget_usd} "
                f"per day** per traveler for **{cheapest.place_name}**.")

if state.selected is not None:
    render_chat(places.at[state.selected, "place_name"], origin, group, plan,
                photo_background(places.at[state.selected, "image_url"]))
elif destination is not None:
    render_chat(destination.place_name, origin, group, plan, photo_background(destination.image_url))

for offset in range(0, len(results) if destination is None else 0, 3):
    for column, (i, row) in zip(st.columns(3), results.iloc[offset:offset + 3].iterrows()):
        with column, st.container(key=f"card_{i}", gap="small"):
            # A native button keeps the whole photo keyboard-accessible.
            background = photo_background(row.image_url)
            st.html(f'<style>.st-key-photo_{i} button {{background-image:{background}}}</style>')
            st.button(f"View {row.place_name}", key=f"photo_{i}", width="stretch",
                      on_click=select_place, args=(i,))
            st.html(f"""<div class="caption">{escape(row.place_name)}
            <div class="country">◎ {escape(row.country)}</div></div>""")
            st.button("View Details & Chat", icon=":material/chat_bubble_outline:",
                      key=f"open_{i}", width="stretch",
                      on_click=select_place, args=(i,))

if not results.empty:
    st.divider()
    st.header("Compare Filtered Destinations")
    st.caption(f"Estimated direct flight times from {origin} exclude connections and layovers. Larger bubbles indicate longer stays.")
    labels = {
        "place_name": "Destination", "continent": "Continent",
        "daily_budget_usd": "Daily budget (USD)", "flight_hours": f"Estimated hours from {origin}",
        "ideal_trip_days": "Ideal stay (days)",
    }
    colors = dict(zip(sorted(places.continent.unique()),
                      ["#087c72", "#c96932", "#5574bb", "#9971ba", "#b58926", "#bd5169"]))
    bar_col, scatter_col = st.columns(2)
    with bar_col:
        st.subheader("Daily budget by destination")
        bars = px.bar(results, x="daily_budget_usd", y="place_name", color="continent",
                      orientation="h", labels=labels, color_discrete_map=colors,
                      text="daily_budget_usd", height=500)
        bars.update_traces(texttemplate="$%{text}", textposition="outside", cliponaxis=False)
        bars.update_yaxes(title=None, categoryorder="total ascending", automargin=True)
        bars.update_xaxes(tickprefix="$", range=[0, results.daily_budget_usd.max() * 1.28])
        bars.update_layout(legend=dict(orientation="h", title=None, y=-0.18),
                           margin=dict(t=15, l=0, r=10, b=0))
        st.plotly_chart(bars, width="stretch")

    with scatter_col:
        st.subheader("Flight time vs. daily budget")
        bubbles = px.scatter(results, x="flight_hours", y="daily_budget_usd",
                             size="ideal_trip_days", text="place_name", labels=labels,
                             hover_name="place_name", size_max=28, height=500,
                             color_discrete_sequence=["#087c72"])
        # Keep labels toward the center when the range changes with the filters.
        midpoint = (results.flight_hours.min() + results.flight_hours.max()) / 2
        positions = ["middle right" if hours <= midpoint else "middle left"
                     for hours in results.flight_hours]
        bubbles.update_traces(textposition=positions, textfont_size=11, cliponaxis=False)
        bubbles.update_yaxes(tickprefix="$")
        bubbles.update_layout(margin=dict(t=30, l=0, r=20, b=15))
        st.plotly_chart(bubbles, width="stretch")
