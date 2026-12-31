"""Deterministic LangGraph trip builder. No reservations or live inventory."""
import csv
from observability import step, traced
from quote_review import review_quotes
from choices import summarize, validate, rental_dates, hotel_dates, rental_window, rental_clock
from decimal import Decimal, ROUND_HALF_UP

CURRENCIES = ("USD","INR","EUR","GBP","CAD","AUD","AED","JPY","CHF")
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlencode
from datetime import date, timedelta
from time import perf_counter

from langgraph.graph import StateGraph, START, END
from dietary import DEFAULT, PREFERENCES, meal_source, missing_meal
from activities import IDEAS, _passage
from pdf_corpus import guide_path, READINGS
from lodging import stays, stay_error, traveler_count
from routes import airport_data, distance_km
from v3_eval.call_guard import CallGuard

ROOT = Path(__file__).parent


def data(name):
    with (ROOT / name).open(encoding='utf8') as f:
        return list(csv.DictReader(f))


PLACES = {r['place_name']: r for r in data('destinations.csv')}
DINING = {r['place']: r for r in data('dining.csv')}
LANDMARK = {r['place']: r for r in data('landmarks.csv') if r['topic'] == 'Significance'}


# Curated gateways avoid suggesting every airstrip in the airport database.
# Some destinations require a long or inter-island transfer.
GATEWAYS = {
    'CPT': ('GRJ',), 'SPX': ('CAI',), 'HND': ('NRT',), 'AGR': ('DEL','JAI'),
    'ORY': ('CDG',), 'CIA': ('FCO',), 'SFO': ('OAK','SJC'), 'YYC': ('YEG',),
    'SYD': ('NTL',), 'ZQN': ('IVC','DUD'), 'UVF': ('SLU',), 'CUZ': ('AYP',),
    'JTR': ('JMK','ATH'), 'ZRH': ('GVA',), 'DPS': ('LOP',),
}


def airport_distance(place, code):
    row=PLACES[place]
    point=dict(lat=float(row['latitude']),lon=float(row['longitude']))
    return round(distance_km(point,airport_data()[code]))


def arrival_airports(place):
    nearest=PLACES[place]['nearest_airport']
    default=nearest[-4:-1]
    result={default:nearest}
    for code in GATEWAYS.get(default,()):
        airport=airport_data()[code]
        city={'DEL':'New Delhi','JAI':'Jaipur','FCO':'Rome Fiumicino'}.get(code,airport['city'] or airport['name'])
        result[code]=f'{city} ({code})'
    if default=='CIA':
        return {'FCO':result['FCO'],'CIA':'Rome Ciampino (CIA)'}
    return result


def transfer_note(place, code):
    nearest=PLACES[place]['nearest_airport'][-4:-1]
    if code==nearest:
        return PLACES[place]['how_to_get_there']
    if nearest in ('JTR','DPS'):
        return f'Arrange a separate flight or ferry connection from the {code} area to {place}. Check schedules before booking.'
    if nearest=='AGR':
        return f'From {code}, arrange a road transfer to Agra or connect to a train to Agra. Allow time to reach the Taj Mahal.'
    if code=='FCO':
        return 'Take the Leonardo Express from Fiumicino to Roma Termini, then Metro B to Colosseo.'
    return f'Arrange onward travel from {code} to {place}. Check transfer times and costs before booking.'


class Trip(TypedDict, total=False):
    place: str
    origin: str
    start: object
    days: int
    party: str
    people: int
    car: bool
    pickup_time: str
    dropoff_time: str
    pickup: date
    dropoff: date
    veg: bool  # Legacy input
    diet: str
    airport: str
    highlights: list
    lodging: dict
    links: dict
    itinerary: list
    review_issues: list
    repairs: list
    retry_node: str
    checked: bool
    currency: str
    budget: float | None
    budget_note: str
    choices: dict
    selected_total: str
    over_budget: bool


