"""Phase 1. A private browser capability scopes saved trips until login is available."""
import hashlib, os
from pathlib import Path
from contextlib import contextmanager
import psycopg
from psycopg.types.json import Jsonb
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder

@contextmanager
def database():
    dsn=os.getenv('LIVEBEYOND_DATABASE_URL')
    local=dict(host=str(Path(__file__).resolve().parent/'.pg-data'),port=55432,
               user='livebeyond',dbname='postgres')
    try:
        with psycopg.connect(dsn or '',connect_timeout=4,prepare_threshold=None,
                             **({} if dsn else local)) as conn:
            yield conn
    except psycopg.Error:
        raise HTTPException(503,'Trip storage unavailable. Retry when the database is running.') from None

def initialize():
    with database() as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS lb_private')
        db.execute('''CREATE TABLE IF NOT EXISTS lb_private.trips(
            id text PRIMARY KEY, owner text NOT NULL, version integer NOT NULL,
            payload jsonb NOT NULL, updated timestamptz NOT NULL DEFAULT now())''')
        db.execute('''CREATE TABLE IF NOT EXISTS lb_private.bookings(
            id text PRIMARY KEY, trip_id text REFERENCES lb_private.trips ON DELETE CASCADE,
            service text NOT NULL, quote jsonb NOT NULL, UNIQUE(trip_id,service))''')
        db.execute('CREATE INDEX IF NOT EXISTS trip_owner ON lb_private.trips(owner,updated)')

def owner(device):
    return hashlib.sha256(device.encode()).hexdigest()

def save(device,entry):
    snap=entry['trip']['snapshot']
    tid,version=snap['tripId'],snap['version']
    with database() as db:
        row=db.execute('SELECT version,payload FROM lb_private.trips WHERE id=%s AND owner=%s FOR UPDATE',
                       (tid,owner(device))).fetchone()
        if row and row[1]['snapshot']['saveId']==snap['saveId']:return row[1]
        if (row[0] if row else 0)!=version-1:
            raise HTTPException(409,'Trip changed or was deleted. Reopen My trips before adding a service.')
        if row:
            db.execute('UPDATE lb_private.trips SET version=%s,payload=%s,updated=now() WHERE id=%s',
                       (version,Jsonb(entry['trip']),tid))
        else:
            db.execute('INSERT INTO lb_private.trips(id,owner,version,payload) VALUES (%s,%s,%s,%s)',
                       (tid,owner(device),version,Jsonb(entry['trip'])))
        # Delete only superseded simulation rows, in the same transaction as the version check.
        db.execute('DELETE FROM lb_private.bookings WHERE trip_id=%s AND NOT (id=ANY(%s::text[]))',
                   (tid,list(snap['bookingIds'].values())))
        for service,quote in entry['new'].items():
            db.execute('INSERT INTO lb_private.bookings(id,trip_id,service,quote) VALUES (%s,%s,%s,%s) ON CONFLICT (trip_id,service) DO NOTHING',
                       (snap['bookingIds'][service],tid,service,Jsonb(jsonable_encoder(quote))))
    return entry['trip']

def listing(device):
    with database() as db:
        return [row[0] for row in db.execute('SELECT payload FROM lb_private.trips WHERE owner=%s ORDER BY updated DESC',(owner(device),))]

def remove(device,tid,version):
    with database() as db:
        if not db.execute('DELETE FROM lb_private.trips WHERE owner=%s AND id=%s AND version=%s',
                          (owner(device),tid,version)).rowcount:
            raise HTTPException(409,'Trip changed. Reload My trips.')

def load(device,tid,version):
    with database() as db:
        row=db.execute('SELECT payload FROM lb_private.trips WHERE owner=%s AND id=%s AND version=%s FOR SHARE',
                       (owner(device),tid,version)).fetchone()
        if not row:raise HTTPException(409,'Trip unavailable or changed. Reload My trips.')
        return row[0],dict(db.execute('SELECT service,quote FROM lb_private.bookings WHERE trip_id=%s',(tid,)).fetchall())

