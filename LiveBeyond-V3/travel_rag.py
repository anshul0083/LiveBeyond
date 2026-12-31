"""Local, destination-scoped retrieval and cited generation for LiveBeyond."""
import csv
import hashlib
import calendar
import math
from time import perf_counter
import refinement
import cloud_assets
import os
from collections import Counter
from difflib import SequenceMatcher
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np
from intent import plan_query
from dietary import DEFAULT, dietary_reply
from dining import DINING, QUESTIONS, dining_options, dining_topic, food_chunks
from activities import IDEAS, activity_reply, is_activity_query, trail_options, wants_trail_options
from safety import safety_reply
from lodging import lodging_intent, lodging_reply
from observability import traced
from routes import route_answer, route_request
from pdf_corpus import GUIDES, MANIFEST, pdf_chunks
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from prompts import ANSWER_PROMPT
from assistant_identity import introduction
from langchain_core.runnables import RunnableLambda
from langchain_core.vectorstores import InMemoryVectorStore

ROOT = Path(__file__).resolve().parent
CSV = ROOT / "destinations.csv"
LANDMARKS = ROOT / "landmarks.csv"
MODELS = ROOT / ".models"
MODEL = MODELS / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
CLOUD = os.environ.get("LIVEBEYOND_MODE", "local" if MODEL.is_file() else "cloud") == "cloud"
ENCODER = MODELS / "onnx/model_quint8_avx2.onnx"
TOKENIZER = MODELS / "tokenizer.json"
UNKNOWN = "I couldn't find that in this destination’s guide. Try asking about the season, budget, trip length or getting there."
TOPICS = {
    "Location": ("city_or_region, country, continent", "Where is it located? Which city, country and continent?"),
    "Season": ("best_months, season_notes", "When should I visit? Best months, season, weather and travel tips."),
    "Transport": ("nearest_airport, how_to_get_there", "Which airport should I fly into? How do I get there? Directions and transportation."),
    "Budget": ("daily_budget_usd", "How much does it cost per day? Daily budget, money, expenses and spending."),
    "Stay": ("ideal_trip_days", "How long should I stay? How many days should I spend on this trip?"),
}


def load_chunks(path=CSV):
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            name = row["place_name"]
            facts = {
                "Location": f"{name} is in {row['city_or_region']}, {row['country']} ({row['continent']}).",
                "Season": f"Recommended months: {', '.join(row['best_months'].split(','))}. {row['season_notes']}",
                "Transport": f"Arrival airport: {row['nearest_airport']}. {row['how_to_get_there']}",
                "Budget": f"Estimated daily budget: {row['daily_budget_usd']} USD per traveler.",
                "Stay": f"Suggested trip length: {row['ideal_trip_days']} days.",
            }
            for topic, fact in facts.items():
                fields, question = TOPICS[topic]
                yield Document(id=f"{name}/{topic}", page_content=f"{question} {fact}",
                               metadata=dict(place=name, topic=topic, fields=fields, fact=fact,
                                             **(dict(airport=row["nearest_airport"], directions=row["how_to_get_there"])
                                                if topic == "Transport" else {})))


