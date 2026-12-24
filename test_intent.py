"""Semantic paraphrases, context boundaries and abstention, using real MiniLM."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import support
from intent import plan_query
from travel_rag import ask, guide_index, retrieve, landmark_topic
from streamlit.testing.v1 import AppTest

place = "Taj Mahal"
queries = [
    ("What draws so many visitors here?", "Significance"),
    ("What's so remarkable about it?", "Significance"),
    ("Why do tourists flock here?", "Significance"),
    ("Who planned its construction?", "Construction"),
    ("What about its history?", "Construction"),
    ("When did they finish it?", "Construction"),
    ("Where in the world would I find it?", "Location"),
    ("How many nights should I spend there?", "Stay"),
    ("How much cash for each day?", "Budget"),
]
for question, topic in queries:
    assert landmark_topic(place, question) is None
    docs = retrieve(dict(place=place, question=question))
    assert docs and docs[0]["topic"] == topic, (question, docs)
    assert docs[0]["intent_method"] == "MiniLM" and place in docs[0]["search_query"], question

for q in ("What is the significance of the garden?", "Who designed the Utzon Room?",
          "Who built the Statue of Liberty?", "How tall is it?", "What is it made of?"):
    assert plan_query(guide_index().embeddings, place, q, "Construction") is None, q
for q in ("When does it open?", "What time does it close?", "Who built the Eiffel Tower?",
          "I want a human", "Do I need a visa?", "Are tickets available today?"):
    assert not ask(place, q)["sources"], q

with TemporaryDirectory() as tmp:
    db = Path(tmp) / "test.db"
    handler = support.handle
    with patch("support.handle", lambda p, q, r: handler(p, q, r, db)):
        app = AppTest.from_file("app.py", default_timeout=45).run()
        app.button(key="open_3").click().run()
        for q, phrase in [("whts th significance", "white marble"),
                          ("And the architect?", "Lahori"),
                          ("What draws so many visitors here?", "white marble")]:
            app.chat_input[0].set_value(q).run()
            assert not app.exception and not db.exists()
            result = app.session_state["guide_chats"][place][-1][1]
            assert phrase in result["answer"] and result["sources"]["1"]["place"] == place
            assert result["retrieved"][0]["intent_method"] == "MiniLM"
            assert any("Search query" in t.value and place in t.value for t in app.text)
            print(q, "->", result["retrieved"][0]["search_query"])
print("Semantic routing, abstention and chat checks passed.")
