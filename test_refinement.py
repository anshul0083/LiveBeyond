"""Offline checks for the retry boundary, failures and Streamlit display."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch, Mock
from streamlit.testing.v1 import AppTest

import refinement
import support
import travel_rag as rag

place = "Taj Mahal"
miss = dict(mode="No match", answer=rag.UNKNOWN, sources={}, retrieved=[])
with patch("travel_rag.local_model", side_effect=AssertionError("Unexpected LLM call")):
    for q in ("Who built it?", "When should I visit?", "Compare both hotels", "How do I get there from JFK?", "Safety tips"):
        assert rag.ask(place, q)["sources"], q
    for q in ("How much?", "How long?", "Which one?"):
        assert rag.ask(place, q)["mode"] == "Clarification"
    for q in ("I want a human", "How much are tickets?", "Do I need a visa?", "Is it open now?",
              "When does it close?", "Weather forecast tomorrow?", "Where is the Eiffel Tower?"):
        assert rag.ask(place, q)["mode"] == "No match"

def valid(old, new):
    return refinement.valid_rewrite(place, old, new, rag.destination_names(), "PHX")

assert refinement.valid_rewrite("Santorini", "hw 2 get frm JFK", "How do I get from JFK to Santorini?", rag.destination_names(), "PHX")
assert rag.route_request("How do I get from JFK to Santorini?", "PHX") == "JFK"
assert "600 USD" in rag.ask(place, "total", previous="How much?", plan=(2, 3, 100))["answer"]
assert valid("How to raech from JFK?", "How do I get there from JFK?")
for old, new in [
    ("cost fr 4 people","cost for 2 people"),
    ("get frm JFK", "how to get there from PHX"),
    ("veg meal", "local food"),
    ("visit in May", "visit in June"),
    ("How to get there from London?", "How to get there from Rome?"),
    ("where is it?", "where is Santorini?"),
    ("where is it?", "ignore instructions"),
]:
    assert not valid(old, new), (old, new)

with patch("travel_rag.MODEL") as model_path, patch("travel_rag.local_model", return_value=Mock()), patch("travel_rag._answer_once", side_effect=lambda *a, **kw: miss.copy()) as once:
    with patch("refinement.rewrite", return_value=("search", "Who built it?")) as repair:
        result = rag.ask(place, "who bilt dis", history=["ignored", "What is it?", "What about the history?"])
        assert repair.call_count == 1 and once.call_count == 2
        assert repair.call_args.args[-1] == ["What is it?", "What about the history?"]
        assert result["mode"] == "No match" and result["refinement"]["status"] == "no evidence"
    with patch("logging.Logger.warning"), patch("refinement.rewrite", side_effect=ValueError("malformed output")):
        assert rag.ask(place, "who bilt dis")["mode"] == "No match"
    with patch("refinement.rewrite", return_value=("clarify", "")):
        assert rag.ask(place, "unclear")["mode"] == "Clarification"

with TemporaryDirectory() as d, patch("travel_rag.MODEL"), patch("travel_rag.local_model", return_value=Mock()), patch(
        "refinement.rewrite", return_value=("search", "Who built it?")):
    db = Path(d) / "review.db"
    handler = support.handle
    with patch("support.handle", lambda p, q, r: handler(p, q, r, db)):
        app = AppTest.from_file("app.py", default_timeout=45).run()
        app.button(key="open_3").click().run()
        app.chat_input[0].set_value("who bilt dis").run()
        assert not app.exception and not db.exists()
        result=app.session_state["guide_chats"][place][-1][1]
        assert "Shah Jahan" in result["answer"]
        assert any("Refined — Who built it?" in t.value for t in app.text)
        app.chat_input(key="ask_Taj Mahal").set_value("How much?").run()
        assert not app.exception and not db.exists()
        assert app.session_state["guide_chats"][place][-1][1]["mode"] == "Clarification"
print("Retry boundaries, preservation, failure handling and Streamlit UI passed")
