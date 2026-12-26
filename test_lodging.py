import csv
from streamlit.testing.v1 import AppTest
from lodging import stays
from travel_rag import ask

def test_lodging():
    with open("destinations.csv", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            place = row["place_name"]
            options = stays(place)
            assert set(options) == {"Family", "Couple"}
            for group in options:
                answer = ask(place, f"Where should we stay as a {group}?")
                assert options[group]["hotel"] in answer["answer"]
                assert answer["sources"]["1"]["url"].startswith("https://")
            assert len(ask(place, "Compare both hotels")["sources"]) == 2

    a = AppTest.from_file("app.py", default_timeout=30).run()
    a.button(key="open_0").click().run()
    def total_shown(amount):
        return any(f"<strong>{amount} USD</strong>" in e.proto.body for e in a.get("html"))
    assert total_shown("$2,100")
    a.radio[0].set_value("Couple").run()
    assert total_shown("$1,050")
    a.number_input[1].set_value(3).run()
    assert total_shown("$630")
    a.session_state["section"] = "Stays"
    a.run()
    titles = [item.value for item in a.subheader]
    assert all(option["hotel"] in titles for option in stays("Table Mountain").values())
    a.session_state["section"] = "Map & Safety"
    a.run()
    assert not a.exception and any(item.value == "Getting there" for item in a.subheader)
    a.session_state["section"] = "AI Assistant"
    a.run()
    a.button(key="compare_hotels").click().run()
    a.button(key="trip_budget").click().run()
    a.chat_input(key="ask_Table Mountain").set_value("Where should we stay?").run()
    assert not a.exception
    history = a.session_state["guide_chats"]["Table Mountain"]
    assert "630 USD" in history[1][1]["answer"]
    assert "Twelve Apostles" in history[2][1]["answer"]
    a.button(key="back").click().run()
    assert not a.exception and not a.chat_input
    a.selectbox(key="region").select("Europe").run()
    a.selectbox(key="place").select("Santorini").run()
    assert not a.exception and a.chat_input
    a.button(key="back").click().run()
    assert not a.exception and not a.chat_input
    assert ask("Santorini", "What hotels are available today?")["mode"] == "No match"
    print("All lodging and planner checks passed")

if __name__ == "__main__":
    test_lodging()
