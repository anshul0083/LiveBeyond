"""Local tool selection, bounded execution and review of a proposed itinerary."""
import free_search
import optimize, re, asyncio, atexit, json, time
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import TypedDict
from contextlib import asynccontextmanager
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END
import live_search, planner, observability, travel_rag
from choices import hotel_dates, rental_conflicts
from v3_eval.call_guard import CallGuard, StopCalls

class State(TypedDict):
    trip: dict
    done: list
    wave: list[str]
    guide_result: dict
    flight_result: dict
    hotel_result: dict
    rental_result: dict
    events: list
    gaps: list
    summary: dict

@lru_cache(maxsize=1)
def model():
    from llama_cpp import Llama
    m=Llama(model_path=str(travel_rag.MODEL),n_ctx=1536,n_gpu_layers=0,verbose=False,seed=17)
    atexit.register(m.close)
    return m

ROLES = {
    'supervisor': 'Prioritize one task to start first in this concurrent group. Prioritize arrival before lodging.',
    'flight': 'Find flights. Prefer cheapest_flight for low cost and fewest_stops for convenience. Respect airline and departure preferences. On failure use the authorized nearby airport.',
    'hotel': 'Find lodging for the actual arrival window. Prefer affordable_stay for tight budgets and top_rated for comfort. Respect minimum guest rating.',
    'rental': 'Find a vehicle for the party and arrival window. Prefer economy_car for price, extra_seats for large groups and comfort.',
    'critic': 'Choose the most useful independent audit of the proposed trip. Prioritize unresolved searches, then excess spending, then preference conflicts or a changed airport.',
}
STRATEGIES = {
    'flight': ('cheapest_flight','fewest_stops'),
    'hotel': ('affordable_stay','top_rated'),
    'rental': ('economy_car','extra_seats'),
}
SERVICES = {'flight':'Flights','hotel':'Hotels','rental':'Car rental'}
prompt=ChatPromptTemplate.from_messages([
    ('system','You are the {role} agent. {instruction} Choose one permitted action. Never book or pay.'),
    ('human','State: {context}. Available actions: {actions}. Return only the action name.')])

def choose(context,actions):
    import os
    if os.getenv('LIVEBEYOND_STREAMLIT') == '1':
        # No model weights or metered inference in the hosted practice app.
        if context['role']=='critic':
            for action in ('missing_services','transfer_review'):
                if action in actions: return action
            return 'check_preferences' if context.get('preference_issues') else 'cost_breakdown'
        if context['role']=='supervisor':
            return 'flight' if 'flight' in actions else actions[0]
        prefer = context.get('priority')=='convenience' or context.get('people',0)>4
        return actions[-1] if prefer else actions[0]
    from llama_cpp import LlamaGrammar
    role=context.get("role","supervisor")
    messages=prompt.format_messages(role=role,instruction=ROLES[role],context=json.dumps(context,default=str,separators=(',',':')), actions=', '.join(actions))
    grammar=LlamaGrammar.from_string('root ::= '+' | '.join(map(json.dumps,actions)),verbose=False)
    with travel_rag.model_lock, observability.step('agent.'+role,'generation') as meta:
        answer=model().create_chat_completion(messages=[dict(role=r,content=m.content) for r,m in zip(('system','user'),messages)],temperature=0,grammar=grammar,max_tokens=16)
        action=answer['choices'][0]['message']['content'].strip()
        if action not in actions: raise ValueError('Unrecognized tool')
        meta.update(action=action,model='qwen2.5-1.5b',tokens=answer.get('usage',{}).get('total_tokens',0))
        return action

# Fictional fares and schedules for the practice flow only.
CARRIERS={
    'UA':('United Airlines','13:00','15:00',220),
    'DL':('Delta Air Lines','07:30','09:30',275),
    'AA':('American Airlines','08:10','10:10',290),
    'EK':('Emirates','17:30','19:30',315),
    'QR':('Qatar Airways','18:40','20:40',305),
    'BA':('British Airways','14:15','16:15',285),
    'AI':('Air India','09:15','11:15',295),
}

