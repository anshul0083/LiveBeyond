"""Download selected travel readings and split local PDFs by page and token."""
from pathlib import Path
import re
import json
import hashlib
import pymupdf
from urllib.request import urlretrieve

from langchain_core.documents import Document
from pypdf import PdfReader
from tokenizers import Tokenizer

GUIDES = Path(__file__).parent / ".models/guides"
BRIDGE = GUIDES / "Golden Gate Bridge" / "Wright Center.pdf"
URL = "https://www.goldengate.org/assets/1/6/the-golden-gate-bridge-the-wright-center-for-science-education.pdf"


MANIFEST = Path(__file__).with_name("guide_sources.json")
READINGS = json.loads(MANIFEST.read_text(encoding="utf8"))


def guide_path(place, entry):
    return GUIDES / place / (entry["title"] + ".pdf")


def page_text(path):
    entry = READINGS.get(path.parent.name)
    if entry and path == guide_path(path.parent.name, entry):
        with pymupdf.open(path) as pdf:
            for number in entry["pages"]:
                tour = path.parent.name == "Ulun Danu Beratan Temple"
                text = pdf[number - 1].get_text("text", sort=tour)
                if tour:
                    text = text.split("Start:")[0]
                yield number, text, entry["url"]
        return
    reader = PdfReader(path)
    pages = [42, 45, 46, 47, 48] if path == BRIDGE else range(1, len(reader.pages) + 1)
    for page in pages:
        yield page, reader.pages[page - 1].extract_text() or "", URL if path == BRIDGE else ""


def pdf_chunks(path, window=120, overlap=24):
    if not 0 <= overlap < window:
        raise ValueError("Overlap must be smaller than the window")
    tokenizer = Tokenizer.from_file(str(GUIDES.parent / "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    for page, text, url in page_text(path):
        text = " ".join(re.sub(r"(\w)-\n(\w)", r"\1\2", text).split())
        offsets = tokenizer.encode(text, add_special_tokens=False).offsets
        for start in range(0, len(offsets), window - overlap):
            end = min(start + window, len(offsets))
            fact = text[offsets[start][0]:offsets[end-1][1]]
            part = f"{path.name} · p. {page} · tokens {start + 1}–{end}"
            yield Document(id=f"{path.parent.name}/{part}", page_content=fact,
                           metadata=dict(place=path.parent.name, topic="PDF", fields=part,
                                         fact=fact, page=page, url=url))
            if end == len(offsets):
                break


def prepare(path, url, checksum=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate = path if path.exists() else path.with_suffix(".part")
    if candidate != path:
        urlretrieve(url, candidate)
    if checksum and hashlib.sha256(candidate.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Review changed edition before indexing {candidate}")
    if candidate != path:
        candidate.replace(path)
    print(path.name, sum(1 for _ in pdf_chunks(path)), "passages")


if __name__ == "__main__":
    prepare(BRIDGE, URL)
    for place, entry in READINGS.items():
        prepare(guide_path(place, entry), entry["url"], entry["sha256"])
