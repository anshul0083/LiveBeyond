"""Explicit SerpApi reads only. Keep credentials and raw responses outside trip state."""
import asyncio
from datetime import timedelta
from decimal import Decimal, InvalidOperation
import os
import time
from threading import Lock

import httpx
from v3_eval.call_guard import CallGuard, StopCalls
from planner import supervised_search, arrival_airports, airport_distance, transfer_note
from choices import hotel_dates, changes_stay, validate, money, rental_dates, rental_duration, rental_average, rental_window, rental_clock, rental_fix, rental_conflicts

TTL = 600
_lock = Lock()
_calls = []


class Unavailable(Exception):
    pass


def api_key():
    import streamlit as st
    key = os.getenv('SERPAPI_KEY','').strip()
    if key:
        return key
    try:
        return str(st.secrets.get('SERPAPI_KEY','')).strip()
    except FileNotFoundError:
        return ''


def reserve():
    with _lock:
        now = time.monotonic()
        _calls[:] = [t for t in _calls if now-t < 3600]
        if len(_calls) >= 40:
            raise Unavailable('Hourly preview limit reached. Use external search.')
        _calls.append(now)


async def request(params, key, timeout):
    reserve()
    # Direct transport avoids HTTP client request logging of the authenticated URL.
    req = httpx.Request('GET','https://serpapi.com/search.json',
                        params=dict(params,api_key=key),
                        extensions={'timeout':httpx.Timeout(timeout).as_dict()})
    async with httpx.AsyncHTTPTransport(retries=0) as transport:
        response = await transport.handle_async_request(req)
        try:
            if response.status_code in (401,403):
                raise Unavailable('SerpApi rejected the configured key.')
            if response.status_code == 429:
                raise Unavailable('Provider limit reached. Use external search.')
            if response.status_code != 200:
                raise Unavailable('Provider unavailable. Check your search details.')
            await response.aread()
            data=response.json()
        finally:
            await response.aclose()
    if params['engine']=='google_flights' and isinstance(data,dict) and data.get('error'):
        # Never display raw provider messages or authenticated URLs.
        reason=str(data['error']).lower()
        if any(x in reason for x in ('no results','no flights','hasn’t returned any results',"hasn't returned any results",'did not return any results')):
            return {}
        raise Unavailable('The flight provider could not complete this search.')
    if not isinstance(data,dict) or data.get('error'):
        raise Unavailable('No usable results from this provider.')
    return data


def params_for(s, kind, city, age):
    start=s['start']
    end=start+timedelta(days=s['days']-1)
    base=dict(currency=s['currency'],gl='us')
    if kind=='Hotels':
        start,end=hotel_dates(s)
        if start>=end:
            raise Unavailable('Extend the trip to include an overnight stay.')
        return dict(base,engine='google_hotels',q=city,check_in_date=str(start),
                    check_out_date=str(end),adults=s['people'],hl='en')
    if kind=='Flights':
        params=dict(base,engine='google_flights',departure_id=s['origin'],arrival_id=s['airport'],
                    outbound_date=str(start),type=2 if s.get('one_way') else 1,adults=1,hl='en')
        if not s.get('one_way'):
            params['return_date']=str(end)
        return params
    if kind!='Car rental' or not 18<=age<=99:
        raise Unavailable('Check the service and driver age.')
    if rental_conflicts(s)[0]:
        raise Unavailable('Adjust the rental times to match your flights.')
    start,end=rental_dates(s)
    return dict(base,engine='skyscanner_car_rental',pick_up_date=str(start),
                drop_off_date=str(end),pick_up_time=s.get('pickup_time','10:00'),drop_off_time=s.get('dropoff_time','10:00'),driver_age=age)


