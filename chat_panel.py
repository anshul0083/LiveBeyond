"""Destination chat is local to one Streamlit session."""
from html import escape
from pathlib import Path
import re

import streamlit as st

from assistant_identity import introduction
from routes import airport_data
from pdf_corpus import READINGS, guide_path
import support
import cloud_assets


def ticket_lookup(ticket):
    try:
        return support.lookup(ticket)
    except support.DB_ERRORS:
        st.warning("Could not reach the support inbox. Please try again later.")
        return None


def answer_html(answer):
    # Escape generated text before styling only known labels and citation numbers.
    safe = re.sub(r"\[(\d+)\]", r'<span class="trip-ref">[\1]</span>', escape(answer))
    safe = re.sub(r"^(Families|Couples) — ", r"<strong>\1</strong> · ", safe, flags=re.M)
    return '<div class="trip-answer">' + safe + '</div>'


def render_chat(place, origin, group=None, plan=None):
    st.html(Path(__file__).with_name("chat.css"))
    with st.spinner("Preparing the destination guide…"):
        semantic = cloud_assets.encoder_ready()
        ready = cloud_assets.prepare_place(place) if semantic else ()
    if not semantic:
        st.warning("The search model is unavailable. Only basic guide topics are available.")
    elif len(ready) < len(list(cloud_assets.readings(place))):
        st.caption("Some PDF readings are unavailable. The saved guide is still searchable.")
    chats = st.session_state.setdefault("guide_chats", {})
    history = chats.setdefault(place, [])
    context = f"From {origin}"
    if plan:
        people, days, _ = plan
        context += f" · {people} traveler{'s' if people != 1 else ''} · {days} day{'s' if days != 1 else ''}"
    with st.container(key="trip_chat", gap=None):
        st.html(f'<div class="chat-lead"><div class="assistant-title">✦ Ask about {escape(place)}</div>'
                f'<small>{escape(context)}</small></div>')
        with st.container(key="chat_body", gap="small"):
            thread_slot = st.empty()
            suggestion = None
            with st.container(horizontal=True, gap="small", key="chat_prompts"):
                if st.button("Compare hotels", icon=":material/hotel:", key="compare_hotels"):
                    suggestion = "Compare both hotels"
                if plan and st.button("Trip budget", icon=":material/account_balance_wallet:", key="trip_budget"):
                    suggestion = "What is our trip budget?"
                if st.button("Getting there", icon=":material/flight:", key="get_there"):
                    suggestion = "How do I get there?"
                if st.button("When to visit", icon=":material/calendar_month:", key="chat_season"):
                    suggestion = "When should I visit?"
                with st.popover("More", icon=":material/more_horiz:"):
                    if st.button("Things to do", icon=":material/explore:", key="chat_activities"):
                        suggestion = "What to do here?"
                    if st.button("Local food", icon=":material/restaurant:", key="local_food"):
                        suggestion = "What local food should I try?"
                    if st.button("Vegetarian cafés", icon=":material/eco:", key="veg_cafe"):
                        suggestion = "Which cafés serve vegetarian food?"
                    if st.button("Safety", icon=":material/shield:", key="chat_safety"):
                        suggestion = "What should I avoid and how do I contact police?"
            question = st.chat_input("Ask a travel question…", key=f"ask_{place}", max_chars=400)
            include_pdf = bool(ready)
            with st.container(horizontal=True, vertical_alignment="center", key="chat_footer", gap="small"):
                st.html('<span class="trip-note">Answers use cited guide excerpts. Avoid personal details.</span>')
                with st.popover("Support", icon=":material/support_agent:"):
                    st.write("**Check a support ticket**")
                    if not support.REMOTE:
                        st.caption("Demo inbox on this server only. Tickets can disappear on redeploy.")
                    st.caption("Save your ticket ID before clearing chat.")
                    key = st.text_input("Ticket ID", key=f"ticket_{place}", max_chars=24)
                    if st.button("Check reply", key=f"check_{place}"):
                        item = ticket_lookup(key.strip())
                        if item and item["place"] == place:
                            st.text(item["reply"] or "Waiting for human review.")
                        else:
                            st.info("No matching ticket for this place.")
                if ready:
                    with st.popover("Readings", icon=":material/menu_book:"):
                        include_pdf = st.toggle("Include PDF readings", value=True, key=f"pdf_{place}")
                        entry = READINGS.get(place)
                        if entry and guide_path(place, entry) in ready:
                            st.markdown(f"[{entry['title']}]({entry['url']})")
                            st.caption("PDF pages " + ", ".join(map(str, entry["pages"])))
                            st.write(entry["question"])
                        if place == "Golden Gate Bridge":
                            st.caption("Try asking where Roebling sent workers for training before cable spinning.")
                if history or question or suggestion:
                    st.button("Clear chat", icon=":material/delete_outline:", key=f"clear_{place}",
                              on_click=history.clear)
            question = st.session_state.pop("pending_question", None) or suggestion or question
            if question and question.strip():
                with st.spinner("Checking the guide…"):
                    previous = history[-1][0] if history else ""
                    query = question.strip()
                    if history and (history[-1][1]["mode"] == "Clarification"
                                    and history[-1][1]["answer"].startswith("Which departure airport")
                                    and query.upper() in airport_data()):
                        query = f"How do I get there from {query.upper()}?"
                    # Streamlit can reload travel_rag while this panel stays imported.
                    # Resolve the current module on each turn instead of retaining an old ask.
                    import travel_rag
                    result = introduction(place, query) or travel_rag.ask(
                        place, query, previous, include_pdf, origin, group, plan,
                        history=[q for q, _ in history[-2:]],
                    )
                    support.handle(place, question.strip(), result)
                    result["include_pdf"] = include_pdf
                    history.append((question.strip(), result))
                    del history[:-10]
            if history:
                with thread_slot.container(height=360, border=False, autoscroll=True, key="chat_thread"):
                    for query, result in history:
                        with st.chat_message("user"):
                            st.text(query)
                        with st.chat_message("assistant"):
                            st.html(answer_html(result["answer"]))
                            if result.get("search_url"):
                                st.link_button("Check flights on Google Flights", result["search_url"])
                            if result["sources"]:
                                with st.expander("Sources", icon=":material/library_books:"):
                                    st.caption(result["mode"])
                                    for number, doc in result["sources"].items():
                                        st.write(f"[{number}] **{place} · {doc['topic']}**")
                                        st.text(doc["fact"])
                                        if doc["topic"] == "PDF":
                                            st.caption(doc["fields"])
                                            if doc["url"]:
                                                st.link_button("Open source page", f"{doc['url']}#page={doc['page']}")
                                        elif doc.get("url"):
                                            st.link_button(doc["fields"], doc["url"])
                                        elif doc["topic"] == "Flight estimate":
                                            st.caption(doc["fields"])
                                        else:
                                            st.caption(f"destinations.csv • {doc['fields']}")
                            if result["retrieved"] or result.get("refinement"):
                                with st.expander("Search details", icon=":material/manage_search:"):
                                    st.caption("CSV + available PDFs" if result["include_pdf"] else "CSV only")
                                    if trace := result.get("refinement"):
                                        st.caption(f"{trace.get('method', 'Local Qwen refinement')} · {trace['status']} · {trace['ms']} ms")
                                        st.text(f"Original — {trace['original']}")
                                        if trace.get("query"):
                                            st.text(f"Refined — {trace['query']}")
                                    first = next(iter(result["retrieved"]), {})
                                    if first.get("search_query"):
                                        method = first["intent_method"]
                                        similarity = first["intent_similarity"]
                                        if similarity is not None:
                                            method += f" · intent similarity {similarity:.3f}"
                                        st.caption(f"{first['topic']} · {method}")
                                        st.text(f"Search query — {first['search_query']}")
                                    for rank, doc in enumerate(result["retrieved"], 1):
                                        st.write(f"{rank}. {doc['fields']}")
                                        if doc.get("fallback"):
                                            st.caption("Direct topic match")
                                            continue
                                        st.caption(f"Cosine {doc['cosine']:.3f} • BM25 {doc['bm25']:.3f} • Combined {doc['score']:.3f}")
                                        st.text(doc["fact"])
                            if result.get("inbox_unavailable"):
                                st.warning("The support inbox is unavailable. No ticket was created.")
                            if "ticket" in result:
                                ticket = result["ticket"]
                                st.info(f"Saved for review. Ticket {ticket}")
                                item = ticket_lookup(ticket)
                                if item and item["reply"]:
                                    st.write("**Human reply**")
                                    st.text(item["reply"])
