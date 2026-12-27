"""Separate places to eat, regional dishes and vegetarian menu evidence."""
import csv
import re
from pathlib import Path

from langchain_core.documents import Document

DINING = Path(__file__).with_name("dining.csv")
QUESTIONS = {
    "Dining": "Where can I eat? Restaurants, cafés and dining options.",
    "Cuisine": "What local food, dishes and traditional cuisine should I try?",
    "Vegetarian": "Which cafes serve vegetarian food? Where can I eat veg meals?",
}


def food_chunks():
    with DINING.open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            place = row["place"]
            veg = f"{row['venue']} ({row['area']}) — ask for {row['vegetarian']}."
            if row["cafe"]:
                yield Document(id=f"{place}/Cafe", page_content=QUESTIONS["Vegetarian"] + " " + row["cafe"],
                               metadata=dict(place=place, topic="Vegetarian", fact=row["cafe"],
                                             fields="Café & Apéro Bar Laub · listing", url=row["cafe_url"]))
            for topic, fact, label, url in (
                ("Cuisine", row["local"], row["source"], row["local_url"]),
                ("Vegetarian", veg, row["venue"] + " · menu or listing", row["veg_url"]),
            ):
                yield Document(id=f"{place}/{topic}", page_content=QUESTIONS[topic] + " " + fact,
                               metadata=dict(place=place, topic=topic, fact=fact, fields=label, url=url))


def dining_topic(question):
    q = question.casefold()
    if re.search(r"\b(vegan|allerg\w*|gluten|halal|kosher|open|hours|reserv\w*|book\w*|available|prices?|costs?|tonight|delivery|eggless|jain|dairy.free|nut.free|pure veg|strictly|only|closed|closing|menus?|availability|allergens?|now|tomorrow|today|ratings?|reviews?)\b", q):
        return None
    if re.search(r"\b(veg|vegetarians?|meat.less|meat.free|meatless|plant.based|without meat)\b", q):
        return "Vegetarian"
    if re.search(r"\b(dining|dine|restaurants?|caf[eé]s?|eateries|food options|food spots|places? (?:for|to)|where)\b", q):
        if re.search(r"\b(dining|dine|restaurants?|caf[eé]s?|eateries|food|eat|eating|breakfast|lunch|dinner|brunch|meals?)\b", q):
            return "Dining"
    if re.search(r"\b(cuisine|cusine|food|local eats|dish(?:es)?|eat|specialties|delicacies)\b", q):
        return "Cuisine"
    return None


def dining_options(place, include_pdf):
    """Keep venue recommendations separate from dish suggestions and live availability."""
    venues = []

    def add(label, fact, url):
        venues.append(dict(place=place, topic="Dining", fields=label, fact=fact,
                           url=url, fallback=True))

    if place == "Moraine Lake":
        add("Moraine Lake Lodge · Day visits",
            "Snowshoe Café — beside Moraine Lake Lodge. Day visitors can stop for coffee and baked goods during the visitor season.",
            "https://morainelake.com/day-visits/")
        add("Moraine Lake Lodge · Dining",
            "Walter Wilcox Dining Room — at Moraine Lake Lodge for lodge guests. Dinner requires a reservation.",
            "https://morainelake.com/dining/")
        if include_pdf:
            from pdf_corpus import READINGS, guide_path, pdf_chunks
            path = guide_path(place, READINGS[place])
            if path.is_file():
                try:
                    for doc in pdf_chunks(path):
                        meta = doc.metadata
                        if (meta["page"] == 97 and "Lake Louise Station Restaurant" in meta["fact"]
                                and "Bow River" in meta["fact"]):
                            venues.append(dict(meta, fallback=True, venue_summary=(
                                "Lake Louise Station Restaurant — a separate stop across the Bow River from Lake Louise village, in a historic railway station.")))
                            break
                except Exception:
                    import logging
                    logging.exception("Optional restaurant reading unavailable")
    with DINING.open(encoding="utf8", newline="") as f:
        row = next((r for r in csv.DictReader(f) if r["place"] == place), None)
    if row:
        add(row["venue"] + " · menu or listing", f"{row['venue']} — {row['area']}.", row["veg_url"])
        if row["cafe"]:
            add("Café & Apéro Bar Laub · listing", row["cafe"], row["cafe_url"])
    return venues