def practice_flights(s,out,discount):
    a,b=s['origin'],s['airport']
    day=s['start']
    if out:
        a,b=b,a
        day+=timedelta(days=s['days']-1)
    offers=[]
    for code,(name,depart,arrive,price) in CARRIERS.items():
        if out and code!=out['departure_token']:continue
        leg=dict(airline=name,flight_number=code+(' 20' if out else ' 10'),
                 departure_airport=dict(id=a,time=f"{day} 17:00" if out else f"{day} {depart}"),
                 arrival_airport=dict(id=b,time=f"{day} 22:00" if out else f"{day} {arrive}"))
        data=dict(search_parameters=dict(currency=s['currency']),
                  best_flights=[dict(flights=[leg],price=price-discount*9,departure_token=code)])
        for offer in live_search.options(data,'Flights',s,out):
            offers.append(dict(offer,carrier=code))
    return offers

def sample(s,kind,out,offset=0):
    """Simulated inventory for rehearsals only. Use the real provider parser."""
    data={'search_parameters':{'currency':s['currency']}}
    discount=max(0,5-abs(offset-2)) if offset else 0
    if kind=='Flights':return practice_flights(s,out,discount)
    elif kind=='Hotels':
        data['properties']=[dict(name='Sample Garden Hotel',total_rate=dict(extracted_lowest=320))]
    else:
        data['cars']=[dict(name='Sample van',supplier='Demo',extracted_price=105,seats=8)]
    if kind=='Hotels':
        data['properties'][0]['overall_rating']=4.4
        data['properties']+= [dict(name=name,overall_rating=rating,total_rate=dict(extracted_lowest=price)) for name,rating,price in [('Sample City Inn',3.5,310),('Sample Terrace Suites',4.9,460)]]
    elif kind=='Car rental':
        data['cars']+= [dict(name='Sample SUV',supplier='Demo',extracted_price=145,seats=8)]
        for car in data['cars']:car['seats']=max(s['people'],car['seats'])
    for hotel in data.get('properties',[]):hotel['total_rate']['extracted_lowest']-=discount*12
    for car in data.get('cars',[]):car['extracted_price']+=discount*2
    return live_search.options(data,kind,s,out)

def delegates(state):
    s,done=state['trip'],state['done']
    actions=[] if 'guide' in done else ['guide']
    if s.get('flight',True) and s['origin']!=s['airport'] and 'Flights' not in done:
        return actions+['flight']
    if s.get('hotel',True) and 'Hotels' not in done: actions.append('hotel')
    if s['car'] and 'Car rental' not in done: actions.append('rental')
    return actions

async def select(decide,role,context,actions):
    allowed=tuple(actions)
    action=await asyncio.to_thread(decide,dict(context,role=role),allowed)
    if action not in allowed:
        raise ValueError(f'Invalid {role} action')
    return action

def specialist_rank(strategy,offer,trip):
    price=Decimal(offer['amount'])
    if strategy in STRATEGIES['hotel']:
        rating=offer.get('rating',0)
        return (rating<trip.get('min_rating',0),-rating,price) if strategy=='top_rated' else (rating<trip.get('min_rating',0),price,-rating)
    if strategy in STRATEGIES['rental']:
        seats=offer.get('evidence',{}).get('seats',0)
        return (-seats,price) if strategy=='extra_seats' else (price,-seats)
    stops=offer['detail'].count('→')
    miss=trip.get('departure','flexible') not in ('flexible',optimize.period(offer))
    carrier=bool(trip.get('airlines')) and offer.get('carrier') not in trip['airlines']
    return (int(miss)+int(carrier),carrier)+((stops,price) if strategy=='fewest_stops' else (price,stops))

