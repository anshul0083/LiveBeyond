"""Check source selection, destination isolation and unsupported menu requests."""
import csv
from dining import DINING
from travel_rag import ask, destination_names

with DINING.open(encoding="utf8") as f:
    rows = list(csv.DictReader(f))
assert {r["place"] for r in rows} == destination_names()
for row in rows:
    place = row["place"]
    for question, topic, key, url in [
        ("What local food should I try?", "Cuisine", "local", "local_url"),
        ("Which cafés serve vegetarian food?", "Vegetarian", "venue", "veg_url"),
        ("Any veg options?", "Vegetarian", "vegetarian", "veg_url"),
    ]:
        result = ask(place, question)
        docs = list(result["sources"].values())
        assert result["mode"] == "Destination guide" and row[key] in result["answer"], (place, result)
        assert all(d["place"] == place and d["topic"] == topic for d in docs)
        assert row[url] in {d["url"] for d in docs}
        if topic == "Vegetarian" and row["cafe"]:
            assert row["cafe_url"] in {d["url"] for d in docs}
for q in ["Is the vegetarian cafe open today?", "Any vegan restaurants?", "Can I book a vegetarian cafe?", "Vegetarian cafés in Santorini?", "Can I ask a human about food?"]:
    assert not ask("Taj Mahal", q)["sources"], q
print(f"{len(rows)*3} cited dining answers and 5 unsupported requests passed")


for row in rows:
    for q in ("dining options?", "Where can I eat?", "Recommend restaurants", "Places for lunch?"):
        result = ask(row["place"], q, include_pdf=False)
        assert row["venue"] in result["answer"] and row["area"] in result["answer"]
        assert all(d["topic"] == "Dining" and d["place"] == row["place"] and d["url"]
                   for d in result["sources"].values())
result = ask("Moraine Lake", "dining options?", previous="Which trails are worthe exploring?")
assert "bison burger" not in result["answer"]
assert all(x in result["answer"] for x in ("Snowshoe Café", "lodge guests", "Lake Louise Station Restaurant", "Banff town"))
assert result["sources"]["3"]["page"] == 97
assert "Lake Louise Station" not in ask("Moraine Lake", "dining options?", include_pdf=False)["answer"]
for q in ("Where can I eat tonight?", "Restaurants open now?", "Dining options in Santorini?",
          "Can I book a restaurant?", "I need a human for dining options"):
    assert not ask("Moraine Lake", q, refine=False)["sources"], q
assert "Wild Flour" in ask("Moraine Lake", "vegetarian dining options?")["answer"]
assert "bison burger" in ask("Moraine Lake", "What should I eat?")["answer"]
print("Venue, location, citation and intent checks passed")
