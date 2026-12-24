"""Private operator CLI. Run python support.py list or python support.py reply ID."""
import argparse
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3

DB = Path(__file__).parent / ".support/inbox.sqlite3"


def connect(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY, place TEXT, question TEXT, reason TEXT,
        created TEXT DEFAULT CURRENT_TIMESTAMP, reply TEXT, answered TEXT)""")
    return db


def enqueue(place, question, reason, path=DB):
    ticket = secrets.token_hex(12)
    with closing(connect(path)) as db, db:
        db.execute("INSERT INTO tickets (id,place,question,reason) VALUES (?,?,?,?)",
                   (ticket, place, question, reason))
    return ticket


def lookup(ticket, path=DB):
    with closing(connect(path)) as db:
        return db.execute("SELECT * FROM tickets WHERE id=?", (ticket,)).fetchone()


def respond(ticket, message, path=DB):
    if not message.strip():
        raise ValueError("A reply is required.")
    with closing(connect(path)) as db, db:
        count = db.execute("UPDATE tickets SET reply=?,answered=CURRENT_TIMESTAMP "
                           "WHERE id=? AND reply IS NULL", (message.strip(), ticket)).rowcount
        if not count:
            raise ValueError("Ticket unknown or already answered.")


def handle(place, question, result, path=DB):
    if result["mode"] not in {"Local Qwen", "Destination guide", "Clarification"}:
        result["ticket"] = enqueue(place, question, result["mode"], path)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    commands.add_parser("reply").add_argument("ticket")
    args = cli.parse_args()
    if args.action == "list":
        with closing(connect(DB)) as db:
            for item in db.execute("SELECT * FROM tickets WHERE reply IS NULL ORDER BY created"):
                print(item["id"], item["created"], item["place"], item["reason"], repr(item["question"]))
    else:
        respond(args.ticket, input("Reply to traveler > "))
        print("Reply saved.")