def outbound_minutes(quote,responses):
    """Match a cached provider duration without subtracting local airport clocks."""
    leg=quote['evidence']['out']
    durations=set()
    for data in responses:
        if not isinstance(data,dict):continue
        for group in ('best_flights','other_flights'):
            for raw in data.get(group) or []:
                try:
                    legs=raw['flights']
                    start,end=legs[0]['departure_airport'],legs[-1]['arrival_airport']
                    if (start['id'],end['id'],start['time'],end['time']) != (leg['origin'],leg['dest'],leg['depart'],leg['arrival']):continue
                    minutes=raw['total_duration']
                    if type(minutes) is int and minutes>0:durations.add(minutes)
                except (KeyError,IndexError,TypeError):continue
    return durations.pop() if len(durations)==1 else None

class SearchBranch:
    """The parent owns active_phase. Child provider graphs share its counters."""
    def __init__(self, guard):
        self.enter_node=guard.enter_node
        self.read_async=guard.read_async

    @asynccontextmanager
    async def active_phase(self):
        # The parent timer covers all child nodes, including quote validation.
        yield

async def _run(trip,mode,priority,allow_nearby,key,decide,guard,offset):
    start=time.monotonic()
    alternate=next((a for a in planner.arrival_airports(trip['place'])
                    if a not in (trip['airport'],trip['origin']) and planner.airport_distance(trip['place'],a)<=250),None) if allow_nearby else None
    inventory={kind:[offer] for kind,offer in trip['choices'].items()}
    latest=[]
    inference=asyncio.Lock()
    provider=SearchBranch(guard)
    async def decide_for(role,ctx,actions):
        async with inference:
            return await select(decide,role,ctx,actions)

    def context(st):
        s=st['trip']
        return dict(place=s['place'],airport=s['airport'],origin=s['origin'],people=s['people'],
                    budget=s.get('budget'),committed=str(group_cost(s)),priority=priority,
                    departure=s.get('departure'),min_rating=s.get('min_rating'),airlines=s.get('airlines',[]),
                    completed=st['done'],missing=st['gaps'])

    def record(role,tool,result):
        label=role.title()+' agent' if not offset else 'Date comparison'
        event=dict(agent=role if not offset else 'comparison',tool=tool,result=f'{label} · {result}')
        latest.append(event)
        return event

    async def supervisor(st):
        actions=delegates(st)
        if not actions:return {'wave':[]}
        first=actions[0] if len(actions)==1 else await decide_for('supervisor',context(st),actions)
        wave=[first]+[role for role in actions if role!=first]
        labels={'flight':'Flights','hotel':'Hotels','rental':'Car rental','guide':'Destination guide'}
        record('supervisor','dispatch',('Started together · ' if len(wave)>1 else 'Started · ')+
               ' + '.join(labels[r] for r in wave))
        return dict(wave=wave)

    def merge(st):
        # Merge only the current wave, in stable order regardless of provider latency.
        s=dict(st['trip'],choices=st['trip']['choices'].copy())
        done=list(st['done'])
        gaps=list(st['gaps'])
        events=list(st['events'])
        for role in ('guide',*SERVICES):
            if role not in st['wave']:continue
            result=st[role+'_result']
            branch=result['trip']
            if role=='guide':
                s['highlights']=branch['highlights']
            else:
                kind=SERVICES[role]
                if kind in branch['choices']:
                    s['choices'][kind]=branch['choices'][kind]
                    inventory[kind]=result['offers']
                    if role=='flight':s['airport']=branch['airport']
                    if role=='rental':
                        for field in ('pickup','pickup_time','dropoff','dropoff_time'):
                            if field in branch:s[field]=branch[field]
            done.extend(result['done'][len(st['done']):])
            gaps.extend(g for g in result['gaps'] if g not in gaps)
            events.extend(result['events'][len(st['events']):])
        return dict(trip=s,done=done,gaps=gaps,events=events)

    async def fetch(s,kind,out=None):
        s=dict(s,**planner.transport(s))
        if mode!='live':
            if mode=='recovery' and s['airport']==trip['airport'] and kind=='Flights':
                raise live_search.Unavailable('Simulated failure')
            return sample(s,kind,out,offset)
        row=planner.PLACES[s['place']]
        rows=await live_search.search(s,kind,row['city_or_region']+', '+row['country'],30,key,outbound=out,guard=provider)
        if kind=='Flights':
            for item in rows:
                for code,(name,*_) in CARRIERS.items():
                    if any(item['name'].lower().startswith(prefix.lower()+' ') for prefix in (name,name.split(' Airlines')[0],name.split(' Air Lines')[0],code)):
                        item['carrier']=code
                        break
        return rows

    async def guide(st):
        s=st['trip'].copy()
        with observability.step('agent.guide','tool'):
            info=await asyncio.to_thread(planner.destination,s)
            s.update(info)
            event=record('supervisor','guide',f"Found {len(info['highlights'])} guide highlights for {s['place']}.")
        return dict(guide_result=dict(trip=s,done=st['done']+['guide'],events=st['events']+[event],gaps=st['gaps']))

    async def search(st,role,strategy,nearby=False):
        if mode=='live' and guard.blocked:raise free_search.Blocked()
        a='nearby' if nearby else strategy
        s=dict(st['trip'],choices=st['trip']['choices'].copy())
        gaps=st['gaps'].copy()
        kind=SERVICES[role]
        done=st['done']+['nearby' if nearby else kind]
        offers=[]
        with observability.step('agent.'+a,'tool') as meta:
            candidate=dict(s,airport=alternate) if a=='nearby' else s
            phase=kind
            try:
                if kind=='Car rental':
                    conflicts,first,last=rental_conflicts(candidate)
                    if conflicts:
                        if first>=last or first.date()<s['start'] or last.date()>s['start']+timedelta(days=s['days']-1):
                            raise ValueError('No feasible rental window')
                        candidate=dict(candidate,pickup=first.date(),pickup_time=first.strftime('%H:%M'),dropoff=last.date(),dropoff_time=last.strftime('%H:%M'))
                if kind=='Hotels' and hotel_dates(s)[0]>=hotel_dates(s)[1]: raise ValueError('No stay')
                def rank(x):
                    return specialist_rank(strategy,x,candidate)
                rows=await fetch(candidate,kind)
                if not rows:raise LookupError
                pick=min(rows,key=rank)
                if pick.get('departure_token'):
                    phase='Return flight'
                    complete=[]
                    # Keep spare calls for hotels and the two rental API steps.
                    held=int(s.get('hotel',True))+2*int(s['car'])
                    # Include a competing time window even when several preferred flights rank first.
                    other=[x for x in rows if x is not pick]
                    if s.get('departure','flexible')!='flexible':
                        other=[x for x in other if optimize.period(x)!=optimize.period(pick)] or other
                    departures=[pick]+sorted(other,key=lambda x:Decimal(x['amount']))[:1]
                    if mode=='live' and s.get('flex_days') and not s['car']:
                        departures=departures[:1]  # reserve a complete second date if possible
                    if mode!='live':departures=sorted(rows,key=rank)
                    for departure in departures:
                        if complete and guard.remaining<=held:break
                        try:
                            complete.extend(await fetch(candidate,kind,departure))
                        except Exception:
                            if not complete:raise
                            break
                    rows=complete
                    if not rows:raise LookupError
                for offer in rows:
                    offer['expires']=guard.expiry if mode=='live' else time.time()+600
                    if kind=='Flights':
                        offer['duration']=outbound_minutes(offer,guard.results.values())
                    match=re.search(r'Rating ([0-5](?:[.]\d+)?)',offer['detail'])
                    if match: offer['rating']=float(match[1])
                pick=min(rows,key=rank)
                offers=rows
                s=dict(candidate,choices={**s['choices'],kind:pick})
                gaps=[g for g in gaps if not g.startswith(kind+' ')]
                message=f"Compared {len(rows)} {kind.lower()} options. Initial pick: {pick['name']}."
                if kind=='Car rental' and conflicts:message+=' Adjusted rental times to fit the flight.'
                if a=='nearby': message+=f" Alternative airport is {planner.airport_distance(s['place'],alternate)} km from the destination. Review the transfer."
            except Exception as exc:
                if isinstance(exc,StopCalls) and str(exc)=='deadline':raise
                if isinstance(exc,(TimeoutError,StopCalls)):
                    why='Search timed out or reached its call limit'
                elif isinstance(exc,LookupError):why='No matching offers'
                elif isinstance(exc,ValueError):why='Check dates and timing'
                else:why='Provider unavailable'
                message=f"{phase} at {candidate['airport']}. {why}." 
                if kind=='Hotels':message+=' Showing the local guide recommendation instead.'
                if not any(g.startswith(kind+' ') for g in gaps):gaps.append(kind+' search needs your review.')
                meta.update(outcome='review')
        if mode=='live' and guard.blocked:raise free_search.Blocked()
        event=record(role,a,strategy.replace('_',' ').capitalize()+'. '+message)
        return dict(trip=s,done=done,events=st['events']+[event],gaps=gaps,offers=offers)

    def specialist(role):
        async def run(st):
            ctx=context(st)
            fields={'flight':('airlines','departure','origin'),'hotel':('min_rating',),'rental':('people',)}
            ctx={k:v for k,v in ctx.items() if k in ('priority','budget','committed','airport',*fields[role])}
            s=st['trip']
            if role=='hotel':ctx['stay']=hotel_dates(s)
            if role=='rental':ctx['window']=rental_conflicts(s)[1:]
            strategy=await decide_for(role,ctx,STRATEGIES[role])
            result=await search(st,role,strategy)
            if role=='flight' and 'Flights' not in result['trip']['choices'] and alternate:
                retry=dict(context(result),alternative=alternate,last_result=result['events'][-1]['result'])
                retry_action=await decide_for(role,retry,['nearby_'+name for name in STRATEGIES[role]])
                strategy=retry_action.removeprefix('nearby_')
                result=await search(result,role,strategy,nearby=True)
            return {role+'_result':result}
        return run

    async def budget(st):
        with observability.step('agent.optimize'):
            try:
                s,total,count=optimize.compare(st['trip'],inventory,{k:0 for k in trip['choices']},priority)
            except ValueError:
                return dict(gaps=st['gaps']+['No compatible combination. Edit your trip.'])
            latest.append(dict(tool='budget',result=f"Checked {count} compatible combinations."))
            return dict(trip=s)
    async def critic(st):
        s=st['trip']
        total=group_cost(s)
        budget=s.get('budget')
        misses=optimize.misses(s,trip['choices'])
        ctx=dict(context(st),changed_airport=s['airport']!=trip['airport'],
                 preference_issues=misses,over_budget=budget is not None and total>Decimal(str(budget)))
        # The model chooses a useful diagnostic. Mandatory checks always run afterwards.
        audits=['cost_breakdown','check_preferences']
        if st['gaps']: audits.append('missing_services')
        if ctx['changed_airport']: audits.append('transfer_review')
        action=await decide_for('critic',ctx,audits)
        with observability.step('agent.'+action,'tool'):
            if action=='missing_services':
                note=' '.join(st['gaps'])
            elif action=='transfer_review':
                km=planner.airport_distance(s['place'],s['airport'])
                note=f"Allow for a {km} km transfer from {s['airport']}."
            elif action=='check_preferences':
                note=' '.join(misses) or 'No preference conflicts detected in selected offers.'
            else:
                note=f"Selected services {s['currency']} {total-Decimal(str(s['reserve'])):,.2f} before allowance."
        record('critic',action,note)
        result,_=await asyncio.to_thread(planner.build,s)
        return dict(summary=dict(trip=s,plan=result,gaps=st['gaps'],inventory=inventory,priority=priority,locks={k:0 for k in trip['choices']}))
    graph=StateGraph(State)
    graph.add_node('supervisor',supervisor)
    graph.add_node('guide',guide)
    graph.add_node('merge',merge)
    graph.add_edge('guide','merge')
    graph.add_edge('merge','supervisor')
    for role in SERVICES:
        graph.add_node(role,specialist(role))
        graph.add_edge(role,'merge')
    graph.add_node('budget',budget)
    graph.add_node('critic',critic)
    graph.add_edge(START,'supervisor')
    graph.add_conditional_edges('supervisor',lambda st:st['wave'] or 'budget')
    graph.add_edge('budget','critic')
    graph.add_edge('critic',END)
    with observability.step('agent.propose','chain') as meta:
        async with asyncio.timeout(20), guard.active_phase():
            state=await graph.compile().ainvoke(dict(trip=trip,done=list(trip['choices']),events=[],gaps=[]),config={'recursion_limit':16})
        summary=state['summary']
        meta.update(steps=len(latest),outcome='review' if summary['gaps'] or not summary['plan']['checked'] else 'ok',mode=mode)
        return dict(**summary,events=latest,elapsed=round(time.monotonic()-start,2))