def supervisor(s):
    if s['origin'] not in airport_data() or s['place'] not in PLACES:
        raise ValueError('Check your departure airport and destination.')
    if not (2 <= s['days'] <= 7 and 1 <= s['people'] <= 12):
        raise ValueError('Choose 2–7 days and 1–12 travelers.')
    party=s['party']
    if error:=stay_error(party,s['people']):
        raise ValueError(error)
    available=arrival_airports(s['place'])
    arrival=s.get('airport',next(iter(available)))
    if arrival not in available:
        raise ValueError('Choose an arrival airport for this destination.')
    allowed={'Hotels'}
    if s['car']:
        rental_dates(s)
        allowed.add('Car rental')
    if s['origin'] != arrival:
        allowed.add('Flights')
    validate(s.get('choices',{}),allowed,s.get('currency','USD'))
    diet=s.get('diet', 'Vegetarian' if s.get('veg') else DEFAULT)
    if diet not in PREFERENCES:
        raise ValueError('Choose a listed dietary preference.')
    return dict(airport=arrival,diet=diet)


def destination(s):
    return _guide(s)


def _guide(s):
    p = s['place']
    food = DINING[p]
    highlights=[(IDEAS[p][0],LANDMARK[p]['url'])]
    if s['diet']==DEFAULT:
        highlights.append((food['local'],food['local_url']))
    elif source:=meal_source(p,s['diet']):
        highlights.append((source['fact'],source['url']))
    return dict(highlights=highlights)


def accommodation(s):
    return dict(lodging=stays(s['place'])[s['party']].copy())


def flight_link(s, one_way):
    route=f"{s['origin']} to {s['airport']} on {s['start']}"
    if one_way:
        route="one way "+route
    else:
        route+=f" returning {s['start']+timedelta(days=s['days']-1)}"
    return 'https://www.google.com/travel/flights?'+urlencode({'q':f"{route} for {traveler_count(s['people'])}"})


def transport(s):
    return _links(s)


def _links(s):
    city = PLACES[s['place']]['city_or_region']
    checkin,checkout=hotel_dates(s)
    dates = f"{checkin} to {checkout} for {traveler_count(s['people'])}"
    selected=s.get('choices',{}).get('Hotels',{})
    hotel=selected.get('name','')
    query=' '.join(part for part in (hotel,city,PLACES[s['place']]['country'],dates) if part)
    links = {'Hotels':'https://www.google.com/travel/hotels?'+urlencode({'q':query})}
    if s['airport'] != s['origin']:
        links['Flights']=flight_link(s,s.get('choices',{}).get('Flights',{}).get('one_way',False))
    if s['car']:
        links['Car rental']='https://www.kayak.com/cars'
    return dict(links=links)


def itinerary(s):
    if not s.get("highlights") or not (s.get("lodging") or {}).get("area"):
        return dict(itinerary=[])
    return _schedule(s)


def _schedule(s):
    first,*meals=s['highlights']
    schedule=[[] for _ in range(s['days'])]
    offset=min((hotel_dates(s)[0]-s['start']).days,s['days']-1)
    for day in schedule[1:offset]:
        day.append(('In transit to '+s['airport'], ''))
    visit=schedule[offset:]
    source='https://www.trenitalia.com/en/connections/leonardo-express.html' if s['airport']=='FCO' else ''
    visit[0].append((transfer_note(s['place'],s['airport']),source))
    selected=s.get('choices',{})
    if 'Flights' in selected:
        schedule[0].insert(0,('Flight · '+selected['Flights']['name'],''))
    if 'Hotels' in selected:
        visit[0].append(('Check in · '+selected['Hotels']['name'],''))
    activity_day=visit[min(1,len(visit)-1)]
    activity_day.append(first)
    activity_day.extend(meals or [(missing_meal(s['place'],s['diet']),'')])
    p=s['place']
    if len(visit) >= 4:
        _,page,anchor,extra = IDEAS[p]
        path = guide_path(p, READINGS[p])
        if path.exists() and _passage(path,page,anchor,path.stat().st_mtime_ns):
            visit[2].append((extra, READINGS[p]['url']))
    food=DINING[p]
    ideas=[
        (f"Take a neighborhood walk around {s['lodging']['area']}. Confirm a suitable route with your hotel.", ''),
        (f"Plan a café stop at {food['venue']} in {food['area']}. Check opening hours before leaving.",food['veg_url']),
        (f"Set aside a flexible day in {PLACES[p]['city_or_region']} for a weather change or a return visit.",''),
        ('Choose a local outing with the AI Travel Guide before your last full day.', '')]
    if s['diet']!=DEFAULT:
        ideas.pop(1)
        ideas.append(('Leave the afternoon open for a rest before departure.', ''))
    if 'Hotels' in selected:
        ideas[0]=('Explore the area near your selected hotel. Ask the front desk for a walking route.', '')
        schedule[-1].append(('Check out · '+selected['Hotels']['name'],''))
    for day in visit[2:-1]:
        if not day:
            day.append(ideas.pop(0))
    flight=selected.get('Flights',{})
    if flight.get('one_way'):
        schedule[0][0]=('One-way flight · '+flight['name']+' · '+flight.get('detail',f"{s['origin']} → {s['airport']}"),'')
        schedule[-1].append(('Plan your onward travel. No return flight is included.',''))
    else:
        schedule[-1].append((f"Leave time for your return to {s['airport']}. Confirm transfers with the operator.",''))
    if flight.get('return_name') and flight.get('return_detail') and flight.get('detail') and not flight.get('one_way'):
        schedule[0][0]=('Outbound · '+flight['name']+' · '+flight['detail'],'')
        schedule[-1].append(('Return · '+flight['return_name']+' · '+flight['return_detail'],''))
    if 'Car rental' in selected:
        pickup,dropoff=rental_window(s)
        car=selected['Car rental']['name']
        for when,action in ((pickup,'Collect rental'),(dropoff,'Return rental')):
            day=schedule[(when.date()-s['start']).days]
            position=1 if when.date()==s['start'] and flight else 0
            if action=='Return rental' and pickup.date()==dropoff.date():
                position+=1
            day.insert(position,(f"{action} · {car} · {s['airport']} · {rental_clock(when)} local time",''))
    return dict(itinerary=schedule)