class MiniLM(Embeddings):
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(TOKENIZER))
        self.tokenizer.enable_padding()
        self.tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.enable_cpu_mem_arena = False
        self.model = ort.InferenceSession(str(ENCODER), options, providers=["CPUExecutionProvider"])

    def embed_documents(self, texts):
        if len(texts) > 8:
            return [v for start in range(0, len(texts), 8)
                    for v in self.embed_documents(texts[start:start + 8])]
        tokens = self.tokenizer.encode_batch(texts)
        ids = np.array([t.ids for t in tokens], dtype=np.int64)
        mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
        inputs = dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
        vectors = self.model.run(None, inputs)[0]
        pooled = (vectors * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return (pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).tolist()

    def embed_query(self, text):
        return self.embed_documents([text])[0]


LINKED_TOPICS = {*QUESTIONS, "Construction", "Formation", "Significance", "Timeline"}


def landmark_chunks():
    with LANDMARKS.open(encoding="utf8", newline="") as source:
        for row in csv.DictReader(source):
            yield Document(id=f"{row['place']}/{row['topic']}",
                           page_content=f"{row['question']} {row['fact']}",
                           metadata=dict(place=row["place"], topic=row["topic"], fact=row["fact"],
                                         fields=row["source"], url=row["url"]))


# Keep aliases scoped to the selected place. A question about a different
# landmark must never be answered using the selected landmark's facts.
ALIASES = {
    "Table Mountain": ("mountain",),
    "Giza Pyramids": ("pyramids", "pyramids of giza", "great pyramid of giza"),
    "Shibuya Crossing": ("crossing", "shibuya scramble crossing", "shibuya scramble", "japan crossing"),
    "Taj Mahal": ("taj", "tajmahal", "mausoleum"),
    "Eiffel Tower": ("tower",),
    "Colosseum": ("flavian amphitheatre", "flavian amphitheater"),
    "Golden Gate Bridge": ("bridge",),
    "Moraine Lake": ("lake",),
    "Sydney Opera House": ("opera house",),
    "Lake Wakatipu": ("lake", "lake whakatipu"),
    "Caribbean · The Pitons": ("pitons", "peaks", "pitons of saint lucia"),
    "Mount Titlis": ("mt titlis", "titlis", "mountain"),
    "Ulun Danu Beratan Temple": ("temple", "ulun danu", "ulun danu beratan", "pura ulun danu bratan"),
}


@lru_cache(maxsize=1)
def landmark_origins():
    with LANDMARKS.open(encoding="utf8", newline="") as source:
        return {r["place"]: r["topic"] for r in csv.DictReader(source)
                if r["topic"] in {"Formation", "Construction"}}


def landmark_topic(place, question):
    origin = landmark_origins().get(place)
    if not origin:
        return None
    q = " ".join(question.lower().replace("’", "'").strip(" .?!").split())
    # Match the complete subject, allowing a minor typo in the selected name.
    names = (place.lower(), *ALIASES.get(place, ()))

    def matches(subject):
        subject = re.sub(r"^(?:the|this|these) ", "", subject)
        if subject in {"it", "its", "it's", "this", "here", "place", "landmark", "they", "them", "these"}:
            return True
        return any(subject == name or (
            len(name) >= 7 and abs(len(name) - len(subject)) <= 2
            and SequenceMatcher(None, subject, name).ratio() >= 0.83
        ) for name in names)

    # Resolve short overview questions against the active destination. Keep
    # the whole-question match so "what is the budget?" retains its topic.
    overview = re.fullmatch(
        r"(?:what(?: is| are|'?s)? (.+?)(?: is| like)?|(?:tell me about|describe) (.+))", q
    )
    if overview and matches(overview[1] or overview[2]):
        return "Significance"

    # Use the selection only for an omitted subject. Explicit subjects must
    # still match the landmark, even when the question uses shorthand.
    significance = re.fullmatch(
        r"(?:(?:wha?t(?: is|'?s)?|explain|tell me about) )?"
        r"(?:(?:the?|its|their) )?(?:(?:cultural|historical|historic) )?"
        r"(?:significance|importance)(?: of (.+))?", q
    )
    if significance and (not significance[1] or matches(significance[1])):
        return "Significance"

    if re.fullmatch(r"(?:why (?:so )?|what(?: is|'?s) )(?:famous|popular|special|unique|iconic)", q):
        return "Significance"
    if re.fullmatch(r"who (?:(?:was|is) the (?:architect|builder|designer)|the (?:architect|builder|designer) (?:was|is))", q):
        return origin
    fame = (
        r"why (?:(?:is|are) )?(.+?) (?:so )?(?:famous|popular|iconic|special)",
        r"what (?:is|are) (.+?) (?:best )?(?:known|famous) for",
        r"what makes? (.+?) (?:so )?(?:famous|popular|special|unique|iconic)",
    )
    history = (
        r"who (?:built|build|designed|created|commissioned|constructed|made) (.+)",
        r"who (?:was|is) (.+?) (?:built|designed|created|commissioned|constructed|made) by",
        r"when did (.+?) open",
        r"why did (.+?) get built",
        r"when (?:was )?(.+?) (?:built|constructed|formed)",
        r"(?:when|why|how|by whom|for whom) (?:was|were) (.+?) (?:built|constructed|created|formed|designed|made|opened|completed)",
        r"who (?:was|is) the (?:architect|builder|designer) of (.+)",
        r"(?:how|when) did (.+?) (?:form|originate|come to be)",
        r"what formed (.+)",
        r"(?:what is |what's |tell me about )?(?:the )?(?:history|origin|story) (?:of|behind) (.+)",
    )
    for pattern in fame:
        match = re.fullmatch(pattern, q)
        if match and matches(match[1]):
            return "Significance"
    for pattern in history:
        match = re.fullmatch(pattern, q)
        if match and matches(match[1]):
            if place == "Golden Gate Bridge" and q.startswith("when "):
                return "Timeline"
            return origin
    return None


_build_lock = Lock()
encoder_instance = lru_cache(maxsize=1)(MiniLM)


@lru_cache(maxsize=16)
def index(version, paths, place):
    encoder = encoder_instance()
    path = MODELS / f"guide-{version}.json"
    if path.exists():
        return InMemoryVectorStore.load(str(path), encoder)
    store = InMemoryVectorStore(encoder)
    for records in (load_chunks(), food_chunks(), landmark_chunks()):
        docs = [d for d in records if not place or d.metadata["place"] == place]
        if docs:
            store.add_documents(docs)
    for source in paths:
        passages = list(pdf_chunks(source))
        if passages:
            store.add_documents(passages)
    temp = path.with_suffix(".part")
    store.dump(str(temp))
    temp.replace(path)
    return store


def guide_index(place=None, include_pdf=True):
    if CLOUD and not cloud_assets.encoder_ready():
        return None
    paths = ()
    if place and include_pdf:
        if CLOUD:
            paths = cloud_assets.prepare_place(place)
        else:
            paths = tuple(path for path, _, _ in cloud_assets.readings(place) if path.is_file())
    digest = hashlib.sha256(CSV.read_bytes() + Path(__file__).read_bytes())
    digest.update((ROOT / "pdf_corpus.py").read_bytes())
    digest.update(LANDMARKS.read_bytes())
    digest.update(MANIFEST.read_bytes() + DINING.read_bytes() + (ROOT / "dining.py").read_bytes())
    for source in (*paths, ENCODER, TOKENIZER):
        digest.update(f"{source}:{source.stat().st_mtime_ns}:{source.stat().st_size}".encode())
    digest.update((place or "all").encode())
    with _build_lock:
        return index(digest.hexdigest()[:16], paths, place)


@lru_cache(maxsize=1)
def destination_names():
    return {d.metadata["place"] for d in load_chunks()}


def terms(text):
    stop = set("a an is the in it on of how may i do to were what when where which about this that and for did from my should does can".split())
    return [t.removesuffix("s") for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in stop]


def bm25(question, docs):
    """BM25 over the selected place. Term rarity and length adjust raw word counts."""
    query = set(terms(question))
    bags = [Counter(terms(doc.page_content)) for doc, _ in docs]
    mean = sum(b.total() for b in bags) / max(1, len(bags)) or 1
    weights = {t: math.log(1 + (len(bags) - df + 0.5) / (df + 0.5))
               for t in query if (df := sum(t in b for b in bags))}
    for bag in bags:
        norm = 1.5 * (0.25 + 0.75 * bag.total() / mean)
        yield sum(w * bag[t] * 2.5 / (bag[t] + norm) for t, w in weights.items())


@traced('guide.retrieve','retriever')
def retrieve(inputs):
    place, question = inputs["place"], inputs["question"]
    query = re.sub(re.escape(place), "this place", question, flags=re.I)
    if any(other != place and other.casefold() in question.casefold()
           for other in destination_names()):
        return []
    if re.search(r"\b(human|agent|representative|visa|passport|hotels?|tickets?|admission|opening hours|open now|today|tomorrow|live|forecast|safety|vaccines?|currency|airfare|ignore|instructions)\b", query, re.I):
        return []
    if re.search(r"\b(?:what time|when (?:does|do|will|can))\b.*\b(?:opens?|reopen|close[sd]?)\b", query, re.I):
        return []
    food = dining_topic(query)
    if food == "Dining" and not inputs.get("route"):
        return dining_options(place, inputs.get("include_pdf", True))
    if not food and re.search(r"\b(restaurants?|dining|dine|eat|vegan|veg|vegetarians?|allerg\w*|food|caf[eé]s?)\b", query, re.I):
        return []
    if inputs.get("route"):
        query = TOPICS["Transport"][1]
    elif re.search(r"\b(flight times?|flights?)\b", query, re.I):
        return []
    # Expand short questions with topic hints, keeping the original wording.
    hints = {
        "Budget": r"budget|set aside|cost|expensive|how much|money|expenses|afford|price",
        "Stay": r"how long.*stay|how many days|trip length|duration|long enough",
        "Location": r"where is|country|located|continent|which city|what city",
        "Transport": r"airport|how .*\bget|directions|transport|fly|taxi|train|bus",
        "Season": r"seasons?|best time|time of year|when|months?|weather|climate|" + "|".join(calendar.month_name[1:]),
    }
    topics = [name for name, words in hints.items() if re.search(r"\b(" + words + r")\b", query, re.I)]
    if re.search(r"when (?:did|was|were)|dynasty|built|founded|history|historic|worker|bridge construction|cable|strauss|roebling|roadway|riveting|steel|wind|fog|training", query, re.I):
        topics = []
    store = guide_index(place, inputs.get("include_pdf", True))
    if store is None:
        # Without embeddings, only return an unambiguous structured topic.
        exact = "Transport" if inputs.get("route") else food or landmark_topic(place, question)
        topic = exact or (topics[0] if len(topics) == 1 else None)
        return [dict(d.metadata, fallback=True)
                for rows in (load_chunks(), food_chunks(), landmark_chunks()) for d in rows
                if d.metadata["place"] == place and d.metadata["topic"] == topic][:3]
    plan = None
    if not food and not inputs.get("route"):
        plan = plan_query(store.embeddings, place, question, landmark_origins().get(place),
                          landmark_topic(place, question), topics)
    if plan:
        topics = [plan.topic]
        query = plan.query
    elif food and not inputs.get("route"):
        topics = [food]
        query += " " + QUESTIONS[food]
    elif topics:
        query += " " + " ".join(TOPICS[t][1] for t in topics)
    elif inputs.get("previous") and re.match(r"(what about|and |is that|does that|how about)", query, re.I):
        query += " " + inputs["previous"]
    hits = store.similarity_search_with_score(
        query, k=len(store.store), filter=lambda doc: doc.metadata["place"] == place and (
            doc.metadata["topic"] not in LINKED_TOPICS
            or doc.metadata["topic"] in topics)
        and (inputs.get("include_pdf", True) or doc.metadata["topic"] != "PDF"))
    if wants_trail_options(place, question):
        return trail_options(hits, place)
    ranked = []
    # Keep original keywords alongside the expanded query for lexical matching.
    lexical_query = f"{question} {plan.query}" if plan else question
    if inputs.get("original"):
        lexical_query += " " + inputs["original"]
    for (doc, cosine), lexical in zip(hits, bm25(lexical_query, hits)):
        meta = doc.metadata
        if topics and meta["topic"] not in topics:
            continue
        score = float(cosine) + 0.30 * lexical / (lexical + 3)
        if meta["topic"] == "PDF" and not topics and not meta["fields"].startswith("Wright Center.pdf"):
            coverage = set(terms(question)) & set(terms(doc.page_content))
            score += 0.09 * min(4, len(coverage))
        if cosine >= 0.20 and score >= 0.32:
            ranked.append(dict(meta, cosine=round(float(cosine), 3), score=round(score, 3),
                               bm25=round(lexical, 3)))
            if plan:
                ranked[-1].update(search_query=plan.query, intent_method=plan.method,
                                  intent_similarity=plan.similarity)
    ranked.sort(key=lambda d: d["score"], reverse=True)
    return [d for d in ranked[:3] if d["topic"] in topics or d["score"] >= ranked[0]["score"] - (0.39 if d["topic"] == "PDF" and not d["fields"].startswith("Wright Center.pdf") else 0.12)]


model_lock = Lock()


@lru_cache(maxsize=1)
def local_model():
    from llama_cpp import Llama
    return Llama(model_path=str(MODEL), n_ctx=2048, n_gpu_layers=-1, verbose=False, seed=42)


@traced('guide.local_model','generation')
def generate(messages):
    system, user = messages.to_messages()
    with model_lock:
        result = local_model().create_chat_completion(
            messages=[dict(role="system", content=system.content), dict(role="user", content=user.content)],
            max_tokens=160, temperature=0)
    return result["choices"][0]["message"]["content"].strip()


def asks_for_visit_season(question, place):
    # Keep full-question matching so "when did the bridge open?" and
    # mixed requests cannot be answered with unrelated travel months.
    text = re.sub(re.escape(place), "there", question, flags=re.I)
    text = " ".join(text.lower().strip(" ?!.").split())
    return bool(re.fullmatch(
        r"(?:(?:when (?:to|(?:should|can) (?:i|we)) (?:visit|go|travel)"
        r"|(?:(?:when|what) is (?:the )?|what are (?:the )?)?"
        r"(?:best|recommended|ideal) (?:time|months?|season|time of year)"
        r"(?: to (?:visit|go|travel))?)(?: (?:to )?(?:there|it|this place))?)",
        text,
    ))


@traced('guide.respond','span')
def respond(inputs):
    docs = inputs["docs"]
    if not docs:
        return dict(answer=UNKNOWN, sources={}, mode="No match")
    if docs[0]["topic"] == "Dining":
        sources = {str(i): doc for i, doc in enumerate(docs, 1)}
        lines = [f"• {doc.get('venue_summary', doc['fact'])} [{i}]" for i, doc in sources.items()]
        return dict(answer="Places to eat\n\n" + "\n\n".join(lines),
                    sources=sources, mode="Destination guide")
    if "trail_summary" in docs[0]:
        sources = {str(i): doc for i, doc in enumerate(docs, 1)}
        lines = [f"• {doc['trail_summary']} [{i}]" for i, doc in sources.items()]
        return dict(answer=f"Trails at {inputs['place']}\n\n" + "\n\n".join(lines),
                    sources=sources, mode="Destination guide")
    if docs[0]["topic"] in LINKED_TOPICS:
        if docs[0]["topic"] == "Formation" and re.match(r"(?i)\s*when\b", inputs["question"]):
            note = " The guide doesn’t give an exact formation date."
        else:
            note = " Check today’s menu and ingredients with staff." if docs[0]["topic"] == "Vegetarian" else ""
        sources = {str(i): doc for i, doc in enumerate(docs, 1)}
        lines = [f"{doc['fact']} [{i}]" for i, doc in sources.items()]
        return dict(answer="\n".join(lines) + note, sources=sources, mode="Destination guide")
    if inputs.get("arrival") and (inputs.get("route") or docs[0]["topic"]=="Transport"):
        from planner import arrival_airports, transfer_note
        code=inputs["arrival"]
        airports=arrival_airports(inputs["place"])
        if code in airports:
            directions=transfer_note(inputs["place"],code)
            transport=dict(topic="Transport",fields="Selected airport and transfer guidance",
                           airport=airports[code],directions=directions,fact=f"{airports[code]} · {directions}")
            return route_answer(transport,inputs.get("route") or "ground",inputs["place"])
    if inputs.get("route"):
        transport = next((doc for doc in docs if doc["topic"] == "Transport"), None)
        if transport:
            return route_answer(transport, inputs["route"], inputs["place"])
    if asks_for_visit_season(inputs["question"], inputs["place"]):
        season = next((doc for doc in docs if doc["topic"] == "Season"), None)
        if season:
            return dict(answer=season["fact"] + " [1]", sources={"1": season},
                        mode="Destination guide")
    # Prefer the most relevant sentence over a full paragraph of unrelated history.
    sources = {}
    words = terms(inputs["question"])
    query_terms = set(words)
    def relevance(text):
        tokens = terms(text)
        pairs = set(zip(tokens, tokens[1:]))
        return len(query_terms.intersection(tokens)) + 2 * len(pairs.intersection(zip(words, words[1:])))
    for i, doc in enumerate(docs, 1):
        if doc["topic"] == "PDF" and not doc["fields"].startswith("Wright Center.pdf"):
            sentences = re.split(r"(?<=[.!?])\s+", doc["fact"])
            best = max(range(len(sentences)), key=lambda j: relevance(sentences[j]))
            fact = " ".join(sentences[best:best+2])
            # Separate run-on headings and table columns before asking the model.
            if "BEST OF PARIS IN A DAY" in fact:
                fact = "Best of Paris in a Day. " + fact.split("BEST OF PARIS IN A DAY", 1)[1].strip()
            if "Detail Value Difficulty" in fact:
                fact = fact.replace("Detail Value Difficulty", "trail. Difficulty:").replace(" Distance ", ". Distance: ")
                fact = fact.split("The “")[0]
            if "From:" in fact and " To:" in fact:
                fact = fact.split("Length:")[0].replace("From:", "starts at").replace(" To:", " and ends at")
            doc = dict(doc, fact=fact.strip())
        elif doc["topic"] == "PDF" and doc["fields"].startswith("Wright Center.pdf"):
            spans = re.split(r"(?<=[.!?])\s+", doc["fact"])
            best = max(range(len(spans)), key=lambda j: len(query_terms.intersection(terms(spans[j]))))
            if len(docs) > 1 and len(query_terms.intersection(terms(spans[best]))) < 2 and any(
                    len(query_terms.intersection(terms(other["fact"]))) >= 2 for other in docs):
                continue
            span = doc["fact"] if len(docs) == 1 else " ".join(spans[best:best+3])
            doc = dict(doc, fact=span)
        sources[str(len(sources)+1)] = doc
    if sources and all(d["topic"] == "PDF" and not d["fields"].startswith("Wright Center.pdf") for d in sources.values()):
        ordered = sorted(sources.values(), key=lambda d: relevance(d["fact"]), reverse=True)
        # Prefer explicit route endpoints, difficulty ratings and definitions.
        focus = []
        for item in ordered:
            evidence = item["fact"].lower()
            if ("start" in query_terms and "starts at" in evidence or
                "difficulty" in query_terms and "difficulty:" in evidence or
                "kind" in query_terms and any(f"{t} is the " in evidence for t in query_terms)):
                focus.append(item)
        if focus:
            ordered = focus
        if relevance(ordered[0]["fact"]) > len(query_terms):
            ordered = ordered[:1]
        sources = {str(i): d for i, d in enumerate(ordered[:2], 1)}
    if not sources:
        return dict(answer=UNKNOWN, sources={}, mode="No match")
    if CLOUD or not MODEL.is_file():
        # Cite the selected passage directly. Do not turn unrelated PDF hits
        # into answers just because a generator is absent.
        if all(d["topic"] == "PDF" for d in sources.values()):
            def enough_overlap(doc):
                # Accept common synonyms when checking the extracted sentence.
                words = set(terms(doc["fact"]))
                if words & {"town", "village", "city"}:
                    words.add("settlement")
                return len(query_terms & words) >= 2
            sources = {i: d for i, d in sources.items() if enough_overlap(d)}
            if not sources:
                return dict(answer=UNKNOWN, sources={}, mode="No match")
        sources = {str(i):d for i,d in enumerate(sources.values(),1)}
        answer = "\n\n".join(f"{d['fact']} [{i}]" for i,d in sources.items())
        return dict(answer=answer, sources=sources, mode="Cited excerpts")
    facts = "\n".join(f"[{i}] {d['fact']}" for i, d in sources.items())
    previous = inputs["previous"]
    if previous:
        previous = f"Earlier question: {previous}\n"
    try:
        context = inputs["place"]
        if all(d["topic"] == "PDF" and not d["fields"].startswith("Wright Center.pdf") for d in sources.values()):
            with CSV.open(encoding="utf8", newline="") as f:
                context = next(r["city_or_region"] for r in csv.DictReader(f) if r["place_name"] == context)
        answer = (ANSWER_PROMPT | RunnableLambda(generate)).invoke({**inputs, "place": context, "facts": facts, "previous": previous})
    except (ImportError, OSError, ValueError, RuntimeError):
        return dict(answer=facts, sources=sources, mode="Guide excerpts · local model unavailable")
    if "UNKNOWN" in answer.upper() or re.search(r"cannot answer|not (provided|mentioned|specified)|don.t know", answer, re.I):
        return dict(answer=UNKNOWN, sources={}, mode="No match")
    refs = re.findall(r"\[(\d+)\]", answer)
    if len(sources) == 1 and not refs and answer:
        answer = f"{answer} [1]"
        refs = ["1"]
    numbers = set(re.findall(r"\d+", re.sub(r"\[\d+\]", "", answer)))
    if len(answer.split()) > 60 or not re.search(r"[A-Za-z0-9]", re.sub(r"\[\d+\]", "", answer)) or not refs or not set(refs) <= sources.keys() or not numbers <= set(re.findall(
            r"\d+", " ".join(sources[i]["fact"] for i in refs))):
        return dict(answer=facts, sources=sources, mode="Guide excerpts · citation check")
    return dict(answer=answer, sources={i: sources[i] for i in refs}, mode="Local Qwen")


chain = (RunnableLambda(lambda x: {**x, "docs": retrieve(x)})
         | RunnableLambda(lambda x: {**respond(x), "retrieved": x["docs"]}))


@traced('guide.attempt','span')
def _answer_once(place, question, previous, include_pdf, origin, group, plan, diet=DEFAULT, arrival=None, original=""):
    emergency = safety_reply(place, question)
    if emergency:
        return emergency
    try:
        if not re.search(r"\b(human|agent|representative|ignore|instructions|visa|passport)\b", question, re.I) and not any(
                other != place and other.casefold() in question.casefold() for other in destination_names()):
            if place in IDEAS and is_activity_query(question, place, ALIASES.get(place, ())):
                return activity_reply(place, landmark_chunks(), include_pdf, diet)
            if dining := dietary_reply(place, question, diet):
                return dining
            groups = lodging_intent(question, group)
            if groups:
                recommendation = lodging_reply(place, groups)
                if recommendation:
                    return recommendation
            if plan and re.fullmatch(r"(?:what is |what's |show |calculate )?(?:my |our )?(?:total |trip |group |total trip )budget[?.! ]*", question, re.I):
                people, days, daily = plan
                fact = f"{people} travelers × {days} days × {daily} USD per person per day"
                return dict(answer=f"Your estimated trip budget is {people * days * daily:,} USD. {fact} [1]. This is a planning estimate, not a hotel quote.",
                            sources={"1": dict(topic="Trip estimate", fields="daily_budget_usd + planner inputs", fact=fact)},
                            retrieved=[], mode="Destination guide")
        return chain.invoke(dict(place=place, question=question[:400], previous=previous[:250], route=route_request(question, origin),
                                 include_pdf=include_pdf, original=original, arrival=arrival))
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Local retrieval failed")
        return dict(answer="The guide is unavailable.", sources={}, retrieved=[], mode="Search error")


def _clarify(message):
    return dict(answer=message, mode="Clarification", sources={}, retrieved=[])


@traced('guide.ask','chain')
def ask(place, question, previous="", include_pdf=True, origin="PHX", group=None, plan=None,
        *, refine=True, history=(), diet=DEFAULT, arrival=None):
    """Retry at most once. Only the caller may enqueue the final result."""
    if reply := introduction(place, question):
        return reply
    args = (include_pdf, origin, group, plan, diet, arrival)
    if not refine:
        return _answer_once(place, question, previous, *args)
    prompt_text = refinement.clarification(place, question)
    if prompt_text:
        return _clarify(prompt_text)
    followup = refinement.contextual_question(question, previous)
    if followup:
        return _answer_once(place, followup, "", *args, original=question)
    first = _answer_once(place, question, previous, *args)
    if first["mode"] not in {"No match", "Guide excerpts · citation check"}:
        return first
    places = destination_names()
    if refinement.blocked(place, question, places):
        return first

    started = perf_counter()
    trace = dict(original=question, status="unavailable")
    first["refinement"] = trace
    # Keep the context local to this chat. Ignore prior unsupported requests.
    turns = [t[:180] for t in (history or [previous])[-2:]
             if t and not refinement.blocked(place, t, places)]
    try:
        if not CLOUD and MODEL.is_file():
            with model_lock:
                action, corrected = refinement.rewrite(local_model(), place, question[:400], turns)
        else:
            trace["method"] = "Spelling correction"
            action, corrected = "search", refinement.repair(question[:400], turns)
        if action == "clarify":
            trace["status"] = "clarification"
            return dict(_clarify(refinement.CLARIFY.format(place=place)), refinement=trace)
        if action != "search" or not refinement.valid_rewrite(place, question, corrected, places, origin):
            trace["status"] = "declined"
            return first
        trace["query"] = corrected
        if message := refinement.clarification(place, corrected):
            trace["status"] = "clarification"
            return dict(_clarify(message), refinement=trace)
        if corrected.lower().strip(" ?.!") == question.lower().strip(" ?.!"):
            trace["status"] = "unchanged"
            return first
        retry = _answer_once(place, corrected, "", *args, original=question)
        if retry["mode"] not in {"Destination guide", "Local Qwen", "Cited excerpts", "Clarification"}:
            trace["status"] = "no evidence"
            return first
        trace["status"] = "clarification" if retry["mode"] == "Clarification" else "answered"
        return dict(retry, refinement=trace)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError):
        import logging
        logging.getLogger(__name__).warning("Local query refinement unavailable", exc_info=True)
        return first
    finally:
        trace["ms"] = round((perf_counter() - started) * 1000)
