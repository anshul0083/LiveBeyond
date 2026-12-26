"""Private operator CLI. Run python support.py list or python support.py reply ID."""
import argparse
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3
import os
import psycopg
from psycopg.rows import dict_row
from contextlib import contextmanager

REMOTE = os.environ.get("LIVEBEYOND_DATABASE_URL")
DB = REMOTE or Path(__file__).parent / ".support/cloud.sqlite3"
DB_ERRORS = (psycopg.Error, sqlite3.Error, OSError)


@contextmanager
def connect(path):
    # Test suites always provide their own SQLite path, even on a configured host.
    if REMOTE and path == REMOTE:
        with psycopg.connect(REMOTE, row_factory=dict_row, connect_timeout=5) as pg:
            pg.execute("""CREATE TABLE IF NOT EXISTS livebeyond_tickets (
                id TEXT PRIMARY KEY, place TEXT, question TEXT, reason TEXT,
                created TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP, reply TEXT, answered TIMESTAMPTZ)""")
            def execute(sql, args=()):
                return pg.execute(sql.replace("tickets", "livebeyond_tickets").replace("?", "%s"), args)
            yield execute
        return
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    with closing(db), db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS tickets (
            id TEXT PRIMARY KEY, place TEXT, question TEXT, reason TEXT,
            created TEXT DEFAULT CURRENT_TIMESTAMP, reply TEXT, answered TEXT)""")
        yield db.execute


def enqueue(place, question, reason, path=DB):
    ticket = secrets.token_hex(12)
    with connect(path) as execute:
        execute("INSERT INTO tickets (id,place,question,reason) VALUES (?,?,?,?)",
                   (ticket, place, question, reason))
    return ticket


def lookup(ticket, path=DB):
    with connect(path) as execute:
        return execute("SELECT * FROM tickets WHERE id=?", (ticket,)).fetchone()


def respond(ticket, message, path=DB):
    if not message.strip():
        raise ValueError("A reply is required.")
    with connect(path) as execute:
        count = execute("UPDATE tickets SET reply=?,answered=CURRENT_TIMESTAMP "
                           "WHERE id=? AND reply IS NULL", (message.strip(), ticket)).rowcount
        if not count:
            raise ValueError("Ticket unknown or already answered.")


def handle(place, question, result, path=DB):
    if result["mode"] not in {"Local Qwen", "Destination guide", "Cited excerpts", "Clarification"}:
        try:
            result["ticket"] = enqueue(place, question, result["mode"], path)
        except DB_ERRORS:
            result["inbox_unavailable"] = True
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    commands.add_parser("reply").add_argument("ticket")
    args = cli.parse_args()
    if args.action == "list":
        with connect(DB) as execute:
            for item in execute("SELECT * FROM tickets WHERE reply IS NULL ORDER BY created"):
                print(item["id"], item["created"], item["place"], item["reason"], repr(item["question"]))
    else:
        respond(args.ticket, input("Reply to traveler > "))
        print("Reply saved.")