def budget_check(s):
    if s.get('choices') and s.get('budget') is None:
        return summarize(s)
    if s.get('budget') is None:
        return {'budget_note':''}
    code=s.get('currency','USD')
    amount=Decimal(str(s['budget']))
    if code not in CURRENCIES or not amount.is_finite() or amount <= 0:
        raise ValueError('Enter a positive budget or leave it blank.')
    digits=0 if code=='JPY' else 2
    if amount.as_tuple().exponent < -digits and amount != amount.quantize(Decimal(1).scaleb(-digits)):
        raise ValueError('Use whole yen for JPY or up to two decimal places for other currencies.')
    if s.get('choices'):
        return summarize(s)
    units=s['people']*s['days']
    per=(amount/units).quantize(Decimal(1).scaleb(-digits),rounding=ROUND_HALF_UP)
    daily=int(PLACES[s['place']]['daily_budget_usd'])
    estimate=daily*units
    note=(f"Group budget · {code} {amount:,.{digits}f}  ·  About {code} {per:,.{digits}f} per person per day. "
          f"Guide estimate · USD {estimate:,} for {traveler_count(s['people'])} over {s['days']} days. ")
    if code!='USD':
        note+='Exchange rates are unavailable, so these amounts have not been compared. '
    elif amount<estimate:
        note+=f"The estimate is USD {estimate-amount:,.2f} above your budget. "
        days=int(amount//(daily*s['people']))
        if days>=2:
            note+=f"Consider a {days}-day trip at the guide rate. "
    elif amount==estimate:
        note+='The guide estimate uses the full budget. '
    else:
        note+=f"Your budget exceeds the estimate by USD {amount-estimate:,.2f}. "
    return {'budget_note':note+'Flights and rental cars are extra. Hotel rates are unverified.'}


def critic(s):
    """Only derived fields can be repaired. A traveler must resolve quote conflicts."""
    def retry(node):
        return dict(checked=False, retry_node=node, review_issues=[])

    if s.get('lodging') != stays(s['place'])[s['party']] or not s['lodging']['url'].startswith('https://'):
        return retry('accommodation')
    if (s.get('highlights') != _guide(s)['highlights']
            or not all(text.strip() and url.startswith('https://') for text,url in s['highlights'])):
        return retry('destination')
    if s.get('links') != _links(s)['links']:
        return retry('transport')
    choices = s.get('choices', {})
    validate(choices, s['links'], s.get('currency','USD'))
    total = sum(Decimal(str(item['amount'])) for item in choices.values())
    over = s.get('budget') is not None and total > Decimal(str(s['budget']))
    if choices and (s.get('selected_total') != str(total) or s.get('over_budget') != over):
        return retry('budget_check')
    if (s.get('itinerary') != _schedule(s)['itinerary'] or not all(s['itinerary'])
            or any(not text.strip() or (url and not url.startswith('https://'))
                   for day in s['itinerary'] for text,url in day)):
        return retry('itinerary')
    issues = review_quotes(s)
    if over:
        issues.append('Your selections exceed your budget.')
    return dict(checked=not issues, retry_node='', review_issues=issues)


@traced('trip.plan','chain')
def build(trip):
    guard = CallGuard()
    trace = {}
    graph = StateGraph(Trip)
    specialists = dict(destination=destination, accommodation=accommodation,
                       transport=transport, budget_check=budget_check, itinerary=itinerary)

    def repair(state):
        node = state['retry_node']
        changes = specialists[node](state)
        if node in ('destination','accommodation'):
            changes.update(itinerary({**state, **changes}))
        return dict(changes, repairs=[*state['repairs'], node])

    def route(state):
        if not state['retry_node']:
            return END
        if len(state['repairs']) >= 2:
            raise ValueError('The itinerary failed two corrections. Review your inputs before trying again.')
        return 'repair'

    def measured(name, fn):
        def run(state):
            guard.enter_node()
            start = perf_counter()
            with step(name,'guardrail' if name=='critic' else 'span') as meta:
                result = fn(state)
                if name=='critic':
                    meta.update(outcome='repair' if result['retry_node'] else
                                'passed' if result['checked'] else 'review',
                                issues=len(result['review_issues']))
                if name=='repair':
                    meta.update(target=state['retry_node'],attempt=len(result['repairs']))
            label = name
            if name == 'repair':
                label = f"Repair {len(state['repairs'])+1} · {state['retry_node']}"
            elif name == 'critic' and state['repairs']:
                label = f"Critic recheck {len(state['repairs'])}"
            trace[label] = round((perf_counter()-start)*1000, 2)
            return result
        return run

    for name,fn in dict(supervisor=supervisor, **specialists, critic=critic, repair=repair).items():
        graph.add_node(name, measured(name,fn))
    graph.add_edge(START,'supervisor')
    branches=['destination','accommodation','transport','budget_check']
    for name in branches:
        graph.add_edge('supervisor',name)
    graph.add_edge(branches,'itinerary')
    graph.add_edge('itinerary','critic')
    graph.add_conditional_edges('critic',route,['repair',END])
    graph.add_edge('repair','critic')
    return graph.compile().invoke(dict(trip, repairs=[]),config={'recursion_limit':12}), trace


class SearchState(TypedDict, total=False):
    service: str
    route: str
    count: int


@traced('travel.search','chain')
async def supervised_search(s, kind, fetch, guard, trace):
    """One user-triggered search phase. Credentials and results stay outside graph state."""
    routes = {'Flights':'flight_search', 'Hotels':'hotel_search', 'Car rental':'rental_search'}
    results = []
    graph = StateGraph(SearchState)

    async def dispatch(state):
        if 'place' in s:
            supervisor(s)
        service = state['service']
        if service not in routes or service not in s['links'] or s['currency'] not in CURRENCIES:
            raise ValueError('Check your service and currency.')
        return dict(route=routes[service])

    async def inspect(state):
        for quote in results:
            validate({state['service']:quote}, s['links'], s['currency'])
        return dict(count=len(results))

    def timed(name, fn):
        async def run(state):
            guard.enter_node()
            start = perf_counter()
            try:
                with step(name,'tool' if name.endswith('_search') else 'span') as meta:
                    result = await fn(state)
                    if 'count' in result:
                        meta['count']=result['count']
                    return result
            finally:
                if trace is not None:
                    trace.append({'Step':name,'Milliseconds':round((perf_counter()-start)*1000,2)})
        return run

    def specialist(service):
        async def run(state):
            results.extend(await fetch(service))
            return dict(count=len(results))
        return run

    graph.add_node('supervisor', timed('supervisor',dispatch))
    graph.add_edge(START,'supervisor')
    graph.add_conditional_edges('supervisor',lambda state:state['route'],list(routes.values()))
    for service,name in routes.items():
        graph.add_node(name, timed(name,specialist(service)))
        graph.add_edge(name,'quote_check')
    graph.add_node('quote_check', timed('quote_check',inspect))
    graph.add_edge('quote_check',END)
    async with guard.active_phase():
        await graph.compile().ainvoke({'service':kind})
    return results