def options(data,kind,s, outbound=None):
    currency=s['currency']
    params=data.get('search_parameters',{})
    if params.get('currency','USD') != currency:
        raise Unavailable('Provider currency mismatch. Check the price externally.')
    if kind=='Flights':
        items=(data.get('best_flights') or [])+(data.get('other_flights') or [])
    else:
        items=data.get('properties' if kind=='Hotels' else 'cars') or []
    result=[]
    for item in items:
        try:
            proof=dict(people=s['people'],place=s.get('place'))
            if kind=='Hotels':
                checkin,checkout=hotel_dates(s)
                proof.update(start=checkin,end=checkout)
                name=item['name']
                total=item['total_rate']
                amount=total.get('extracted_after_taxes_fees') or total['extracted_lowest']
                detail='Full stay · '+('includes taxes and fees' if total.get('extracted_after_taxes_fees') else 'verify taxes and fees')
                if item.get('overall_rating'):
                    detail+=' · Rating '+str(item['overall_rating'])
            elif kind=='Flights':
                legs=item['flights']
                returning=outbound is not None
                origin,dest=s['origin'],s['airport']
                if returning:
                    origin,dest=dest,origin
                if legs[0]['departure_airport']['id']!=origin or legs[-1]['arrival_airport']['id']!=dest:
                    continue
                one_way=s.get('one_way',False)
                expected='one way' if one_way else 'round trip'
                if str(item.get('type',expected)).lower().replace('-',' ')!=expected:
                    continue
                departure_token=item.get('departure_token')
                if not one_way and not returning and (not isinstance(departure_token,str) or not departure_token.strip()):
                    continue
                name=(legs[0]['airline']+' '+legs[0].get('flight_number','')).strip()
                depart=legs[0]['departure_airport']['time']
                arrival=legs[-1]['arrival_airport'].get('time','')
                date=s['start']+timedelta(days=s['days']-1 if returning else 0)
                if depart[:10]!=str(date):
                    continue
                stop_count=len(legs)-1
                stops='Nonstop' if not stop_count else ('1 stop' if stop_count==1 else f'{stop_count} stops')
                route=' → '.join([origin]+[leg['arrival_airport']['id'] for leg in legs])
                timing=depart+(' – '+arrival if arrival else '')
                detail=f"{route} · {timing} · {stops}"
                # The second quote replaces the initial estimate for both legs.
                price=Decimal(str(item['price']))
                amount=price*s['people']
                leg_info=dict(origin=origin,dest=dest,depart=depart,arrival=arrival)
                proof.update(fare=str(price),one_way=one_way,out=leg_info)
                if returning:
                    proof.update(out=outbound['evidence']['out'],back=leg_info)
            else:
                if int(item.get('seats',0))<s['people']:
                    continue
                pickup,dropoff=rental_dates(s)
                proof.update(pickup_time=s.get("pickup_time","10:00"),dropoff_time=s.get("dropoff_time","10:00"))
                proof.update(start=pickup,end=dropoff,seats=int(item['seats']),airport=s['airport'])
                name=item['supplier']+' · '+item['name']
                amount=item['extracted_price']
                detail=f"{item['seats']} seats · {item.get('transmission','check transmission')}"
            amount=Decimal(str(amount))
            if not amount.is_finite() or amount<=0 or amount>9999999999:
                continue
            proof["total"]=str(amount)
            quote=dict(evidence=proof,name=name.strip(),currency=currency,amount=str(amount),detail=detail)
            if kind=='Flights':
                if one_way:
                    quote['one_way']=True
                elif outbound is None:
                    quote['departure_token']=departure_token
                else:
                    validate({kind:quote},[kind],currency)
                    quote.update(name=outbound['name'],detail=outbound['detail'],
                                 return_name=name,return_detail=detail)
            validate({kind:quote},[kind],currency)
            if quote not in result:
                result.append(quote)
        except (KeyError,IndexError,TypeError,ValueError,InvalidOperation,AttributeError):
            continue
    return sorted(result,key=lambda x: Decimal(x['amount']))[:5]


