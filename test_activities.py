"""Run with installed guide files to verify each activity citation."""
from pathlib import Path
from tempfile import TemporaryDirectory

from activities import IDEAS, is_activity_query
from travel_rag import ask, destination_names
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
