"""Curated sightseeing ideas paired with their destination-specific evidence."""
import logging
import re
from functools import lru_cache

from dining import food_chunks
from dietary import DEFAULT, meal_source
from pdf_corpus import READINGS, guide_path, pdf_chunks

# Landmark idea, indexed PDF page, evidence anchor, optional second idea.
# Only display the PDF idea if its supporting passage is available.
IDEAS = {
    "Table Mountain": ("Take in Cape Town from the summit and look closely at the rocky surface of the ‘flat’ mountain.",
                       1, "Dassie Walk", "Try the 15-minute Dassie Walk for views in three directions."),
    "Giza Pyramids": ("Start with the Great Pyramid, then take in the scale of the surrounding royal burial grounds.",
                      11, "sphinx", "Look for the Sphinx and compare its sculpted face with the geometric shapes of the pyramids."),
    "Shibuya Crossing": ("Watch the crossing fill from every direction, then try the diagonal crossing during the pedestrian signal.",
                         1, "second bronze statue", "Look for the bronze Hachiko statue and learn why the original was replaced."),
    "Taj Mahal": ("Line up a symmetrical view of the mausoleum, then look closely at the stone inlay in the white marble.",
                  30, "River Yamuna", "For a wider view of Agra’s setting, look for the Yamuna River. Agra is part of the Golden Triangle with Delhi and Jaipur."),
    "Eiffel Tower": ("Try framing the tower’s distinctive silhouette from two different viewpoints.",
                     22, "pieces in the Louvre", "For an art stop elsewhere in Paris, explore the Louvre with an art historian."),
    "Colosseum": ("Trace the shape of the arena and imagine where the gladiator contests took place.",
                   8, "views of the interior", "Look down from the viewing levels to spot the tunnels beneath the arena."),
    "Golden Gate Bridge": ("Frame the bridge’s main span against the strait where the bay meets the Pacific.",
                           2, "Arguello Gate", "Walk the Presidio route from Arguello Gate to the bridge, 2.7 miles one way."),
    "Moraine Lake": ("Photograph the contrast between the turquoise water and the Valley of the Ten Peaks.",
                     48, "Lakeshore trail gives", "Follow the flat Lakeshore trail from the canoe docks along the northwestern shore."),
    "Sydney Opera House": ("Walk around the exterior to see how the roof shells overlap against Sydney Harbour.",
                           5, "performance spaces", "Check the programme for a ballet, opera or contemporary music performance."),
    "Lake Wakatipu": ("Look for shifts in the lake’s deep blue colour where glacial water enters.",
                      3, "Oxenbridge Tunnel Track", "For a separate outing at Arthurs Point, take the Oxenbridge Tunnel Track to the viewpoint. Allow 20 minutes return."),
    "Caribbean · The Pitons": ("Compare the outlines of Gros Piton and Petit Piton and trace the ridge between them.",
                               3, "bird watching", "Elsewhere on Saint Lucia, join a local birding guide to look for species found only on the island."),
    "Machu Picchu": ("Follow the terraces with your eye to see how Inca stonework fits the mountain’s contours.",
                     8, "Ecocenter", "If you’re staying at Inkaterra Machu Picchu Pueblo, ask at the Ecocenter about guided excursions."),
    "Santorini": ("Explore a village along the caldera rim and look across the bay toward the volcanic islands.",
                  4, "Museum of Prehistoric Thera", "Pair the ruins at Akrotiri with the Museum of Prehistoric Thera in Fira to see objects and wall paintings."),
    "Mount Titlis": ("Ride the Rotair cableway and watch the views change as the cabin makes a full turn.",
                     2, "Glacier Cave", "Explore the glacier cave on its 150-metre walkway."),
    "Ulun Danu Beratan Temple": ("Take in the temple’s lakeside setting and look for Hindu and Buddhist influences.",
                                 1, "garden area", "Walk through the flower gardens beside the temple at Lake Bratan."),
}


