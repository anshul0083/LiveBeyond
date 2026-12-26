"""Shared flight estimates and destination-specific travel directions."""
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
import re
import unicodedata
from urllib.parse import urlencode

import airportsdata


@lru_cache(maxsize=1)
def airport_data():
    return airportsdata.load("IATA")


def flight_hours(origin, destination):
    if origin == destination:
        return 0.0
    airports = airport_data()
    start, end = airports[origin], airports[destination]
    lat1, lat2 = radians(start["lat"]), radians(end["lat"])
    delta_lon = radians(end["lon"] - start["lon"])
    # Haversine distance in km, plus a fixed allowance for takeoff and landing.
    a = sin((lat2 - lat1) / 2)**2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2)**2
    distance = 2 * 6371 * asin(min(1, sqrt(a)))
    return round(distance / 850 + 0.5, 1)


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c))))


@lru_cache(maxsize=1)
def aliases():
    names = {}
    for code, airport in airport_data().items():
        city, country = airport["city"], airport["country"]
        variants = [airport["name"], re.sub(r" (International )?Airport$", "", airport["name"])]
        if city and airport["name"].startswith(city + " "):
            variants.append(variants[1][len(city):].strip())
        if city:
            variants += [city, f"{city} airport", f"{city} {country}", f"{city} {airport['subd']}"]
            if country == "US":
                variants += [f"{city} USA", f"{city} United States"]
        for variant in variants:
            if variant:
                names.setdefault(normalize(variant), set()).add(code)
    return names


def route_request(question, selected):
    """Resolve an explicit departure for this turn. Never silently override an unknown city."""
    q = question.strip(" ?!.,").lower()
    if re.search(r"\b(prices?|costs?|fares?|cheapest|book|schedules?|available|nonstop|direct|drive|"
                 r"train|taxi|when|months?|seasons?|best time|how much|budget)\b", q):
        return None
    if not re.search(r"\b(get there|get to|get from .+ to|reach|fly|travel (?:from|via|to|there)|go to|directions|"
                     r"route|flight time|how long .*flight|how to get|flights? from)\b", q):
        return None
    match = re.search(r"\b(?:from|via|leaving)\s+(.+)", q)
    if not match:
        return None if "bus" in q else selected
    term = re.split(r"\s+to\s+", match[1], maxsplit=1)[0].strip()
    if term in ("airport", "the airport", "the arrival airport", "the local airport"):
        return "ground"
    if term in ("my airport", "my departure airport", "here"):
        return selected
    code = term.upper()
    explicit = re.search(r"\(([A-Z]{3})\)$", code)
    if explicit:
        code = explicit[1]
    if code in airport_data():
        return code
    codes = aliases().get(normalize(term), set())
    if selected in codes:
        return selected
    if len(codes) == 1:
        return next(iter(codes))
    options = ", ".join(sorted(codes)[:8])
    return ("Which departure airport do you mean? " +
            (f"Matching codes include {options}. " if options else "") +
            "Choose one in the sidebar and ask “How do I get there?” or enter its three-letter code in your question.")


def route_answer(doc, origin, place):
    result = dict(mode="Destination guide", sources={"1": doc}, answer=doc["fact"] + " [1]")
    if origin == "ground":
        return result
    if origin not in airport_data():
        return dict(mode="Clarification", sources={}, answer=origin)
    arrival = re.search(r"\(([A-Z]{3})\)$", doc["airport"]).group(1)
    airport = airport_data()[origin]
    departure = f"{airport['name']} ({origin})"
    if origin == arrival:
        result["answer"] = f"You're already at the guide’s arrival airport for {place}. " + doc["directions"] + " [1]"
        return result
    hours = flight_hours(origin, arrival)
    result["answer"] = (
        f"To reach {place}, search for flights from {departure} to {doc['airport']} [1].\n\n"
        f"Estimated flight time: {hours:g} hours [2]. This distance-based estimate excludes "
        "connections and layovers. Check available routes for your dates.\n\n"
        f"From {arrival}: {doc['directions']} [1]")
    result["sources"]["2"] = dict(topic="Flight estimate", fields="airportsdata · Great-circle distance",
        fact=f"{origin} → {arrival}: distance divided by 850 km/h plus 30 minutes for takeoff and landing.")
    result["search_url"] = "https://www.google.com/travel/flights?" + urlencode({"q": f"Flights from {origin} to {arrival}"})
    return result
