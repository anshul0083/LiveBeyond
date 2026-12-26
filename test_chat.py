"""Streamlit integration check. Run from the project root with local models installed."""
from streamlit.testing.v1 import AppTest
import support
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

def test_chat():
    app = AppTest.from_file("app.py", default_timeout=45).run()
    assert not app.exception and not app.chat_input
    app.selectbox(key="region").select("Europe").run()
    app.selectbox(key="place").select("Santorini").run()
    assert [tab.label for tab in app.tabs] == ["Overview", "AI Assistant", "Stays", "Map & Safety"]
    assert not app.get("plotly_chart")
    app.session_state["section"] = "AI Assistant"
    app.run()
    assert app.toggle(key="pdf_Santorini").value
    for key, term in [("veg_cafe", "The Yard"), ("local_food", "tomatoes")]:
        app.button(key=key).click().run()
        result = app.session_state["guide_chats"]["Santorini"][-1][1]
        assert term in result["answer"] and "ticket" not in result and not app.exception
    app.button(key="clear_Santorini").click().run()
    app.chat_input(key="ask_Santorini").set_value("How much should I budget per day?").run()
    assert not app.exception and len(app.chat_message) == 2
    answer = app.session_state["guide_chats"]["Santorini"][0][1]
    assert "190" in answer["answer"] and answer["sources"]["1"]["topic"] == "Budget"
    print(answer["mode"], answer["answer"])
    app.button(key="back").click().run()
    assert app.selectbox(key="region").value == "Europe"
    app.selectbox(key="place").select("Mount Titlis").run()
    app.session_state["section"] = "AI Assistant"
    app.run()
    assert not app.chat_message
    app.button(key="back").click().run()
    app.selectbox(key="place").select("Santorini").run()
    app.session_state["section"] = "AI Assistant"
    app.run()
    assert len(app.chat_message) == 2
    app.button(key="clear_Santorini").click().run()
    assert not app.chat_message
    app.button(key="back").click().run()
    next(b for b in app.button if b.label == "Reset filters").click().run()
    assert not app.chat_input and len(app.get("plotly_chart")) == 2
    app.button(key="open_3").click().run()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "test.db"
        with patch("support.handle", lambda p, q, r, fn=support.handle: fn(p, q, r, path)), patch(
                "support.lookup", lambda k, fn=support.lookup: fn(k, path)):
            app.chat_input[0].set_value("Do I need a visa?").run()
            assert app.session_state["section"] == "AI Assistant"
            ticket = app.session_state["guide_chats"]["Taj Mahal"][0][1]["ticket"]
            support.respond(ticket, "Test operator reply", path)
            app.run()
            assert any(t.value == "Test operator reply" for t in app.text)
    assert not app.exception and app.session_state["guide_chats"]["Taj Mahal"][0][1]["mode"] == "No match"
    print("Chat isolation, clear, reset, charts, details and unsupported question passed.")

if __name__ == "__main__":
    test_chat()
