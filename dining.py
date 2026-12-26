"""Separate regional dishes from vegetarian menu evidence."""
import csv
import re
from pathlib import Path

from langchain_core.documents import Document

DINING = Path(__file__).with_name("dining.csv")
QUESTIONS = {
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
    if re.search(r"\b(vegan|allerg\w*|gluten|halal|kosher|open|hours|reserv\w*|book\w*|available|prices?|costs?|tonight|delivery|eggless|jain|dairy.free|nut.free|pure veg|strictly|only)\b", q):
        return None
    if re.search(r"\b(veg|vegetarians?|meat.less|meat.free|meatless|plant.based|without meat|caf[eé]s?)\b", q):
        return "Vegetarian"
    if re.search(r"\b(cuisine|cusine|food|local eats|dish(?:es)?|eat|dining|specialties|delicacies)\b", q):
        return "Cuisine"
    return None
