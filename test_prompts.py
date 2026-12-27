"""Check prompt wiring and assistant introductions without inference or ticket writes."""
from unittest.mock import patch
from prompts import ANSWER_PROMPT, REFINEMENT_SYSTEM
from travel_rag import ask
import support

system, user = ANSWER_PROMPT.format_messages(
    place="Moraine Lake", facts="[1] Rockpile", previous="", question="Which trail?")
assert "LiveBeyond" in system.content and "AI-powered travel assistant" in system.content
assert "[1] Rockpile" in system.content and "UNKNOWN" in system.content
assert "Which trail?" in user.content
assert "Never answer" in REFINEMENT_SYSTEM
with patch("support.enqueue", side_effect=AssertionError("Unexpected ticket")):
    for question in ("Who are you?", "What is LiveBeyond?", "What can you do?"):
        result = support.handle("Moraine Lake", question, ask("Moraine Lake", question))
        assert "AI-powered travel assistant" in result["answer"]
        assert "Moraine Lake" in result["answer"] and not result["sources"]
assert ask("Moraine Lake", "Who are you? Can I speak to a human?")["mode"] == "No match"
print("Prompt and introduction checks passed")
