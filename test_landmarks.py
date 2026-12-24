"""Exercise the original two-turn conversation without touching the real inbox."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
import support
from travel_rag import ask, landmark_topic, destination_names

place = "Eiffel Tower"
with TemporaryDirectory() as folder:
    db = Path(folder) / "review.sqlite3"
    handler = support.handle
    with patch("support.handle", lambda p, q, r: handler(p, q, r, db)):
        app = AppTest.from_file("app.py", default_timeout=30).run()
        app.selectbox(key="region").select("Europe").run()
        app.selectbox(key="place").select(place).run()
        for q, term, page in [
            ("who build the effiel tower", "Gustave Eiffel", "history"),
            ("why its famous?", "tallest tower", "great-world-tours"),
        ]:
            app.chat_input[0].set_value(q).run()
            assert not app.exception
            result = app.session_state["guide_chats"][place][-1][1]
            assert term in result["answer"] and "[1]" in result["answer"]
            assert result["sources"]["1"]["url"] == "https://www.toureiffel.paris/en/the-monument/" + page
            assert "ticket" not in result and not db.exists()
            print(result["answer"])
        app.selectbox(key="region").select("Asia").run()
        app.selectbox(key="place").select("Shibuya Crossing").run()
        app.chat_input[0].set_value("whats it is").run()
        assert not app.exception and not db.exists()
        reply = app.session_state["guide_chats"]["Shibuya Crossing"][-1][1]
        assert "pedestrian intersection in Tokyo" in reply["answer"]
        assert reply["sources"]["1"]["url"] == "https://www.japan.travel/en/spot/2177/"
        app.selectbox(key="place").select("Taj Mahal").run()
        for q in ["whts th significance", "whats the significance?"]:
            app.chat_input[0].set_value(q).run()
            assert not app.exception and not db.exists()
            reply = app.session_state["guide_chats"]["Taj Mahal"][-1][1]
            assert "white marble" in reply["answer"] and "[1]" in reply["answer"]
            assert reply["sources"]["1"]["url"].startswith("https://whc.unesco.org/en/list/252")
            assert "ticket" not in reply

assert not landmark_topic("Taj Mahal", "What is the significance of the Eiffel Tower?")
assert not landmark_topic("Taj Mahal", "What is the significance of the garden?")
for q in ["What's its significance?", "historical significance", "What's the significance of the Taj Mahal?"]:
    assert landmark_topic("Taj Mahal", q) == "Significance"

for q in ["Who built it?", "Who designed the Eiffel Tower?", "When was the tower built?"]:
    assert "1889" in ask(place, q, include_pdf=False)["answer"]
for q in ["Why is it famous?", "What is the Eiffel Tower known for?", "why it's famous?"]:
    assert "symbol of Paris" in ask(place, q)["answer"]
assert landmark_topic("Colosseum", "Why is it famous?") == "Significance"
assert not landmark_topic(place, "Who built the Tokyo Tower?")
assert not landmark_topic(place, "What is the daily budget?")
assert not landmark_topic("Shibuya Crossing", "What is the Eiffel Tower?")
for q in ["what is it?", "what's this?", "whats Japan crossing", "what it is", "tell me about this place"]:
    assert landmark_topic("Shibuya Crossing", q) == "Significance", q
assert not ask(place, "Can I speak to a human?")["sources"]
assert not ask(place, "Who built the Taj Mahal?")["sources"]
print("Landmark checks passed")

# Independent checks of the expected evidence, including natural landmarks.
expected = {
    "Table Mountain": ("Formation", "sandstone", "flat summit"),
    "Giza Pyramids": ("Construction", "Khufu", "Seven Wonders"),
    "Shibuya Crossing": ("Construction", "1973", "pedestrians"),
    "Taj Mahal": ("Construction", "Shah Jahan", "white marble"),
    "Eiffel Tower": ("Construction", "Gustave Eiffel", "tallest tower"),
    "Colosseum": ("Construction", "Vespasian", "gladiator"),
    "Golden Gate Bridge": ("Construction", "Strauss", "4,200"),
    "Moraine Lake": ("Formation", "Landslides", "turquoise"),
    "Sydney Opera House": ("Construction", "Utzon", "shells"),
    "Lake Wakatipu": ("Formation", "glacier", "deep blue"),
    "Caribbean · The Pitons": ("Formation", "Volcanic", "Gros Piton"),
    "Machu Picchu": ("Construction", "Inca", "terraces"),
    "Santorini": ("Formation", "eruptions", "caldera"),
    "Mount Titlis": ("Formation", "plates", "Rotair"),
    "Ulun Danu Beratan Temple": ("Construction", "Mengwi", "Lake Beratan"),
}
assert set(expected) == destination_names()
with TemporaryDirectory() as folder:
    db = Path(folder) / "checks.sqlite3"
    for name, (origin, fact, fame) in expected.items():
        natural = origin == "Formation"
        previous = ""
        for q, topic, term in [
            (f"who build the {name}", origin, fact),
            ("why its famous?", "Significance", fame),
            ("How was it formed?" if natural else "Who built it?", origin, fact),
            ("What makes it special?", "Significance", fame),
            ("whats it is", "Significance", fame),
            ("whts th significance", "Significance", fame),
            ("whats the significance?", "Significance", fame),
            ("When did it form?" if natural else "When was it built?",
             "Timeline" if name == "Golden Gate Bridge" else origin,
             "1933" if name == "Golden Gate Bridge" else fact),
        ]:
            result = support.handle(name, q, ask(name, q, previous), db)
            assert "ticket" not in result and term in result["answer"], (name, q, result)
            doc = result["sources"]["1"]
            assert doc["place"] == name and doc["topic"] == topic
            assert doc["url"].startswith("https://") and "[1]" in result["answer"]
            previous = q
    assert not db.exists()
print("120 origin, date, overview and significance checks passed for 15 destinations")
for q in ["Who built the Taj Mahal?", "Who designed Tajmahal?", "Why was it built?",
          "Who built the Taj Mahall?", "When was it constructed?"]:
    result = ask("Taj Mahal", q)
    assert all(x in result["answer"] for x in ["Shah Jahan", "Lahori", "Mumtaz", "1653"])
    assert result["sources"]["1"]["url"].startswith("https://whc.unesco.org/en/list/252")
    print(q, "passed")
