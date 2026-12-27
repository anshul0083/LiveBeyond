"""Destination tabs, trip plan and handoff from Overview to chat."""
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from lodging import stays
from safety import render_safety

HERE = Path(__file__).resolve().parent
TABS = ["Overview", "AI Assistant", "Stays", "Map & Safety"]


def ask_from_overview():
    st.session_state.pending_question = st.session_state.quick_question
    st.session_state.section = "AI Assistant"
    st.session_state.scroll_to_details = True


def show(row, origin, arrival, background, back):
    name = row.place_name
    state = st.session_state
    st.html(HERE / "details.css")
    with st.container(horizontal=True, vertical_alignment="center", key="nav"):
        st.button("Explore destinations", icon=":material/arrow_back:", key="back",
                  on_click=back, type="tertiary")
        st.html('<div class="wordmark">LiveBeyond</div>')
        with st.popover("Emergency", icon=":material/emergency:", key="emergency"):
            render_safety(name)
    compact = state.get("section") == "AI Assistant"
    st.html(f"""<style>.vista {{background-image:linear-gradient(85deg, #032c2bec, #082a2b66 56%, #092c3811),{background}}}</style>
        <header class="vista {'compact' if compact else ''}">
        <div class="eyebrow">{escape(row.city_or_region)} &nbsp; / &nbsp; {escape(row.country)}</div>
        <h1>{escape(name)}</h1></header>""")
    overview, assistant, lodging, directions = st.tabs(TABS, key="section", on_change="rerun")
    # Keep the planner mounted so switching tabs preserves its widget values.
    with overview:
        with st.container(key="plan_grid"):
            intro, planner = st.columns([1.1,1], gap="large")
            with intro:
                st.html('<div class="eyebrow">Destination guide</div>')
                facts = pd.read_csv(HERE / "landmarks.csv")
                item = facts[(facts.place == name) & (facts.topic == "Significance")].iloc[0]
                st.subheader(f"Discover {name}")
                st.write(item.fact)
                st.caption(f"[{item.source}]({item.url})")
                st.markdown("**Best time to visit**")
                st.write(", ".join(row.months))
                st.caption(row.season_notes)
            with planner, st.container(key="planner", border=True, gap="small"):
                st.html(f'<div class="eyebrow">Trip planner &nbsp; / &nbsp; From {escape(origin)}</div>')
                group = st.radio("Traveling as", ["Family","Couple"], horizontal=True, key="party_type")
                count, duration = st.columns(2)
                people = count.number_input("Travelers", 1, 30, 4 if group == "Family" else 2,
                                            key=f"people_{group}")
                days = duration.number_input("Trip days", 1, 90, int(row.ideal_trip_days),
                                             key=f"days_{row.name}")
                daily = int(row.daily_budget_usd)
                st.html(f'<div class="estimate">Estimated total <strong>${daily*people*days:,} USD</strong></div>')
                st.caption(f"${daily} per person per day, including children. Excludes flights. Hotel rates may vary.")
        with st.container(key="quick", gap="small"):
            st.html('<strong>✦ &nbsp; Ask LiveBeyond</strong>')
            st.chat_input(f"Ask about {name}…", key="quick_question", max_chars=400,
                          on_submit=ask_from_overview)
            st.caption("Unanswered questions may be saved for review. Avoid personal details.")
    with assistant:
        if assistant.open or state.get("pending_question"):
            import chat_panel
            chat_panel.render_chat(name, origin, group, (people, days, daily))
    with lodging:
        if lodging.open:
            st.subheader("Where to stay")
            st.caption("Check room capacity, rates and availability directly with each property.")
            options = stays(name)
            for column, party in zip(st.columns(2, gap="medium"), ["Family","Couple"]):
                with column, st.container(border=True):
                    st.html(f'<div class="eyebrow">For {"families" if party=="Family" else "couples"}</div>')
                    hotel = options.get(party)
                    if hotel:
                        st.subheader(hotel["hotel"])
                        st.caption(hotel["area"])
                        st.write(hotel["reason"])
                        st.link_button("View property", hotel["url"], icon=":material/open_in_new:")
                    else:
                        st.caption("No recommendation in this guide yet.")
    with directions:
        if directions.open:
            render_safety(name)
            left, right = st.columns(2, gap="large")
            with left:
                st.subheader("Getting there")
                st.write(row.nearest_airport)
                st.write(row.how_to_get_there)
                if origin != arrival:
                    st.caption(f"{origin} to {arrival} · {row.flight_hours:g} hr estimated from distance. "
                               "Excludes connections and layovers. Nonstop service may be unavailable.")
            with right:
                st.map(pd.DataFrame([dict(latitude=row.latitude, longitude=row.longitude)]),
                       zoom=10, height=280, color="#087369")
    if state.pop("scroll_to_details", False):
        st.html("""<script>requestAnimationFrame(() =>
            document.querySelector('.st-key-nav')?.scrollIntoView({block:'start'}))</script>""",
            unsafe_allow_javascript=True)
