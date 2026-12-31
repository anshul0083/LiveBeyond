"""Local V3.2 adapter. The V3 directory is read-only and never served."""
import sys,time,secrets,asyncio,calendar
from functools import lru_cache
from pathlib import Path
from datetime import date,timedelta
from urllib.parse import urlsplit
from fastapi import FastAPI,HTTPException,Body
from fastapi.responses import FileResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field, StrictBool
root=Path(__file__).resolve().parent.parent/'LiveBeyond-V3'
sys.path.insert(0,str(root))
from planner import flight_link,PLACES,arrival_airports,airport_distance,transfer_note,build,CURRENCIES
from choices import hotel_dates,rental_conflicts
from lodging import STAY_OPTIONS
from routes import airport_data
from dietary import PREFERENCES
from travel_rag import ask
import live_search,observability
import free_search,cache32
import os
cloud_demo = os.getenv('LIVEBEYOND_STREAMLIT') == '1'
key = None if cloud_demo else free_search.credential()
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1'])
names=list(PLACES)

@app.get('/cache-metrics')
def cache_metrics():
    return cache32.metrics()

@app.get('/photo/{i}')
def photo(i:int):
    if not 0<=i<len(names):raise HTTPException(404)
    path=Path(urlsplit(PLACES[names[i]]['image_url']).path).name
    return FileResponse(root/'photos'/(path+'.jpg'),headers={'Cache-Control':'public, max-age=86400'})

@lru_cache(maxsize=1)
def destination_rows(day):
    rows=[]
    for i,p in enumerate(names):
        r=PLACES[p]
        rows.append(dict(id=i,name=p,city=r['city_or_region'],country=r['country'],region=r['continent'],
            months=r['best_months'].split(','),notes=r['season_notes'],daily=int(r['daily_budget_usd']),
            days=int(r['ideal_trip_days']),airports=[dict(code=c,name=n,km=airport_distance(p,c),transfer=transfer_note(p,c)) for c,n in arrival_airports(p).items()]))
    return rows

