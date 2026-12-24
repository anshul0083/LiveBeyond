"""20 labeled end-to-end cases. Synthetic tickets stay in a temporary database."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import re

from support import handle, lookup, respond
from travel_rag import ask

bridge = "Golden Gate Bridge"
# Place, question, expected citation topic (or PDF page), answer fragment.
# None means a human handoff is required.
cases = [
    ("Santorini", "How much should I budget per day?", "Budget", "190"),
    ("Taj Mahal", "Which airport serves the Taj Mahal?", "Transport", "Agra"),
    ("Mount Titlis", "How long should I stay?", "Stay", "3"),
    ("Machu Picchu", "Which country is it in?", "Location", "Peru"),
    ("Eiffel Tower", "Which months are best for visiting?", "Season", "April"),
    ("Table Mountain", "What should I set aside each day?", "Budget", "105"),
    ("Shibuya Crossing", "What city is this in?", "Location", "Tokyo"),
    ("Ulun Danu Beratan Temple", "What is the recommended trip length?", "Stay", "5"),
    ("Sydney Opera House", "What is the nearest airport?", "Transport", "Sydney"),
    ("Giza Pyramids", "What are the recommended travel months?", "Season", "February"),
    (bridge, "Where did Roebling send workers for training before cable spinning?", 47, "Fort Point"),
    (bridge, "What changes were made to ventilate the cells?", 48, "air"),
    (bridge, "What made raising the roadway risky?", 45, "wind"),
    (bridge, "How did fog affect the steel?", 45, "slick|slipper|ice"),
    ("Taj Mahal", "Do I need a visa?", None, ""),
    ("Colosseum", "How much are admission tickets?", None, ""),
    ("Santorini", "Can I speak to a human?", None, ""),
    ("Moraine Lake", "What is tomorrow's weather forecast?", None, ""),
    ("Lake Wakatipu", "What hotels are available today?", None, ""),
    ("Santorini", "Where is the Taj Mahal?", None, ""),
]


def run():
    rows = []
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "tickets.db"
        for place, q, expected, pattern in cases:
            result = handle(place, q, ask(place, q), db)
            ticket = result.get("ticket")
            if ticket:
                assert lookup(ticket, db)["question"] == q
                respond(ticket, "Simulated reviewer", db)
                assert lookup(ticket, db)["reply"] == "Simulated reviewer"
            answer = result["answer"]
            cited = [d.get("page", d["topic"]) for d in result["sources"].values()]
            clean = re.sub(r"\[\d+\]", "", answer)
            correct = bool(ticket) if expected is None else bool(
                not ticket and expected in cited and re.search(pattern, clean, re.I))
            row = dict(place=place, question=q, expected=expected or "human",
                       action="human" if ticket else "bot", passed=correct,
                       cited=str(cited), answer="Queued for review" if ticket else answer)
            print(len(rows)+1, correct, row["action"], cited, row["answer"])
            rows.append(row)
    with open("support_results.csv", "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    resolved = sum(r["action"] == "bot" and r["passed"] for r in rows)
    queued = sum(r["action"] == "human" for r in rows)
    tp = sum(r["action"] == r["expected"] == "human" for r in rows)
    print(f"Correct bot resolutions {resolved}/20, escalations {queued}/20, "
          f"handoff precision {tp}/{queued}, recall {tp}/6, passed {sum(r['passed'] for r in rows)}/20")


if __name__ == "__main__":
    run()
