"""Answer questions about LiveBeyond without searching destination documents."""
import re
import unicodedata

from prompts import INTRODUCTION


def introduction(place, question):
    normalized = unicodedata.normalize("NFKC", question).casefold()
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    text = " ".join(normalized.split()).strip(" ?!.")
    if re.fullmatch(r"(?:who are you|what (?:are you|is livebeyond|can you (?:do|help me with))|"
                    r"introduce yourself|are you (?:an? )?(?:ai|bot|chatbot|travel assistant))", text):
        return dict(answer=INTRODUCTION.format(place=place), mode="Destination guide",
                    sources={}, retrieved=[])
    return None
