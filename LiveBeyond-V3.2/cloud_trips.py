"""Temporary, versioned practice trips for one Community Cloud process."""
import hashlib
import json
from threading import RLock
from collections import OrderedDict
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder

_lock = RLock()
_rows = OrderedDict()


def owner(device):
    return hashlib.sha256(device.encode()).hexdigest()


def load(device, tid, version):
    with _lock:
        row = _rows.get((owner(device), tid))
        if not row or row[0]['snapshot']['version'] != version:
            raise HTTPException(409, 'Demo trip expired or changed. Refresh My trips.')
        return json.loads(json.dumps(row))


def save(device, entry):
    snap = entry['trip']['snapshot']
    key = (owner(device), snap['tripId'])
    with _lock:
        old = _rows.get(key)
        if old and old[0]['snapshot']['saveId'] == snap['saveId']:
            return old[0]
        if (old[0]['snapshot']['version'] if old else 0) != snap['version'] - 1:
            raise HTTPException(409, 'Demo trip expired or changed. Refresh My trips.')
        _rows[key] = jsonable_encoder([entry['trip'], entry['quotes']])
        _rows.move_to_end(key)
        while len(_rows) > 200:
            _rows.popitem(last=False)
        return _rows[key][0]


def listing(device):
    who = owner(device)
    with _lock:
        return [v[0] for (user, _), v in reversed(_rows.items()) if user == who]


def remove(device, tid, version):
    with _lock:
        load(device, tid, version)
        del _rows[owner(device), tid]
