"""A Streamlit dependency reload must not leave chat bound to the old answer function."""
import sys
from types import SimpleNamespace
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

import chat_panel
import travel_rag
import support

calls = []
def current_ask(place, question, *args, **kwargs):
    calls.append((place, question))
    return travel_rag.ask(place, question, *args, **kwargs)

with patch.object(support, "enqueue", side_effect=AssertionError("Unexpected ticket")):
    app = AppTest.from_file("app.py", default_timeout=45).run()
    app.button(key="open_0").click().run()
    with patch.dict(sys.modules, {"travel_rag": SimpleNamespace(ask=current_ask)}):
        app.chat_input(key="quick_question").set_value("what can you do?").run()
        app.chat_input(key="ask_Table Mountain").set_value("who are you?").run()
        assert not app.exception
        assert not calls
        history = app.session_state["guide_chats"]["Table Mountain"]
        assert all("LiveBeyond" in r["answer"] and not r["retrieved"] for _, r in history)
        app.chat_input(key="ask_Table Mountain").set_value("Dining options?").run()
        assert not app.exception and calls == [("Table Mountain", "Dining options?")]
print("Fresh answer function used from both chat inputs after module replacement")
