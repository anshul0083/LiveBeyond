"""Check cloud fallback, asset validation, and ticket failure behavior."""
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from io import BytesIO
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import support
import travel_rag as rag
import cloud_assets as assets

with TemporaryDirectory() as folder:
    path = Path(folder) / "example"
    digest = sha256(b"passage").hexdigest()
    with patch("cloud_assets.urlopen", return_value=BytesIO(b"other")):
        assert not assets.ensure(path, "https://example.org", digest)
        assert not path.exists()
    path = path.with_name("concurrent")
    with patch("cloud_assets.urlopen", return_value=BytesIO(b"passage")) as get:
        with ThreadPoolExecutor(3) as pool:
            assert all(pool.map(lambda _: assets.ensure(path, "https://example.org", digest), range(3)))
        assert get.call_count == 1
    with patch("cloud_assets.encoder_ready", return_value=False):
        assert "October" in rag.ask("Taj Mahal", "When to visit?")["answer"]
        assert rag.ask("Taj Mahal", "Where did that person go?")["mode"] == "No match"
    with patch("cloud_assets.prepare_place", return_value=()):
        assert "Shah Jahan" in rag.ask("Taj Mahal", "Who built it?")["answer"]
    with patch("support.enqueue", side_effect=sqlite3.OperationalError("offline")):
        assert support.handle("Santorini", "human", {"mode":"No match"})["inbox_unavailable"]
    db = Path(folder) / "review.db"
    result = support.handle("Santorini", "human", {"mode":"No match"}, db)
    support.respond(result["ticket"], "Reply", db)
    assert support.lookup(result["ticket"], db)["reply"] == "Reply"
print("Cloud fallback, checksum, concurrent cache and local ticket checks passed.")
