"""Curated stays shared by the planner and destination chat."""
import csv
import re
from pathlib import Path

LODGING = Path(__file__).with_name("lodging.csv")


def stays(place):
    with LODGING.open(encoding="utf-8", newline="") as f:
        return {row["group"]: row for row in csv.DictReader(f) if row["place"] == place}


def lodging_intent(question, group=None):
    q = question.lower()
    if re.search(r"\b(availability|available|vacancies|book|reserve|rates?|costs?|prices?|how much|nightly|cheapest|tonight|today|tomorrow)\b", q):
        return []
    if not re.search(r"\b(hotels?|lodging|accommodations?|resorts?|stays|(?:family|couple|romantic) stay|where .*stay|where to sleep|place[s]? to stay|stay (?:with|for)|stay options)\b", q):
        return None
    family = re.search(r"\b(families|family|kids?|children|child|toddler|parents)\b", q)
    couple = re.search(r"\b(couples?|romantic|honeymoon|partner|spouse|husband|wife|anniversary)\b", q)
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
        label = "Families" if group == "Family" else "Couples"
        lines.append(f"{label} — {fact} [{ref}]")
        sources[ref] = dict(topic="Lodging", fact=fact, fields=row["hotel"], url=row["url"])
    if not sources:
        return None
    return dict(answer="\n\n".join(lines) + "\n\nConfirm room capacity, rates and dates with the property.",
                sources=sources, retrieved=[], mode="Destination guide")
