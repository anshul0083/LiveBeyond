"""Curated stays shared by the planner and destination chat."""
import csv
import re
from pathlib import Path

LODGING = Path(__file__).with_name("lodging.csv")


GROUP = "Friends / group"


STAY_OPTIONS = ("Couple", "Solo", "Family", GROUP)
FIXED_TRAVELERS = {"Solo": 1, "Couple": 2}


def stay_error(party, people):
    if party not in STAY_OPTIONS:
        return 'Choose a stay preference.'
    fixed = FIXED_TRAVELERS.get(party)
    if fixed is not None and people != fixed:
        return f'{party} requires exactly {traveler_count(fixed)}. Change your stay preference or traveler count.'
    if fixed is None and people < 2:
        return f'{party} requires at least 2 travelers. Increase the count or select Solo.'
    if people > 12:
        return 'Choose up to 12 travelers.'
    return None


def traveler_count(people):
    return f"{people} traveler" if people == 1 else f"{people} travelers"


def stays(place):
    with LODGING.open(encoding="utf-8", newline="") as f:
        options = {row["group"]: row for row in csv.DictReader(f) if row["place"] == place}
    # Reuse sourced properties without assuming a room type or published solo rate.
    if "Couple" in options:
        options.setdefault("Solo", dict(options["Couple"], group="Solo",
            reason="Ask the property for a single-occupancy rate and check the total for one guest."))
    if "Family" in options:
        options.setdefault(GROUP, dict(options["Family"], group=GROUP,
            reason="Check room capacity, bed arrangements and the total for your whole group."))
    return options


def lodging_intent(question, group=None):
    q = question.lower()
    if re.search(r"\b(availability|available|vacancies|book|reserve|rates?|costs?|prices?|how much|nightly|cheapest|tonight|today|tomorrow)\b", q):
        return []
    if not re.search(r"\b(hotels?|lodging|accommodations?|resorts?|stays|(?:family|couple|romantic|solo|group) stay|where .*stay|where to sleep|place[s]? to stay|stay (?:with|for)|stay options)\b", q):
        return None
    family = re.search(r"\b(families|family|kids?|children|child|toddler|parents)\b", q)
    couple = re.search(r"\b(couples?|romantic|honeymoon|partner|spouse|husband|wife|anniversary)\b", q)
    if re.search(r"\b(solo|alone|myself|on my own|one (?:person|guest|travell?er))\b", q):
        return ["Solo"]
    if re.search(r"\b(friends?|group)\b", q) and not (family or couple):
        return [GROUP]
    if re.search(r"\b(compare|both)\b", q) or (family and couple):
        return ["Family", "Couple"]
    if family or couple:
        return ["Family" if family else "Couple"]
    return [group] if group else ["Family", "Couple"]


def lodging_reply(place, groups):
    options = stays(place)
    sources = {}
    lines = []
    for group in groups:
        if group not in options:
            continue
        row = options[group]
        ref = str(len(sources) + 1)
        fact = f"{row['hotel']} ({row['area']}). {row['reason']}"
        label = {"Family":"Families", "Couple":"Couples", "Solo":"Solo travelers", GROUP:"Friends and groups"}[group]
        lines.append(f"{label} — {fact} [{ref}]")
        sources[ref] = dict(place=place, topic="Lodging", fact=fact, fields=row["hotel"], url=row["url"])
    if not sources:
        return None
    return dict(answer="\n\n".join(lines) + "\n\nConfirm room capacity, rates and dates with the property.",
                sources=sources, retrieved=[], mode="Destination guide")
