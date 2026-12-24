"""Offline route regression tests, including the original Santorini question."""
from streamlit.testing.v1 import AppTest
from travel_rag import ask, destination_names
from routes import airport_data, route_request


def test_airports():
    for code in airport_data():
        assert route_request("How to get there?", code) == code
        assert route_request(f"How to get there from {code}?", "PHX") == code, code
    for place in destination_names():
        result = ask(place, "how to get there via Phoenix USA?")
        assert "(PHX)" in result["answer"] and result["sources"]["1"]["place"] == place
        assert result["mode"] == "Destination guide" and "search_url" in result
    assert route_request("Which travel months are best?", "PHX") is None
    assert route_request("When should I travel to Santorini?", "PHX") is None
    assert route_request("How do I get there via Tokyo (HND)?", "PHX") == "HND"
    assert route_request("How to get there via Mumbai?", "PHX") == "BOM"
    assert route_request("How to get there from Heathrow?", "PHX") == "LHR"
    assert ask("Santorini", "How to get there from London?")["mode"] == "Clarification"
    assert ask("Santorini", "How to get there from the airport?")["answer"].startswith("Arrival airport")
    assert "search_url" not in ask("Santorini", "How to get there from JTR?")
    assert ask("Santorini", "How to get there? I need a human")["mode"] == "No match"


def test_route_ui():
    app = AppTest.from_file("app.py", default_timeout=30).run()
    app.selectbox(key="region").select("Europe").run()
    app.selectbox(key="place").select("Santorini").run()
    for code, question, expected in [
        ("PHX", "how to get there via Phoenix USA?", "PHX"),
        ("JFK", "How do I get there?", "JFK"),
        ("JFK", "How do I get there from LHR?", "LHR"),
    ]:
        app.selectbox(key="origin").set_value(code).run()
        app.chat_input[0].set_value(question).run()
        result = app.session_state["guide_chats"]["Santorini"][-1][1]
        assert not app.exception and "ticket" not in result
        assert f"({expected})" in result["answer"] and "Oia" in result["answer"]
        print(result["answer"])
    app.chat_input[0].set_value("How do I get there from Tokyo?").run()
    item = app.session_state["guide_chats"]["Santorini"][-1][1]
    assert item["mode"] == "Clarification" and "ticket" not in item
    app.chat_input[0].set_value("NRT").run()
    assert "(NRT)" in app.session_state["guide_chats"]["Santorini"][-1][1]["answer"]


if __name__ == "__main__":
    test_airports()
    test_route_ui()
    print(len(airport_data()), "airport codes passed")
