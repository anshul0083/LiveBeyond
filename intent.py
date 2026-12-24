"""Local sentence similarity for routing. Rewrites are search inputs, never evidence."""
from dataclasses import dataclass
from functools import lru_cache
import re

import numpy as np


# Examples describe meanings, independently of the destination and its facts.
EXAMPLES = {
    "Significance": (
        "What is it?", "What sets this place apart?", "Why all the excitement about it?", "Describe this place", "What is its significance?",
        "What makes this place unique?", "Why is it famous?", "Why do people visit it?",
        "What is the appeal of this landmark?", "Why is this a tourist attraction?", "Why does it matter culturally?",
        "What is it known for?", "Why is this worth seeing?", "What is special about it?",
    ),
    "Origin": (
        "Who built it?", "Who was the architect?", "Who planned the construction?", "Who created this place?",
        "How was it formed?", "Tell me its history", "The backstory of this place", "What are its origins?",
        "Why was it built?", "Who commissioned it?", "What is the story behind it?",
    ),
    "Date": ("When was it built?", "When did it open?", "When did it form?", "When was it finished?"),
    "Season": ("Best time of year to visit", "When should I go?", "Ideal months to travel there"),
    "Stay": ("How many days should I spend there?", "How long is a good visit?", "Suggested trip length"),
    "Budget": ("Daily spending per person", "How much money should I bring per day?", "Typical daily expenses"),
    "Location": ("Where in the world can I find it?", "Where is it?", "What city or country is it in?", "Where in the world is this place?"),
    "Transport": ("How can I reach it?", "Directions to this place", "Nearest airport"),
    # Competing examples help keep specific questions on the ordinary retrieval path.
    "Other": (
        "How tall is it?", "How big is it?", "What is inside?", "What is it made of?",
        "How old is it?", "How long did construction take?", "Is it open now?", "What time does it open?", "What time does it close?",
        "What else is nearby?", "What does the name mean?", "How do I book a tour?",
        "What are the entry fees?", "What do people wear there?", "Can you tell me more?",
    ),
}

REWRITES = {
    "Significance": "What makes {place} famous or culturally significant?",
    "Construction": "Who built {place}, when and why?",
    "Timeline": "When was {place} built and opened?",
    "Formation": "How did {place} form? Geological origins.",
    "Season": "What are the recommended travel months for {place}?",
    "Stay": "How many days should I spend visiting {place}?",
    "Budget": "What is the estimated daily budget per traveler for {place}?",
    "Location": "Where is {place} located? City, country and continent.",
    "Transport": "Which airport and local transport serve {place}?",
}


@dataclass(frozen=True)
class Plan:
    topic: str
    query: str
    method: str
    similarity: float | None = None


@lru_cache(maxsize=1)
def prototypes(encoder):
    pairs = [(label, text) for label, examples in EXAMPLES.items() for text in examples]
    labels, texts = zip(*pairs)
    return labels, np.asarray(encoder.embed_documents(list(texts)))


def classify(encoder, text):
    labels, matrix = prototypes(encoder)
    # MiniLM returns unit vectors. Compare the strongest match for each distinct intent.
    best = {}
    for label, score in zip(labels, matrix @ encoder.embed_query(text)):
        best[label] = max(best.get(label, -1), float(score))
    (label, score), (_, runner_up) = sorted(best.items(), key=lambda x: -x[1])[:2]
    return label, score, score - runner_up


def normalize(place, question):
    text = re.sub(re.escape(place), "it", question, flags=re.I)
    text = " ".join(text.lower().replace("’", "'").strip(" .?!").split())
    text = re.sub(r"\bwha?t'?s\b", "what is", text)
    text = re.sub(r"\bth\b", "the", text)
    text = re.sub(r"\bthe it\b", "it", text)
    return text


def plan_query(encoder, place, question, origin, exact_topic=None, hints=()):
    """Map a confident semantic intent to an explicit, destination-scoped query."""
    text = normalize(place, question)
    if not text:
        return None
    # Don't replace an unfamiliar named subject (or a specific part of the
    # landmark) with the selected place just because the verbs are similar.
    implicit = re.search(r"\b(it|its|there|here|this|they|them|their)\b", text)
    # Short continuations can omit pronouns altogether.
    if re.fullmatch(r"(?:(?:and|what about|how about) )?(?:the )?(?:architect|backstory|history|origins?)", text):
        text = re.sub(r"^(?:and |what about |how about )?(?:the )?", "its ", text)
        implicit = True
    if not exact_topic and not implicit and not hints:
        return None
    label, score, margin = classify(encoder, text)
    if label in {"Origin", "Date"}:
        label = "Timeline" if label == "Date" and place == "Golden Gate Bridge" else origin

    # A matching specific rule wins a disagreement. Don't let a weak semantic
    # guess redirect a concrete PDF question or a multi-topic travel request.
    subject = "the " + place if place in {
        "Taj Mahal", "Eiffel Tower", "Giza Pyramids", "Colosseum", "Golden Gate Bridge",
        "Sydney Opera House",
    } else place
    if place == "Caribbean · The Pitons":
        subject = "the Pitons in Saint Lucia"
    if exact_topic and label != exact_topic:
        return Plan(exact_topic, REWRITES[exact_topic].format(place=subject), "Landmark rule")
    if not exact_topic and hints and (len(hints) != 1 or label not in hints):
        return None
    if not exact_topic and label in {"Construction", "Formation", "Timeline", "Significance"}:
        if not implicit or re.search(r"\b(?:of|about) the |\b(?:hours|name|naming|meaning|height|cost|years|duration)\b", text):
            return None
    if label in REWRITES and score >= 0.56 and margin >= 0.06:
        return Plan(label, REWRITES[label].format(place=subject), "MiniLM", round(score, 3))
    if exact_topic:
        return Plan(exact_topic, REWRITES[exact_topic].format(place=subject), "Landmark rule")
    return None