@app.get('/places')
def places():
    return dict(airlines={code:item[0] for code,item in CARRIERS.items()},places=destination_rows(int(time.time()//86400)),parties=STAY_OPTIONS,diets=PREFERENCES,currencies=CURRENCIES,live=bool(key))

@app.get('/airports')
def airports(q:str=''):
    q=q.strip().lower()
    data=airport_data()
    codes=['PHX','JFK','LAX','SFO','BOM','DEL','LHR'] if not q else sorted(
        [c for c,x in data.items() if q in f"{c} {x['city']} {x['name']}".lower()],key=lambda c:(c.lower()!=q,not c.lower().startswith(q)))[:25]
    return [dict(code=c,city=data[c]['city'],name=data[c]['name']) for c in codes]

from typing import Literal
class Trip(BaseModel):
    place:str
    origin:str
    airport:str
    start:date
    days:int=Field(ge=2,le=7)
    people:int=Field(ge=1,le=12)
    party:str
    diet:str
    currency:str
    budget:float|None=None
    include_weather:StrictBool=False
    flex_days:Literal[0,1,3,7]=0
    airlines:list[str]=Field(default_factory=list,max_length=7)
    flight:bool=True
    hotel:bool=True
    departure:Literal["flexible","morning","afternoon","evening","late night"]="flexible"
    min_rating:Literal[0,3,4,4.5,5]=0
    reserve:float=Field(default=0,ge=0,lt=1e12,allow_inf_nan=False)
    car:bool=False
    pickup:date|None=None
    dropoff:date|None=None
    pickup_time:str='10:00'
    dropoff_time:str='10:00'
    choices:dict[str,str]={}
    one_way:bool=False

    def state(self):
        if self.start<date.today() or self.currency not in CURRENCIES:
            raise HTTPException(400,'Check the trip date and currency.')
        state=self.model_dump(exclude_none=True,exclude={'choices','one_way'})
        state['choices']={}
        for service,ref in self.choices.items():
            quote=quotes.get(ref)
            if not quote or quote[0]!=service or quote[1]['expires']<=time.time():
                raise HTTPException(409,'A quote expired. Remove it and search again.')
            if quote[1].get('departure_token'):raise HTTPException(400,'Select a return flight.')
            state['choices'][service]=quote[1]
        try:return build(state)[0]
        except ValueError as e:raise HTTPException(400,str(e)) from None

quotes={}
cache={}
@app.post('/plan')
def plan(t:Trip):
    s=t.state()
    issues,first,last=rental_conflicts(s) if t.car else ([],None,None)
    suggestion=None
    if issues and first<last and t.start<=first.date()<=last.date()<=t.start+timedelta(days=t.days-1):
        suggestion=dict(pickup=first.date(),dropoff=last.date(),pickup_time=first.strftime('%H:%M'),dropoff_time=last.strftime('%H:%M'))
    return dict(flightLinks=[flight_link(s,False),flight_link(s,True)],days=s['itinerary'],hotel=s['lodging'],links=s['links'],total=s.get('selected_total'),issues=s['review_issues'],
                dates=hotel_dates(s),conflicts=issues,suggestion=suggestion,checked=s['checked'])

def public(item):
    return {k:item[k] for k in ('name','amount','detail','return_name','return_detail','one_way','expires') if k in item}

@app.post('/search')
async def search(t:Trip,kind:str,outbound:str=''):
    raise HTTPException(410,'Use the guarded itinerary planner for travel searches.')

@app.post('/guide')
def guide(t:Trip,question:str=Body(max_length=400)):
    if t.place not in PLACES or t.airport not in arrival_airports(t.place) or t.origin not in airport_data():
        raise HTTPException(400,'Check the trip details.')
    result=ask(t.place,question,origin=t.origin,arrival=t.airport,group=t.party,diet=t.diet)
    return dict(answer=result['answer'],sources=[dict(title=d.get('fields') or d.get('topic'),url=d.get('url','')) for d in result.get('sources',{}).values()])

@app.post('/confirm')
def confirm(t:Trip):
    s=t.state()
    if not s['checked']:raise HTTPException(409,'Resolve the issues before continuing.')
    with observability.step('traveler.confirm'):
        return s['links']

from pydantic import StrictBool
import trip_weather
from agent32 import propose,group_cost,CARRIERS
from v3_eval.call_guard import StopCalls

class Request32(BaseModel):
    trip: Trip
    mode: Literal['live','demo','recovery']
    priority: Literal['low cost','convenience','best value']
    nearby: StrictBool=False

class Decision(BaseModel):
    ticket: str
    approve: StrictBool

if cloud_demo:
    import cloud_trips as journeys
else:
    import journeys
from fastapi.encoders import jsonable_encoder
from contextlib import asynccontextmanager
@asynccontextmanager
async def lifespan(_):
    if not cloud_demo: journeys.initialize()
    yield
app.router.lifespan_context=lifespan

pending={}
approved={}

running=asyncio.Lock()

@app.post('/agent')
async def agent(req:Request32):
    return await plan_request(req)

async def plan_request(req,editing=None):
    from planner import supervisor,budget_check
    if req.mode=='live' and not key: raise HTTPException(503,'Live search is unavailable.')
    if running.locked():raise HTTPException(429,'A planning run is active. Please wait.')
    t=req.trip
    if t.choices or t.start<date.today() or t.currency not in CURRENCIES or (t.budget is not None and not 0<t.budget<1e12):
        raise HTTPException(400,'Start a fresh trip with valid dates, budget and currency.')
    s=t.model_dump(exclude_none=True)
    if set(t.airlines)-CARRIERS.keys() or len(set(t.airlines))!=len(t.airlines):
        raise HTTPException(400,'Choose distinct airlines from the list.')
    if not t.flight:s['airlines']=[]
    if t.flight and t.origin==t.airport:
        raise HTTPException(400,'Choose a different departure airport or skip flights.')
    if round(t.reserve,0 if t.currency=='JPY' else 2)!=t.reserve:
        raise HTTPException(400,'Check the decimal places in the allowance.')
    if t.car:
        s.setdefault('pickup',t.start)
        s.setdefault('dropoff',t.start+timedelta(days=t.days-1))
    try:
        supervisor(s)
        budget_check(s)
    except (KeyError,ValueError,TypeError):raise HTTPException(400,'Check your airports, party, diet and rental dates.') from None
    async with running:
        weather=None
        try:
            async with asyncio.timeout(20):
                if t.include_weather:
                    weather=asyncio.create_task(trip_weather.forecast(PLACES[t.place],t.start,t.flex_days))
                mode=req.mode
                try:
                    report=await propose(s,mode,req.priority,req.nearby,key)
                except free_search.Blocked:
                    mode='demo'
                    report=await propose(s,mode,req.priority,req.nearby,None)
                    report['fallback']='Live search stopped to protect your free allowance. All prices below are simulated.'
                if weather:
                    report['weather']=await weather
                    if report.get('alternative'):
                        report['alternative']['weather']=report['weather']
        except (TimeoutError,StopCalls):raise HTTPException(504,'Planning stopped at its limit. Try fewer services.') from None
        except Exception:raise HTTPException(503,'The local planner could not finish. Try again or change your preferences.') from None
        finally:
            if weather and not weather.done():weather.cancel()
    if editing:
        if req.mode=='live' and mode!='live':
            raise HTTPException(409,'Live quotes unavailable. Your original estimate is unchanged.')
        for item in (report,report.get('alternative')):
            if item is not None:
                item.update(editing)
        # Preserve current selections when reopening the same itinerary.
        if editing['quick']:
            report['trip']['include_weather']=editing['include_weather']
            report['weather']=editing['saved_weather'] or {}
        if editing['restore']:
            locks={}
            for service,options in report['inventory'].items():
                if service not in editing['restore']:continue
                for i,q in enumerate(options):
                    if same_offer(q,editing['previous'].get(service)):
                        locks[service]=i
                        break
            if locks:
                try:
                    state,_,_=optimize.compare(report['trip'],report['inventory'],locks,report['priority'])
                    report.update(trip=state,locks=locks,plan=build(state)[0])
                except ValueError:
                    raise HTTPException(409,'The old choices no longer fit. Edit trip details to replan.') from None
    return publish(report,mode)

def same_offer(a,b):
    if not a or not b:return False
    return all(jsonable_encoder(a.get(k))==jsonable_encoder(b.get(k))
               for k in ('name','return_name','amount','currency','evidence'))

from decimal import Decimal
import optimize
from threading import RLock
lock=RLock()

def publish(report,mode):
    state,plan=report['trip'],report['plan']
    issues=report['gaps']+list(plan['review_issues'])
    total=sum((Decimal(v['amount']) for v in state['choices'].values()),Decimal(str(state['reserve'])))
    over=total-Decimal(str(state.get('budget','Infinity')))
    issues.extend(optimize.misses(state,report['locks']))
    suggestion=None
    if not issues or (over>0 and not report['gaps'] and not optimize.misses(state,report['locks'])):
        suggestion=optimize.recommendation(state,report,total)
    if over>0:
        issues=[i for i in issues if 'exceed your budget' not in i]
        issues.append(f"Over budget by {state['currency']} {over:,.2f}. Unlock an option or edit your trip.")
    if not plan['checked'] and not issues:issues.append('Review trip details.')
    events=report['events']+[dict(tool='critic',result='Review required.' if issues else 'Checks passed. Awaiting approval.')]
    draft=secrets.token_urlsafe(24)
    expiry=report.setdefault('expiry',time.time()+600)
    with lock:
        for token,rec in list(pending.items()):
            if rec[0]<=time.time():pending.pop(token,None)
        if len(pending)>=100:pending.pop(next(iter(pending)))
        pending[draft]=(expiry,state,mode,report,bool(issues))
    rental=None
    if state['car']:
        rental=f"{state['pickup']} {state['pickup_time']} to {state['dropoff']} {state['dropoff_time']}"
    alt=report.get('alternative')
    date_tip=None
    if alt:
        shifted=alt['trip']
        cost=group_cost(shifted)
        date_tip=dict(start=shifted['start'],total=str(cost),savings=str(total-cost),
                      offers={k:public(v) for k,v in shifted['choices'].items()})
    base=report.get('base',{})
    removed={k:v['quote']['name'] for k,v in report.get('removed',{}).items()}
    view=dict(removed=removed,quickEdit=report.get('quick',False),editingTrip='previous' in report,tripId=base.get('tripId'),bookingIds=base.get('bookingIds',{}),fallback=report.get("fallback"),weather=trip_weather.for_trip(state,report.get('weather',{})),start=state['start'],date_tip=date_tip,checked_dates=report.get('checked_dates',[]),
                coverage=report.get('coverage'),suggestion=suggestion,events=events,elapsed=report['elapsed'],issues=issues,draft=draft,ticket=None if issues else draft,
                mode=mode,airport=state['airport'],origin=state['origin'],reserve=state['reserve'],total=str(total),
                currency=state['currency'],people=state['people'],locks=report['locks'],priority=report['priority'],
                options={k:[public(v) for v in vs] for k,vs in report['inventory'].items()},
                offers={k:public(v) for k,v in state['choices'].items()},days=optimize.itinerary(state,plan),
                stay=hotel_dates(state),rental=rental)
    report['_view']={k:v for k,v in view.items() if k not in ('ticket','draft','options','suggestion','date_tip')}
    return view

class Revision(BaseModel):
    action:Literal['select','remove','restore']='select'
    draft:str
    service:Literal['Flights','Hotels','Car rental','Dates']
    index:int|None=Field(default=None,ge=0,strict=True)

def revise_services(req,report,mode):
    """Stage a removal or undo on a fresh draft, preserving every other quote."""
    kind=req.service
    if ('previous' not in report or kind=='Dates' or req.index is not None):
        raise HTTPException(400,'Open Edit itinerary to remove a service.')
    old=report['trip']
    state=dict(old,choices=old['choices'].copy())
    inventory=report['inventory'].copy()
    locks=report['locks'].copy()
    removed=report.get('removed',{}).copy()
    fields={'Flights':('flight','one_way','airlines','departure'),
            'Hotels':('hotel','min_rating'),
            'Car rental':('car','pickup','dropoff','pickup_time','dropoff_time')}
    if req.action=='remove':
        if kind not in state['choices'] or kind not in inventory:
            raise HTTPException(409,'This service is no longer selected.')
        removed[kind]=dict(quote=state['choices'].pop(kind),options=inventory.pop(kind),
                           index=locks.pop(kind,None),fields={k:old[k] for k in fields[kind] if k in old})
        for field in fields[kind]:
            state.pop(field,None)
        state[fields[kind][0]]=False
        if kind=='Flights':state.update(airlines=[],one_way=False,departure='flexible')
        if kind=='Hotels':state['min_rating']=0
    else:
        if kind not in removed:raise HTTPException(409,'This service is not pending removal.')
        saved=removed.pop(kind)
        state.update(saved['fields'])
        state['choices'][kind]=saved['quote']
        inventory[kind]=saved['options']
        if saved['index'] is not None:locks[kind]=saved['index']
    try:
        plan,_=build(state)
    except ValueError:
        raise HTTPException(409,'Check the remaining trip dates and selections.') from None
    event=dict(tool=req.action,result=('Removed ' if req.action=='remove' else 'Restored ')+kind.lower()+' in this draft.')
    updated=dict(report,trip=state,inventory=inventory,locks=locks,plan=plan,removed=removed,
                 alternative=None,checked_dates=[],coverage=None,events=report['events']+[event])
    response=publish(updated,mode)
    pending.pop(req.draft,None)
    return response

@app.post('/revise')
def revise(req:Revision):
    with lock, observability.step('agent.revise'):
        record=pending.get(req.draft)
        if not record or record[0]<=time.time():raise HTTPException(409,'Review expired. Generate a fresh plan.')
        expiry,s,mode,report,_=record
        if req.action!='select':return revise_services(req,report,mode)
        if req.service=='Dates':
            alt=report.get('alternative')
            if not alt or req.index is not None:raise HTTPException(409,'Date offer no longer available.')
            updated=alt['trip']
            plan,_=build(updated)
            if not plan['checked'] or optimize.misses(updated,{}) or group_cost(updated)>Decimal(str(updated.get('budget','Infinity'))):
                raise HTTPException(409,'Refresh the date offer before switching.')
            event=dict(tool='dates',result=f"Changed start from {s['start']} to {updated['start']}.")
            revised=publish(dict(alt,plan=plan,expiry=expiry,elapsed=report['elapsed'],events=alt['events']+[event]),mode)
            pending.pop(req.draft,None)
            return revised
        if req.service in report.get('base',{}).get('bookingIds',{}):
            raise HTTPException(409,'A saved simulation cannot be changed here.')
        options=report['inventory']
        if req.service not in options or (req.index is not None and req.index>=len(options[req.service])):
            raise HTTPException(400,'Choose a listed option.')
        locks=report['locks'].copy()
        if req.index is None:locks.pop(req.service,None)
        else:locks[req.service]=req.index
        try:
            revised,total,count=optimize.compare(s,options,locks,report['priority'])
            plan,_=build(revised)
        except ValueError as e:raise HTTPException(409,str(e)) from None
        event=dict(tool='budget',result=f"Rechecked {count} combinations with {len(locks)} locked choices.")
        pending.pop(req.draft)
        return publish(dict(report,alternative=None,coverage=None,checked_dates=[],trip=revised,plan=plan,locks=locks,events=report['events']+[event]),mode)

@app.post('/decision')
def decision(d:Decision):
    with lock:
        record=pending.get(d.ticket)
        if not record or record[0]<=time.time():raise HTTPException(409,'Review expired or already completed. Generate a fresh plan.')
        if d.approve and record[4]:raise HTTPException(409,'Resolve the outstanding issues first.')
        pending.pop(d.ticket)
    _,s,mode,report,_=record
    with observability.step('agent.handoff') as meta:
        meta.update(approved=d.approve,mode=mode)
        if not d.approve:return dict(status='declined',links={})
        try: plan,_=build(s)
        except ValueError:raise HTTPException(409,'Refresh the proposal before approval.') from None
        if not plan['checked']:raise HTTPException(409,'A quote changed or expired. Refresh the proposal.')
        base=report.get('base',{})
        refs=base.get('bookingIds',{}).copy()
        if 'previous' in report:
            refs={k:v for k,v in report['previousIds'].items()
                  if same_offer(s['choices'].get(k),report['previous'].get(k))}
        new={}
        if mode!='live':
            for kind,q in s['choices'].items():
                if kind not in refs:
                    prefix={'Flights':'DEMO-','Hotels':'HT-','Car rental':'CR-'}[kind]
                    refs[kind]=prefix+secrets.token_hex(5).upper()
                    new[kind]=q
        result=dict(status='approved',links={k:plan['links'][k] for k in s['choices']} if mode=='live' else {},
                    tripId=base.get('tripId') or 'LB-'+secrets.token_hex(8).upper(),
                    bookingIds=refs,version=base.get('version',0)+1,
                    saveId=secrets.token_hex(16),created=int(time.time()*1000))
        if 'Flights' in refs:
            flight=s['choices']['Flights']
            result['simulation']=dict(reference=refs['Flights'],outbound=flight['name'],inbound=flight.get('return_name'))
        inputs=Trip.model_validate(dict(s,choices={})).model_dump(mode='json')
        if 'previous' in report and mode!='live':
            # An unsaved revision can itself be edited before its first save.
            new=dict(s['choices'])
        snap=jsonable_encoder(dict(report['_view'],**result,original=base.get('original',s['airport'])))
        saved=dict(inputs,mode=mode,priority=report['priority'],snapshot=snap)
        token=secrets.token_urlsafe(32)
        with lock:
            for k in list(approved):
                if approved[k]['until']<=time.time():approved.pop(k)
            if len(approved)>=100:approved.pop(next(iter(approved)))
            approved[token]=dict(trip=saved,new=new,quotes=s['choices'],owner=report.get('owner'),until=time.time()+1800)
        return dict(result,saveToken=token)

class Device(BaseModel):
    device:str=Field(pattern=r'^[0-9a-f]{64}$')

class SaveTrip(Device):
    token:str

class SavedTrip(Device):
    tripId:str
    version:int

class EditTrip(SavedTrip):
    token:str|None=None
    request:Request32|None=None

@app.post('/trips/edit')
async def edit_trip(req:EditTrip):
    owner=journeys.owner(req.device)
    version=req.version
    if req.token:
        with lock:
            item=approved.get(req.token)
            if not item or item['until']<=time.time() or item['owner'] not in (None,owner):
                raise HTTPException(409,'Approval expired. Open the last saved trip or plan again.')
            saved,previous=item['trip'],item['quotes']
            if saved['snapshot']['tripId']!=req.tripId or saved['snapshot']['version']!=version:
                raise HTTPException(409,'Approval does not match this trip.')
            version-=1
        if version:
            await asyncio.to_thread(journeys.load,req.device,req.tripId,version)
    else:
        saved,previous=await asyncio.to_thread(journeys.load,req.device,req.tripId,version)
    snap=saved['snapshot']
    live=snap['mode']=='live'
    if not req.request and live:
        raise HTTPException(409,'Review trip details before refreshing live prices.')
    query=req.request or Request32(trip=Trip.model_validate(dict(saved,flex_days=0,include_weather=False)),
                                   mode='demo',priority=saved['priority'])
    if live!=(query.mode=='live') or query.trip.place!=saved['place']:
        raise HTTPException(409,'Keep the same destination and pricing mode when editing a trip.')
    inputs=query.trip.model_dump(mode='json')
    fields={'Flights':('origin','airport','airlines','departure','one_way'),
            'Hotels':('min_rating',),'Car rental':('airport','pickup','dropoff','pickup_time','dropoff_time')}
    keep=[kind for kind in previous if saved['priority']==query.priority and
          all(inputs[k]==saved.get(k) for k in fields[kind])]
    editing=dict(owner=owner,previous=previous,previousIds=snap['bookingIds'],quick=req.request is None,
                 include_weather=saved.get('include_weather',False),saved_weather=snap.get('weather'),
                 base=dict(tripId=req.tripId,version=version),restore=keep)
    return await plan_request(query,editing)

class ServiceOptions(BaseModel):
    service:Literal['Flights','Hotels','Car rental']
    one_way:bool=False
    departure:Literal['flexible','morning','afternoon','evening','late night']='flexible'
    min_rating:Literal[0,3,4,4.5,5]=0

class Addition(SavedTrip,ServiceOptions):
    pass

class DraftAddition(ServiceOptions):
    draft:str

@app.post('/trips/list')
def my_trips(req:Device):
    return journeys.listing(req.device)

@app.post('/trips/save')
def save_trip(req:SaveTrip):
    with lock:
        item=approved.get(req.token)
        if not item or item['until']<=time.time():
            raise HTTPException(409,'Save session expired. Review your plan again.')
        if item['owner'] and item['owner']!=journeys.owner(req.device):
            raise HTTPException(403,'Open this trip on its original browser.')
        item['owner']=journeys.owner(req.device)
    return journeys.save(req.device,item)

@app.post('/trips/delete')
def delete_trip(req:SavedTrip):
    journeys.remove(req.device,req.tripId,req.version)
    return {'removed':True}

@app.post('/trips/add')
async def add_service(req:Addition):
    saved,fixed=await asyncio.to_thread(journeys.load,req.device,req.tripId,req.version)
    base=saved['snapshot']
    if base['mode']=='live' or req.service in fixed:
        raise HTTPException(409,'Choose a missing service on a practice trip.')
    s=Trip.model_validate(saved).model_dump(exclude_none=True)
    if s['start']<date.today():raise HTTPException(409,'This trip has already started.')
    if req.service=='Flights' and s['origin']==s['airport']:
        raise HTTPException(409,'Choose different airports on a new trip.')
    for kind,quote in fixed.items():
        # Only simulated commitments survive quote expiry. Never renew a live price.
        quote['expires']=time.time()+600
        if kind!='Flights':
            for key in ('start','end'):
                quote['evidence'][key]=date.fromisoformat(quote['evidence'][key])
    report=await propose_addition(req,s,fixed,saved['priority'])
    report.update(base=base,owner=journeys.owner(req.device),weather=base.get('weather') or {})
    report['events'].insert(0,dict(tool='resume',result=f"Kept {len(fixed)} saved selections. Requested {req.service.lower()} only."))
    return publish(report,'demo')


async def propose_addition(req,s,fixed,priority):
    active=set(fixed)|{req.service}
    s.update(choices=fixed,flex_days=0,flight='Flights' in active,hotel='Hotels' in active,car='Car rental' in active)
    if req.service=='Flights':s.update(one_way=req.one_way,departure=req.departure,airlines=[])
    if req.service=='Hotels':s.update(min_rating=req.min_rating)
    if req.service=='Car rental':
        s.setdefault('pickup_time','10:00')
        s.setdefault('dropoff_time','10:00')
        s.update(pickup=s['start'],dropoff=s['start']+timedelta(days=s['days']-1))
    if running.locked():raise HTTPException(429,'A planning run is active. Please wait.')
    async with running:
        try:
            report=await propose(s,'demo',priority,False,None)
        except (TimeoutError,StopCalls):
            raise HTTPException(504,'Planning timed out. Your saved trip is unchanged.') from None
    if req.service not in report['trip']['choices']:
        raise HTTPException(409,'No matching option found. Try another preference.')
    return report

@app.post('/trips/add-draft')
async def add_draft(req:DraftAddition):
    kind=req.service
    with lock:
        record=pending.get(req.draft)
        if not record or record[0]<=time.time():
            raise HTTPException(409,'Review expired. Reopen the trip.')
        expiry,state,mode,report,_=record
        if mode!='demo' or not report.get('base',{}).get('tripId') or kind in state['choices']:
            raise HTTPException(409,'Choose a missing service on a practice trip.')
        if kind in report.get('removed',{}):
            raise HTTPException(409,'Undo the removal before changing this service.')
        if report['gaps']:
            raise HTTPException(409,'Resolve missing search results before adding services.')
        if kind=='Flights' and state['origin']==state['airport']:
            raise HTTPException(409,'Update trip details to choose different airports.')
        fixed=state['choices'].copy()
        inventory=report['inventory'].copy()
        locks={k:inventory[k].index(q) for k,q in fixed.items()}
    # Search only for the addition. Keep the full option lists for later edits.
    added=await propose_addition(req,dict(state),fixed,report['priority'])
    inventory[kind]=added['inventory'][kind]
    updated=dict(report,trip=added['trip'],plan=added['plan'],inventory=inventory,
                 locks=locks,gaps=added['gaps'],events=report['events']+added['events'],
                 elapsed=report['elapsed']+added['elapsed'],alternative=None,coverage=None,checked_dates=[])
    with lock:
        if pending.get(req.draft) is not record or expiry<=time.time():
            raise HTTPException(409,'This review changed or expired. Reopen the trip.')
        result=publish(updated,mode)
        pending.pop(req.draft,None)
        return result
