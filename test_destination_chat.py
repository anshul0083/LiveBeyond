"""Exercise both chat entry points and destination isolation with a disposable inbox."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import support
from prompts import IDENTITY


def test_destination_chat():
    with open("destinations.csv", encoding="utf8") as source:
        places = [row["place_name"] for row in csv.DictReader(source)]
    assert len(set(places)) == 15
    handle, lookup = support.handle, support.lookup
    with TemporaryDirectory() as folder, patch(
        "support.handle", lambda p, q, r: handle(p, q, r, db)
    ), patch("support.lookup", lambda key: lookup(key, db)):
        db = Path(folder) / "inbox.sqlite3"
        app = AppTest.from_file("app.py", default_timeout=60).run()
        for index, place in enumerate(places):
            app.button(key=f"open_{index}").click().run()
            for key, q, expected in [
                ("quick_question", "who are you?", "identity"),
                ("ask_" + place, "When should I visit?", "Season"),
                ("ask_" + place, "dining options?", "Dining"),
                ("ask_" + place, "What can you do?", "identity"),
                ("ask_" + place, "How much?", "clarify"),
                ("ask_" + place, "Can I speak to a human?", "ticket"),
                ("ask_" + place, "who are you?", "identity"),
            ]:
                app.chat_input(key=key).set_value(q).run()
                assert not app.exception, (place, q)
                question, result = app.session_state["guide_chats"][place][-1]
                assert question == q and ("ticket" in result) == (expected == "ticket"), (place, q, result)
                if expected == "identity":
                    assert IDENTITY in result["answer"] and place in result["answer"]
                    assert not result["sources"] and not result["retrieved"]
                elif expected == "ticket":
                    assert lookup(result["ticket"], db)["place"] == place
                elif expected == "clarify":
                    assert result["mode"] == "Clarification"
                else:
                    assert result["sources"]["1"]["topic"] == expected and "[1]" in result["answer"]
                    assert all(d["place"] == place for d in result["sources"].values())
            assert len(app.chat_message) == 14
            app.button(key="back").click().run()
            print("PASS", place, flush=True)


if __name__ == "__main__":
    test_destination_chat()