def group_cost(state):
    return sum((Decimal(q['amount']) for q in state['choices'].values()),Decimal(str(state['reserve'])))

async def propose(trip,mode,priority,allow_nearby,key,decide=choose):
    started=time.monotonic()
    guard=free_search.FreeGuard(key) if mode=="live" else CallGuard(limit=6,steps=24)
    async with asyncio.timeout(20):
        base=await _run(trip,mode,priority,allow_nearby,key,decide,guard,0)
        if mode=='live':
            if guard.blocked:raise free_search.Blocked()
            if guard.hits:base['events'].append(dict(tool='cache',result='Reused unexpired travel search results.'))
        window=trip.get('flex_days',0)
        if not window:return base
        state=base['trip']
        checked=base['checked_dates']=[]
        needed=int(trip['hotel'])+2*int(trip['car'])+int(trip['flight'])*(1 if trip['one_way'] else 2)
        if not needed or base['gaps'] or not state['choices']:
            base['coverage']='Date comparison requires a complete original estimate.'
            return base
        best=group_cost(state)
        limit=Decimal(str(trip.get('budget','Infinity')))
        offsets=[d for n in range(1,window+1) for d in (n,-n)
                 if trip['start']+timedelta(days=d)>=date.today()]
        for d in offsets:
            remaining=started+19.3-time.monotonic()
            if remaining<0.3 or (mode=='live' and guard.remaining<needed):break
            shifted=dict(trip,choices={},airport=state['airport'])
            for field in ('start','pickup','dropoff'):
                if field in shifted:shifted[field]+=timedelta(days=d)
            try:
                async with asyncio.timeout(remaining):
                    # Reuse the same workflow and provider quota, with fixed routing for comparisons.
                    candidate=await _run(shifted,'demo' if mode=='recovery' else mode,priority,False,key,
                                         lambda ctx,actions:actions[0],guard,d)
            except (TimeoutError,StopCalls):break
            except (ValueError,LookupError,live_search.Unavailable):continue
            if mode=='live' and guard.blocked:break
            other=candidate['trip']
            if candidate['gaps'] or other['choices'].keys()!=state['choices'].keys():continue
            checked.append(str(other['start']))
            cost=group_cost(other)
            if cost>=best or cost>limit or not candidate['plan']['checked'] or optimize.misses(other,{}):continue
            best=cost
            base['alternative']=candidate
        base['coverage']=f"Compared {len(checked)} of {len(offsets)} other start dates."
        if len(checked)<len(offsets):
            base['coverage']+=' Search limits or missing offers prevented a full comparison.'
        base['events'].append(dict(tool='dates',result=base['coverage']))
        base['elapsed']=round(time.monotonic()-started,2)
        return base
