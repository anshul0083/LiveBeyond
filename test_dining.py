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
