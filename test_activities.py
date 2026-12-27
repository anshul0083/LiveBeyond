"""Run with installed guide files to verify each activity citation."""
from pathlib import Path
from tempfile import TemporaryDirectory

from activities import IDEAS, is_activity_query, wants_trail_options
from travel_rag import ask, destination_names, retrieve
from support import handle

assert set(IDEAS) == destination_names()
with TemporaryDirectory() as tmp:
    db = Path(tmp) / "test.db"
    for place, (_, page, anchor, _) in IDEAS.items():
        question = "what to do here?"
        result = handle(place, question, ask(place, question), db)
        assert "ticket" not in result and result["mode"] == "Destination guide"
        docs = list(result["sources"].values())
        assert [d["topic"] for d in docs] == ["Significance", "PDF", "Cuisine"], place
        assert all(d["place"] == place and d["url"] for d in docs)
        assert docs[1]["page"] == page and anchor.casefold() in docs[1]["fact"].casefold()
        assert all(f"[{i}]" in result["answer"] for i in (1, 2, 3))
        for q in ("What can we do here?", "Things to do", f"What should I see at {place}?", "wht to do here"):
            reply = ask(place, q, previous="Who built it?", include_pdf=False)
            assert [d["topic"] for d in reply["sources"].values()] == ["Significance", "Cuisine"], (place, q)
            assert "[3]" not in reply["answer"]
    assert not db.exists()
for q in ("What to do here if I lose my passport?", "What to do here tomorrow?",
          "Things to do in Paris", "What to do here? I want a human", "When to visit?"):
    assert not is_activity_query(q, "Taj Mahal")
print("15 PDF answers and 60 CSV-only answers passed")


for question in ("Which trails are worthe exploring?", "Which trails are worth exploring?",
                 "Best hikes at Moraine Lake?", "What hiking trails do you recommend here?"):
    result = ask("Moraine Lake", question)
    assert result["mode"] == "Destination guide", result
    assert [doc["page"] for doc in result["sources"].values()] == [47, 48]
    assert all(term in result["answer"] for term in ("Rockpile", "0.8 km", "30 min", "[1]",
                                                     "Lakeshore", "2.9 km", "45–60 min", "[2]"))
    assert "Lake Agnes" not in result["answer"]
    assert not retrieve(dict(place="Moraine Lake", question=question, include_pdf=False))
assert not wants_trail_options("Table Mountain", "Best hikes?")
for q in ("Which trails are open today?", "How difficult is the Rockpile trail?",
          "Which trails are worth exploring in Lake Louise?", "Are the trails safe?"):
    assert not wants_trail_options("Moraine Lake", q)
print("Trail comparisons and scope checks passed")