def is_activity_query(question, place, aliases=()):
    # Match complete requests so qualified questions (prices, safety, hours,
    # different destinations) stay with the regular routing and guardrails.
    q = " ".join(question.casefold().split()).strip(" ?!.")
    for name in (place, *aliases):
        suffix = rf" (?:in|at|around|near|on) (?:the )?{re.escape(name.casefold())}$"
        q = re.sub(suffix, "", q)
    return bool(re.fullmatch(
        r"(?:(?:best|top|fun|any|popular|recommended|must see) )?"
        r"(?:(?:what|wht) (?:to|can i|can we|should i|should we|is there to) (?:do|see|visit|explore)"
        r"|(?:things|stuff|something) to (?:do|see)|places to (?:visit|see)|activities|attractions|sightseeing)"
        r"(?: here| there| nearby| around here)?", q))


@lru_cache(maxsize=32)
def _passage(path, page, anchor, modified):
    return next((doc.metadata for doc in pdf_chunks(path)
                 if doc.metadata["page"] == page and anchor.casefold() in doc.metadata["fact"].casefold()), None)


def activity_reply(place, landmarks, include_pdf, diet=DEFAULT):
    idea, page, anchor, extra = IDEAS[place]
    landmark = next(d.metadata for d in landmarks if d.metadata["place"] == place
                    and d.metadata["topic"] == "Significance")
    suggestions = [(idea, landmark)]
    if include_pdf and place in READINGS:
        path = guide_path(place, READINGS[place])
        if path.is_file():
            try:
                passage = _passage(path, page, anchor, path.stat().st_mtime_ns)
                if passage:
                    suggestions.append((extra, passage))
            except Exception:
                logging.exception("Optional activity passage unavailable for %s", place)
    if diet == DEFAULT:
        food = next(d.metadata for d in food_chunks() if d.metadata["place"] == place
                    and d.metadata["topic"] == "Cuisine")
    else:
        food = meal_source(place, diet)
    if food:
        suggestions.append((food["fact"], food))
    sources = {str(i): doc for i, (_, doc) in enumerate(suggestions, 1)}
    lines = [f"• {text} [{i}]" for i, (text, _) in enumerate(suggestions, 1)]
    return dict(answer=f"Things to do · {place}\n\n" + "\n\n".join(lines),
                sources=sources, retrieved=[dict(doc, fallback=True) for doc in sources.values()],
                mode="Destination guide")


def wants_trail_options(place, question):
    """Limit comparisons to general requests covered by the guide's route tables."""
    if place != "Moraine Lake":
        return False
    q = " ".join(question.casefold().split()).strip(" ?!.")
    q = re.sub(r"\b(?:at|near|around|in|by) moraine lake\b|\bhere\b", "", q)
    return bool(re.fullmatch(
        r"(?:(?:which|what|what are|show me|recommend|suggest|are there) )?"
        r"(?:the )?(?:best |good |popular |easy |top |any |some )?(?:hiking )?(?:trails?|hikes?|walks?)"
        r"(?: (?:are |is )?worthe? (?:exploring|doing|taking|visiting|hiking)| to (?:explore|try|hike)"
        r"| (?:would|do|can) you recommend| should (?:i|we) (?:try|explore|take|do))?",
        " ".join(q.split())))


def trail_options(hits, place):
    """Pick one route table per trail, using the printed Area inside this regional PDF."""
    options = {}
    for doc, _ in hits:
        meta = doc.metadata
        if meta["topic"] != "PDF" or meta["place"] != place:
            continue
        match = re.search(
            r"(Rockpile|Moraine Lake Lakeshore) Detail Value Difficulty (\w+) "
            r"Distance ([\d.]+ km return) Elevation (\d+ m) Time ([\d–-]+ min) Area "
            + re.escape(place) + r"\b", meta["fact"])
        if not match:
            continue
        name, grade, distance, elevation, duration = match.groups()
        if name == "Rockpile" and "stone steps" in meta["fact"]:
            tip = "Choose this short climb for views of the Ten Peaks. Expect steep stone steps."
        elif name == "Moraine Lake Lakeshore" and "flat walk" in meta["fact"]:
            tip = "Choose this flatter walk for a quieter stretch beyond the docks."
        else:
            continue
        summary = f"{name} · {grade} · {distance} · {duration} · {elevation} elevation gain. {tip}"
        options[name] = dict(meta, fallback=True, trail_summary=summary)
    return [options[name] for name in ("Rockpile", "Moraine Lake Lakeshore") if name in options]
