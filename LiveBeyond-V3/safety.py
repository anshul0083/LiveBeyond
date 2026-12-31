"""Reviewed emergency contacts. Keep these independent of model inference."""
import csv
from html import escape
from pathlib import Path
import re

import streamlit as st


def load_safety():
    with Path(__file__).with_name("safety.csv").open(encoding="utf-8", newline="") as f:
        return {item["place"]: item for item in csv.DictReader(f)}


SAFETY = load_safety()


def render_safety(place):
    info = SAFETY.get(place)
    if not info:
        st.warning("Local emergency information is unavailable for this destination.")
        return
    number = info["number"]
    st.html(f"""
    <aside class="safety-info" aria-label="Local safety and emergency police">
      <div class="safety-call">
        <strong>Emergency police</strong>
        <a href="tel:{number}" aria-label="Call {number} for police in {escape(info['country'])}">{number}</a>
        <span>Dial locally in {escape(info['country'])}{" and ask for police" if info['service']=="Ask for police" else ""}.</span>
      </div>
      <div class="safety-tips">
        <strong>What to avoid</strong>
        <div>{escape(info['advice'])}</div>
        <div class="safety-links">
          <a href="{escape(info['contact_source'])}" target="_blank" rel="noopener">Emergency numbers ↗</a>
          <a href="{escape(info['advice_source'])}" target="_blank" rel="noopener">Safety guidance ↗</a>
        </div>
      </div>
    </aside>""")


def safety_reply(place, question):
    if not re.search(r"\b(police|cops|emergenc(?:y|ies)|safety|safe|unsafe|danger(?:ous)?|precautions?|"
                     r"avoid|scams?|pickpockets?|robbed|mugged|in danger|being followed|under attack)\b", question, re.I):
        return None
    info = SAFETY.get(place)
    if not info:
        return dict(answer="No verified police number is available for this place. Seek local emergency help immediately.",
                    mode="Destination guide", retrieved=[], sources={})
    # Do not silently return a different country's number for a named destination.
    others = [row for name, row in SAFETY.items() if name != place and
              any(re.search(r"\b" + re.escape(label) + r"\b", question, re.I)
                  for label in (name, row["country"], row["area"].split(",")[0]))]
    if others:
        return dict(answer="This chat is for " + place + ". Select your current destination to see its "
                    "local police number. In immediate danger, seek local emergency help now.",
                    mode="Clarification", sources={}, retrieved=[])
    call = f"In {info['area']}, {info['country']}, dial {info['number']} locally for emergency police."
    if info["service"] == "Ask for police":
        call += " Ask the operator for police."
    return dict(answer=f"{call} [1] If you are in danger, call now. This chat cannot dispatch help.\n\n"
                f"{info['advice']} [2]", mode="Destination guide", retrieved=[],
                sources={str(i): dict(topic="Safety", fact=fact, fields=title, url=url)
                         for i, (title, fact, url) in enumerate([
                             ("Emergency contacts", call, info["contact_source"]),
                             ("Safety guidance", info["advice"], info["advice_source"])], 1)})