async def search(s, kind, city, age, key, outbound=None, *, guard=None, trace=None):
    if not key or kind not in s['links']:
        raise Unavailable('Search is unavailable.')
    if guard is None:
        guard=CallGuard(limit=2 if kind=='Car rental' else 1)
    async def get(params):
        cap = 18 if params['engine']=='skyscanner_car_rental' else 5
        return await guard.read_async(params['engine'], params, lambda timeout: request(params,key,timeout), timeout_cap=cap)
    async def fetch(kind):
        params=params_for(s,kind,city,age)
        if outbound is not None:
            if kind!='Flights' or s.get('one_way') or not outbound.get('departure_token'):
                raise Unavailable('Choose an outbound flight first.')
            params['departure_token']=outbound['departure_token']
        if kind=='Car rental':
            code=s['airport']
            raw=await get(dict(engine='skyscanner_autocomplete',q=code,type='car_rental'))
            match=next((str(x['id']) for x in raw.get('suggestions',[]) if x.get('type')=='airport'
                        and (x.get('code')==code or f'({code})' in x.get('name',''))
                        and str(x.get('id','')).isdigit()),None)
            if not match:
                raise Unavailable('Could not confirm the pickup airport.')
            params['pick_up_id']=match
        data=await get(params)
        return options(data,kind,s,outbound)
    return await supervised_search(s,kind,fetch,guard,trace)


def switch_airport(place, code, one_way):
    import streamlit as st
    st.session_state['arrival_'+place]=code
    st.session_state.airport_switch=(place,code,one_way)


def flight_fallback(s, reason, *, alternatives=False):
    import streamlit as st
    st.warning(f"{s['origin']} → {s['airport']} · {reason}")
    if alternatives:
        place=s['place']
        others=[(code,label) for code,label in arrival_airports(place).items()
                if code not in (s['origin'],s['airport'])]
        if others:
            st.markdown('**Try another arrival airport**')
            st.caption('Distances are straight-line estimates to the destination. Transfers cost extra. Switch airports, then search to check fares.')
            saved=s.get('choices',{})
            if 'Flights' in saved or 'Car rental' in saved:
                st.caption('Switching clears the previous flight and airport rental. Hotel prices are cleared if check-in changes.')
            for code,label in others:
                km=airport_distance(place,code)
                region='Regional option' if km>250 else 'Nearby airport'
                st.button(f'Use {label} · {km} km',key='alternate_'+code,
                          on_click=switch_airport,args=(place,code,s.get('one_way',False)))
                st.caption(f'{region} · '+transfer_note(place,code))
        else:
            st.caption('Try other dates or check the route directly with the provider.')
    st.link_button('Check on Google Flights',s['links']['Flights'])


