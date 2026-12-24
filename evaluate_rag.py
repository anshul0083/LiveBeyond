"""Run with python evaluate_rag.py [--generate]. No external API calls."""
import re
import sys
from travel_rag import ask, load_chunks, retrieve, UNKNOWN

cases = {
    "Where is it?": "Location",
    "What time of year should I go?": "Season",
    "When is a good month to visit?": "Season",
    "How do I get there?": "Transport",
    "Which airport do I fly to?": "Transport",
    "What should I budget per day?": "Budget",
    "How much money do I need?": "Budget",
    "How many days should I spend here?": "Stay",
}
places = sorted({d.metadata["place"] for d in load_chunks()})
total = top = recall = leaks = 0
for place in places:
    for question, topic in cases.items():
        docs = retrieve(dict(place=place, question=question))
        topics = [d["topic"] for d in docs]
        total += 1
        top += int(topics[:1] == [topic])
        recall += int(topic in topics)
        leaks += sum(d["place"] != place for d in docs)
        if topic not in topics:
            print("Miss", place, question, topics)
print(f"Top 1 {top}/{total}, hit@3 {recall}/{total}, cross-place chunks {leaks}")
assert not leaks and recall >= 0.95 * total
# Less literal paraphrases are reported separately from development examples.
challenge = {
    "What should I set aside each day?": "Budget",
    "Can I reach it by public transit?": "Transport",
    "Which part of the world is this in?": "Location",
    "Would a weekend be long enough?": "Stay",
    "Is it nice in autumn?": "Season",
}
hits = 0
for question, target in challenge.items():
    topics = [d["topic"] for d in retrieve(dict(place="Santorini", question=question))]
    hits += int(target in topics)
    print(question, topics)
print(f"Paraphrase hit@3 {hits}/{len(challenge)}")
assert not retrieve(dict(place="Santorini", question="Where is the Taj Mahal?"))
if "--generate" in sys.argv:
    checks = [
        ("Santorini", "How much should I budget per day?", "Budget", "190"),
        ("Taj Mahal", "What is the nearest airport?", "Transport", "Agra"),
        ("Mount Titlis", "How many days should I stay?", "Stay", "3"),
        ("Santorini", "Which months are recommended?", "Season", "June"),
        ("Machu Picchu", "Which country is it in?", "Location", "Peru"),
        ("Santorini", "Do I need a visa?", None, UNKNOWN),
        ("Mount Titlis", "What are the opening hours?", None, UNKNOWN),
        ("Taj Mahal", "Will it rain tomorrow?", None, UNKNOWN),
    ]
    passed = 0
    for place, q, topic, expected in checks:
        result = ask(place, q)
        answer = result["answer"]
        refs = re.findall(r"\[(\d+)\]", answer)
        ok = expected in re.sub(r"\[\d+\]", "", answer)
        if topic:
            ok &= any(result["sources"][i]["topic"] == topic for i in refs)
        else:
            ok &= not result["sources"]
        passed += int(ok)
        print("PASS" if ok else "FAIL", place, result["mode"], answer)
    print(f"Answer checks {passed}/{len(checks)}")
    assert passed == len(checks)

# A self-contained timing question must work even after a failed turn.
from support import handle
from tempfile import TemporaryDirectory
from pathlib import Path

with TemporaryDirectory() as tmp:
    inbox = Path(tmp) / "tickets.db"
    for doc in load_chunks():
        if doc.metadata["topic"] != "Season":
            continue
        place = doc.metadata["place"]
        for question in ("when to visit?", "When should I visit?", "Best time to visit?",
                         f"When to visit {place}?"):
            result = handle(place, question, ask(place, question, previous="Can I speak to a human?"), inbox)
            assert "ticket" not in result, (place, question, result["mode"])
            assert result["sources"]["1"]["fact"] == doc.metadata["fact"]
            assert doc.metadata["fact"] in result["answer"] and "[1]" in result["answer"]
    assert not inbox.exists()
    q = "When to visit? Can I speak to a human?"
    assert "ticket" in handle(place, q, ask(place, q), inbox)
    print("Season answers passed for all destinations. Explicit human requests still escalate.")
