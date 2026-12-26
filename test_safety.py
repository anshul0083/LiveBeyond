import csv
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from safety import SAFETY
from travel_rag import ask
import support

def test_safety():
    expected = {"South Africa":"10111", "Egypt":"122", "Japan":"110", "India":"112",
                "France":"17", "Italy":"112", "United States":"911", "Canada":"911",
                "Australia":"000", "New Zealand":"111", "Saint Lucia":"911", "Peru":"105",
                "Greece":"100", "Switzerland":"117", "Indonesia":"110"}
    with open("destinations.csv", encoding="utf-8") as f:
        places = list(csv.DictReader(f))
    assert len(SAFETY) == len(places) == 15
    app = AppTest.from_file("app.py", default_timeout=30).run()
    for i, row in enumerate(places):
        place = row["place_name"]
        item = SAFETY[place]
        number = expected[row["country"]]
        assert item["country"] == row["country"] and item["number"] == number
        assert item["area"] == row["city_or_region"]
        with patch("support.enqueue", side_effect=AssertionError("Emergency ticket")):
            for query in ["What should I avoid?", "Emergency police number?", "I was robbed", "Safety tips"]:
                result = support.handle(place, query, ask(place, query))
                assert number in result["answer"] and item["advice"] in result["answer"]
                assert len(result["sources"]) == 2
        if i:
            app.button(key="back").click().run()
        app.button(key=f"open_{i}").click().run()
        assert not app.exception and any("tel:"+number in e.proto.body for e in app.get("html"))
    app.session_state["section"] = "AI Assistant"
    app.run()
    app.button(key="chat_safety").click().run()
    assert not app.exception and len(app.chat_message)==2
    app.slider[0].set_value(0).run()
    assert any("tel:110" in e.proto.body for e in app.get("html"))
    assert ask("Santorini","Police in Tokyo?")["mode"]=="Clarification"
    print("All 15 safety cards, 60 questions, chat shortcut and filtered state passed.")

if __name__ == "__main__":
    test_safety()