def live_panel(s, row, build):
    import streamlit as st
    ss=st.session_state
    key=api_key()
    if not key:
        st.caption('In-app price search is off. Use provider links or add a SerpApi key in server settings.')
        return
    st.subheader('Compare rental cars' if ss.get('compare_kind')=='Car rental' else 'Compare travel options')
    city=row['city_or_region']+', '+row['country']
    kind=ss.get('compare_kind') or st.radio('Search for',list(s['links']),horizontal=True,key='service_'+s['place'])
    age=30
    one_way=False
    if kind=='Car rental':
        if rental_fix(s):
            return
        pickup,dropoff=rental_window(s)
        st.markdown(f"**{s['airport']} · {pickup:%b %d, %Y} at {rental_clock(pickup)} – {dropoff:%b %d, %Y} at {rental_clock(dropoff)} · {rental_duration(pickup,dropoff)}**")
        st.caption(f"Minimum seats · {s['people']}")
        age=st.number_input('Driver age',18,99,30)
        note="Check the driver’s age, then search and select a car. Times are local to the rental airport."
    elif kind=='Flights':
        from planner import flight_link
        selected=s.get('choices',{}).get('Flights',{})
        trip_type=st.radio('Flight type',['Round trip','One way'],horizontal=True,
                           index=int(selected.get('one_way',False)),key='flight_type')
        one_way=trip_type=='One way'
        s=dict(s,one_way=one_way,links=dict(s['links'],Flights=flight_link(s,one_way)))
        if one_way:
            st.markdown(f"**{s['origin']} → {s['airport']} · {s['start']:%b %d, %Y}**")
        else:
            end=s['start']+timedelta(days=s['days']-1)
            st.markdown(f"**{s['origin']} ⇄ {s['airport']} · {s['start']:%b %d, %Y} – {end:%b %d, %Y}**")
        note=f"{trip_type} · Economy · One adult fare × {s['people']}. Check group availability."
    else:
        checkin,checkout=hotel_dates(s)
        nights=(checkout-checkin).days
        if nights<=0:
            st.info('No overnight stay fits between arrival and departure. Change your flight or extend the trip.')
            return
        st.markdown(f'**Check-in {checkin:%b %d, %Y} · Check-out {checkout:%b %d, %Y}**')
        guests='1 adult' if s['people']==1 else f"{s['people']} adults"
        note=f"{city} · {nights} night{'s' if nights!=1 else ''} · {guests}. For child rates or multiple rooms use external search."
    st.caption(note+' Prices can change. Confirm totals with the provider.')
    cache=ss.setdefault('price_results',{})
    token=('paired' if kind=='Flights' else kind,s['place'],s['origin'],s['airport'],s['start'],s['days'],s['people'],s['currency'],age)
    if kind=='Car rental':
        token+=rental_window(s)
    elif kind=='Hotels':
        token+=hotel_dates(s)
    if one_way:
        token+=('one_way',)
    now=time.time()
    for k,(stamp,_) in list(cache.items()):
        if now-stamp>=TTL:
            del cache[k]
    if kind=='Hotels':
        st.caption('Google Hotels via SerpApi · Choose a stay here to update check-in, checkout and your budget together.')
    label={'Hotels':'Compare Google Hotels','Flights':'Search round trips','Car rental':'Search rental cars'}[kind]
    if one_way:
        label='Search one-way flights'
    if token not in cache and st.button(label,key='fetch_'+kind,type='primary'):
        with st.spinner('Checking prices…'):
            try:
                guard=CallGuard(limit=2 if not one_way and kind in ('Flights','Car rental') else 1)
                ss.search_trace=[]
                items=asyncio.run(search(s,kind,city,age,key,guard=guard,trace=ss.search_trace))
                stamp=time.time()
                cache[token]=(stamp,items)
                if kind=='Flights' and not one_way and items:
                    # Pair one outbound only. Other departures require a user action.
                    pending=(token,stamp,0)
                    returns=asyncio.run(search(s,kind,city,age,key,outbound=items[0],guard=guard,trace=ss.search_trace))
                    cache[pending]=(stamp,returns)
                    if returns:
                        ss.outbound_pick=pending
                    else:
                        st.info('No matching return for the first departure. Try another outbound flight.')
            except Unavailable as exc:
                if kind=='Flights':
                    flight_fallback(s,str(exc))
                else:
                    st.warning(str(exc))
            except (StopCalls,httpx.HTTPError,OSError,ValueError,KeyError,TypeError,AttributeError):
                st.warning('Search unavailable or timed out. Use the provider link or retry manually.')
    if token not in cache:
        return
    stamp,items=cache[token]
    st.caption('Retrieved '+time.strftime('%H:%M UTC',time.gmtime(stamp))+' via SerpApi · Results reused for 10 minutes. Selecting replaces that service in your plan.')
    if not items and kind=='Flights':
        flight_fallback(s,'No matching fares were returned for these dates.',alternatives=True)
        return
    if not items:
        st.info('No matching priced options. Open External search links below.')
    outbound=None
    if kind=='Flights' and not one_way:
        pending=ss.get('outbound_pick')
        if pending is None:
            # Reopen the cached pair when revisiting a saved flight.
            saved=s.get('choices',{}).get('Flights',{})
            for index in range(len(items)):
                candidate=(token,stamp,index)
                pairs=cache.get(candidate,(None,[]))[1]
                if pairs and (pending is None or any(saved==dict(pair,expires=stamp+TTL) for pair in pairs)):
                    pending=candidate
        if pending and pending[:2]==(token,stamp) and pending in cache:
            outbound=items[pending[2]]
            st.caption('Round trips for one departure, sorted by total price. Change the outbound to compare other departures.')
            if st.button('Change outbound'):
                ss.outbound_pick=(token,stamp,None)
                st.rerun()
            items=cache[pending][1]
            if not items:
                flight_fallback(s,'No matching return. Choose another outbound flight.',alternatives=True)
                return
        else:
            st.markdown('**Other departures**')
            st.caption('Prices shown are round-trip estimates for your group. Each new outbound choice searches for matching returns.')
    for i,item in enumerate(items):
        with st.container(border=True):
            a,b=st.columns([3,1])
            if kind=='Flights':
                a.text('Outbound · '+item['name'])
                a.caption(item['detail'])
                if outbound:
                    a.text('Return · '+item['return_name'])
                    a.caption(item['return_detail'])
                b.caption('One-way total' if one_way else ('Round-trip total' if outbound else 'Round trip from'))
            else:
                a.text(item['name'])
                a.text(item['detail'])
            if kind=='Car rental':
                b.caption('Rental total')
                a.caption(rental_average(s,item['amount']))
            b.write(money(Decimal(item['amount']),s['currency']))
            selected=s.get('choices',{}).get(kind,{})
            active=selected==dict(item,expires=stamp+TTL)
            if active:
                b.success('In itinerary')
                continue
            if kind=='Flights' and not one_way and not outbound:
                if b.button('View round trips',key=f'returns_{stamp}_{i}',type='primary',width='stretch'):
                    if time.time()-stamp>=TTL:
                        st.warning('Search again for a current price.')
                        return
                    pending=(token,stamp,i)
                    if pending not in cache:
                        try:
                            with st.spinner('Finding matching return flights…'):
                                ss.search_trace=[]
                                returns=asyncio.run(search(s,kind,city,age,key,outbound=item,trace=ss.search_trace))
                            cache[pending]=(stamp,returns)
                        except (Unavailable,StopCalls,httpx.HTTPError,OSError,ValueError,KeyError,TypeError,AttributeError):
                            flight_fallback(s,'Return search unavailable. Choose another outbound flight.')
                            return
                    ss.outbound_pick=pending
                    st.rerun()
                continue
            action='Select round trip' if outbound else 'Select car'
            if one_way:
                action='Select one-way flight'
            if kind=='Hotels':
                action='Replace hotel' if selected else 'Add to itinerary'
            draft=dict(s.get('choices',{}))
            draft[kind]=dict(item,expires=stamp+TTL)
            reset_hotel=kind=='Flights' and changes_stay(s,draft)
            if reset_hotel:
                checkin,checkout=hotel_dates(dict(s,choices=draft))
                a.caption(f'Arrival changes check-in to {checkin:%b %d}. Selecting this flight removes the previous hotel price. Choose a new stay after selection.')
                action='Select flight and remove hotel'
            if b.button(action,key=f'pick_{kind}_{stamp}_{i}',type='primary',width='stretch'):
                if time.time()-stamp>=TTL:
                    st.warning('Search again for a current price.')
                    return
                if reset_hotel:
                    del draft['Hotels']
                try:
                    ss.plan,ss.trace=build(dict(ss.request,choices=draft))
                except (ValueError,StopCalls):
                    st.error('Unable to verify the new plan. Review your selection and try again.')
                    return
                if reset_hotel:
                    st.toast('Flight saved. Use Add hotel to compare prices for the updated dates.')
                if kind=='Hotels':
                    st.toast('Hotel saved · Itinerary and budget updated')
                ss.pop('outbound_pick',None)
                ss.pop('compare_kind',None)
                ss.review='review'
                ss.revision+=1
                st.rerun()
