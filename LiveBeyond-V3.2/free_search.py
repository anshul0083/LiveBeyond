"""Free-plan access for the local, single-process preview."""
import os, tomllib, asyncio, time
from pathlib import Path
from datetime import date
import httpx

def credential():
    key=os.getenv('SERPAPI_KEY','').strip()
    if key:return key
    root=Path(__file__).resolve().parent
    for folder in (root,root.parent/'LiveBeyond-V3'):
        try:
            with (folder/'.streamlit/secrets.toml').open('rb') as f:
                key=tomllib.load(f).get('SERPAPI_KEY','').strip()
                if key:return key
        except (OSError,ValueError,AttributeError):pass
    return None

async def account(key):
    async with asyncio.timeout(3), httpx.AsyncHTTPTransport(retries=0) as transport:
        req=httpx.Request('GET','https://serpapi.com/account.json',params={'api_key':key},
                          extensions={'timeout':httpx.Timeout(2.8).as_dict()})
        res=await transport.handle_async_request(req)
        try:
            if res.status_code!=200:raise ValueError('Account check failed')
            await res.aread()
            raw=res.json()
            return {k:raw.get(k) for k in ('account_status','plan_id','plan_name','plan_monthly_price',
                'plan_renewal_date','searches_per_month','plan_searches_left','this_month_usage')}
        finally:await res.aclose()

import sqlite3
import json
from contextlib import closing
from v3_eval.call_guard import CallGuard

DB=Path(__file__).with_name('.free-usage.sqlite')
import cache32
CACHE=cache32.LOCAL

class Blocked(Exception):
    pass

def reserve(info,db):
    if (info.get('account_status')!='Active' or info.get('plan_id')!='free'
            or type(info.get('plan_monthly_price')) not in (int,float)
            or info['plan_monthly_price']!=0):
        raise Blocked()
    renewal=info['plan_renewal_date']
    if date.fromisoformat(renewal)<=date.today():raise Blocked()
    limit,left,usage=(info[k] for k in ('searches_per_month','plan_searches_left','this_month_usage'))
    if any(type(x) is not int or x<0 for x in (limit,left,usage)) or left>limit:raise Blocked()
    with closing(sqlite3.connect(db,timeout=.25)) as con,con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('CREATE TABLE IF NOT EXISTS usage (cycle TEXT PRIMARY KEY, used INTEGER NOT NULL)')
        row=con.execute('SELECT used FROM usage WHERE cycle=?',(renewal,)).fetchone()
        used=max(usage,limit-left,row[0] if row else 0)
        if used>=min(200,limit-50):raise Blocked()
        con.execute('INSERT OR REPLACE INTO usage VALUES (?,?)',(renewal,used+1))

class FreeGuard(CallGuard):
    """Every outbound travel request must pass here, including returns and rentals."""
    def __init__(self,key):
        super().__init__(limit=6,steps=24)
        self.key=key
        self.blocked=False
        self.hits=0
        self.expiry=time.time()+1800

    async def read_async(self,operation,normalized_args,fetch,**kwargs):
        async def guarded(timeout):
            if self.blocked:raise Blocked()
            cached=await cache32.get(operation,normalized_args)
            if cached:
                expiry,result=cached
                self.expiry=min(self.expiry,expiry)
                self.hits+=1
                return result
            try:
                if not self.key:raise Blocked()
                info=await account(self.key)
                # Another branch may have closed the live search while we waited.
                if self.blocked:raise Blocked()
                reserve(info,DB)
            except Exception:
                self.blocked=True
                raise Blocked() from None
            result=await fetch(timeout)
            try:
                safe=compact(operation,result)
                if any(v for k,v in safe.items() if k!='search_parameters'):
                    expiry=await cache32.put(operation,normalized_args,safe)
                    self.expiry=min(self.expiry,expiry)
            except (TypeError,KeyError,ValueError,AttributeError):
                pass
            return result
        return await super().read_async(operation,normalized_args,guarded,**kwargs)

def compact(kind,result):
    """Only fields consumed by the V3 offer parser. Never persist account or search metadata."""
    def fields(obj,names):
        return {name:obj[name] for name in names.split() if name in obj}
    data={'search_parameters':fields(result.get('search_parameters',{}),'currency')}
    if kind=='google_hotels':
        data['properties']=[dict(fields(x,'name overall_rating'),total_rate=fields(x.get('total_rate') or {},'extracted_lowest extracted_after_taxes_fees')) for x in result.get('properties') or []]
    elif kind=='skyscanner_autocomplete':
        data['suggestions']=[fields(x,'type id code name') for x in result.get('suggestions') or []]
    elif kind=='skyscanner_car_rental':
        data['cars']=[fields(x,'name supplier extracted_price seats transmission') for x in result.get('cars') or []]
    elif kind=='google_flights':
        for group in ('best_flights','other_flights'):
            data[group]=[]
            for item in result.get(group) or []:
                flight=fields(item,'departure_token type total_duration price')
                flight['flights']=[]
                for leg in item.get('flights') or []:
                    entry=fields(leg,'airline flight_number')
                    for airport in ('departure_airport','arrival_airport'):
                        entry[airport]=fields(leg.get(airport) or {},'id time')
                    flight['flights'].append(entry)
                data[group].append(flight)
    return data
