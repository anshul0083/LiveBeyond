"""Bounded process cache with an optional encrypted Upstash REST backend."""
import asyncio
from collections import Counter, OrderedDict
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import time
import httpx

TTL={'google_flights':600,'google_hotels':900,'skyscanner_car_rental':1800,
     'skyscanner_autocomplete':1800,'weather':3600}
LOCAL=OrderedDict()
stats=Counter()
cooldown=0

def configure():
    try:
        from cryptography.fernet import Fernet
        cfg=json.loads((Path.home()/'.config/livebeyond-v32/redis.json').read_text())
        if not re.fullmatch(r'https://[a-z0-9-]+\.upstash\.io',cfg['url']):return None
        return cfg['url'],cfg['token'],Fernet(cfg['secret']),cfg['secret'].encode()
    except (ImportError,OSError,KeyError,ValueError,TypeError):
        return None

remote=configure()

def key(kind,params):
    text=json.dumps([kind,params],sort_keys=True,separators=(',',':')).encode()
    return 'lb32:v1:'+hmac.new(remote[3] if remote else b'local',text,hashlib.sha256).hexdigest()

def remember(k,expiry,data):
    LOCAL[k]=(expiry,data)
    LOCAL.move_to_end(k)
    if len(LOCAL)>40: LOCAL.popitem(last=False)

async def command(*args):
    global cooldown
    if not remote or time.monotonic()<cooldown:return None
    start=time.monotonic()
    stats['commands']+=1
    try:
        async with asyncio.timeout(1.25), httpx.AsyncClient(timeout=1.15,trust_env=False) as client:
            result=await client.post(remote[0],headers={'Authorization':'Bearer '+remote[1]},json=args)
            if result.status_code!=200:raise ValueError()
            return result.json()['result']
    except (TimeoutError,httpx.HTTPError,ValueError,TypeError,KeyError,OSError):
        cooldown=time.monotonic()+60
        stats['errors']+=1
        return None
    finally:
        stats['elapsed_ms']+=round((time.monotonic()-start)*1000)

async def get(kind,params):
    k=key(kind,params)
    if k in LOCAL:
        expiry,value=LOCAL[k]
        if expiry>time.time():
            LOCAL.move_to_end(k)
            stats['local_hits']+=1
            return expiry,value
        del LOCAL[k]
    raw=await command('GET',k)
    if raw and remote:
        try:
            name,expiry,value=json.loads(remote[2].decrypt(raw.encode()))
            now=time.time()
            if name==k and now<expiry<=now+TTL[kind] and isinstance(value,dict):
                remember(k,expiry,value)
                stats['redis_hits']+=1
                return expiry,value
        except Exception:
            stats['invalid_entries']+=1
    stats['misses']+=1
    return None

async def put(kind,params,value):
    expiry=time.time()+TTL[kind]
    k=key(kind,params)
    remember(k,expiry,value)
    if remote:
        payload=json.dumps([k,expiry,value],separators=(',',':')).encode()
        if len(payload)<250000:
            encrypted=remote[2].encrypt(payload).decode()
            if await command('SET',k,encrypted,'EX',TTL[kind])=='OK':stats['writes']+=1
    return expiry

def metrics():
    return dict(configured=bool(remote),local_entries=len(LOCAL),local_hits=stats['local_hits'],
                redis_hits=stats['redis_hits'],misses=stats['misses'],errors=stats['errors'],
                writes=stats['writes'],provider_reads_avoided=stats['local_hits']+stats['redis_hits'],
                commands=stats['commands'],mean_redis_ms=round(stats['elapsed_ms']/max(1,stats['commands']),1),
                cooldown=time.monotonic()<cooldown)
