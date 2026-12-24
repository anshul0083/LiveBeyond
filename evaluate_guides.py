"""Measure page and evidence hit@3, optionally checking generated citations."""
import re
import sys
from pdf_corpus import READINGS
from travel_rag import ask, retrieve

targets = {
    "Table Mountain": (2, "dassie"),
    "Giza Pyramids": (11, "fourth|4th"),
    "Shibuya Crossing": (1, "odate"),
    "Taj Mahal": (30, "yamuna"),
    "Eiffel Tower": (22, "louvre"),
    "Colosseum": (8, "flavian"),
    "Golden Gate Bridge": (2, "arguello"),
    "Moraine Lake": (47, "easy"),
    "Sydney Opera House": (7, "utzon"),
    "Lake Wakatipu": (2, "easy access"),
    "Caribbean · The Pitons": (3, "creole"),
    "Machu Picchu": (7, "adobe"),
    "Santorini": (4, "prehistoric"),
    "Mount Titlis": (2, "150"),
    "Ulun Danu Beratan Temple": (1, "dencarik"),
}

if __name__ == "__main__":
    assert targets.keys() == READINGS.keys()
    passed = 0
    for place, entry in READINGS.items():
        page, term = targets[place]
        q = entry["question"]
        docs = retrieve(dict(place=place, question=q))
        assert all(d["place"] == place for d in docs)
        def matches(d):
            return d.get("url") == entry["url"] and d.get("page") == page and re.search(term, d["fact"], re.I)
        ok = any(matches(d) for d in docs)
        if "--generate" in sys.argv:
            result = ask(place, q)
            ok = ok and re.search(term, result["answer"], re.I) and any(matches(d) for d in result["sources"].values())
            print(place, result["mode"], result["answer"][:95])
        if ok:
            passed += 1
        else:
            print("MISS", place, [(d.get('page'),d["fact"][:45]) for d in docs])
    print(f"{passed}/{len(targets)} passed")
    assert passed == len(targets)
