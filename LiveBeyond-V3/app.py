"""LiveBeyond V3 preview."""
import calendar
from base64 import b64encode
from datetime import date, timedelta, time as local_time
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
import streamlit as st
from observability import configure
from dietary import DEFAULT, PREFERENCES, nearby_search, missing_meal
from choices import hotel_dates, edit_choices, money, rental_duration, rental_window
from decimal import Decimal
from live_search import live_panel, api_key
from planner import transfer_note, airport_distance, flight_link, ROOT, PLACES, build, CURRENCIES, arrival_airports
from routes import airport_data
from lodging import STAY_OPTIONS, FIXED_TRAVELERS, traveler_count, stay_error
from travel_rag import ask
from v3_eval.call_guard import StopCalls

from travel_rag import CLOUD
edition = "Cloud preview" if CLOUD else "Local preview"
st.set_page_config(page_title="LiveBeyond 3 · Trip studio",page_icon="🌿",layout="wide",initial_sidebar_state="auto")
try:
    tracing_settings = {k:st.secrets[k] for k in ('LANGFUSE_ENABLED','LANGFUSE_BASE_URL',
                        'LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY') if k in st.secrets}
except FileNotFoundError:
    tracing_settings = {}
trace_history = st.session_state.setdefault('trace_history',[])
tracing_status = configure(trace_history,tracing_settings)
del tracing_settings
st.html("""<style>
.block-container{max-width:1110px;padding-top:3.6rem;padding-bottom:4rem}
.lb-bar,.lb-hero{display:flex;justify-content:space-between;align-items:center}
.lb-bar{color:#095c53;font: bold 29px Georgia;margin-bottom:6px}
.lb-bar span,.lb-hero small{font:600 11px system-ui;letter-spacing:2px;text-transform:uppercase}
.lb-hero{flex-direction:column;align-items:flex-start;justify-content:center;background-size:cover;
background-position:center 48%;padding:clamp(22px,5vw,55px);min-height:228px;border-radius:24px;color:white}
.lb-hero b{font: bold clamp(34px,6vw,68px)/1.1 Georgia;letter-spacing:-1px;margin:12px 0}
.lb-hero small{color:#ffdfad}.lb-hero span{font:16px/1.5 system-ui}
[data-testid=stForm],.st-key-trip_fields{background:white;border-radius:20px;padding:22px}
h2,h3{font-family:Georgia,serif!important;color:#094f48}
[class*="st-key-card_"] {background:white;border:1px solid #dde6e4;border-radius:15px;
  box-shadow:0 3px 12px #123b420a;padding:0!important;overflow:hidden}
[class*="st-key-photo_"] button {aspect-ratio:1.7;height:auto;border:none;border-radius:0;
  background-position:center;background-size:cover;transition:filter .2s}
[class*="st-key-photo_"] button:hover {filter:brightness(.9)}
[class*="st-key-photo_"] button p {position:absolute;clip-path:inset(50%)}
.caption {padding:0 16px;color:#163934;font:bold clamp(17px,1.55vw,22px) Georgia;line-height:1.2}
.country {display:flex;align-items:center;gap:5px;font:14px sans-serif;color:#536e69;margin-top:7px}
[class*="st-key-open_"] {padding:0 16px 16px}
[class*="st-key-open_"] button {background:#09685f;color:white;border:0;min-height:42px}
[class*="st-key-open_"] button p {font-weight:600}
[class*="st-key-open_"] button:hover {background:#064b46;color:white}
 .lb-price{background:#f1f8f6;border:1px solid #c7e1db;border-radius:18px;padding:18px 22px;color:#113d39}
.lb-price-row{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.lb-price strong{display:block;font:700 clamp(24px,3vw,32px)/1.25 system-ui;letter-spacing:-.6px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.lb-price small{display:block;font:500 14px/1.6 system-ui;color:#415e59}
.lb-price-side{text-align:right;font:600 16px/1.45 system-ui}
.lb-price-foot{border-top:1px solid #c7e1db;margin-top:12px;padding-top:10px;font:14px/1.4 system-ui}
.lb-price-over{color:#9a3412;font-weight:700}
@media(max-width:550px){.lb-price-side{text-align:left}.lb-price{padding:16px}}
.st-key-guide_window{background:#fff;border-radius:20px!important;border-color:#d3e4df!important;
  box-shadow:0 6px 24px #103c360a;padding:clamp(12px,2vw,22px)!important}
.st-key-guide_thread{scrollbar-width:thin;scrollbar-color:#a6c7bf transparent;overflow-wrap:anywhere}
.st-key-guide_thread [data-testid="stChatMessage"]{background:transparent;padding:6px 4px}
.st-key-guide_thread [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]){
  background:#eaf5f1;border-radius:16px 16px 4px 16px;padding:10px 14px;margin-left:auto;max-width:88%;width:fit-content}
.lb-guide-title{font:700 clamp(21px,2.5vw,26px)/1.25 Georgia,serif;color:#104b44;margin:0!important;padding:0!important;overflow-wrap:anywhere}
.lb-guide-kicker{font:650 11px/1.4 system-ui;letter-spacing:1.5px;color:#087169;margin-bottom:6px}
.st-key-guide_prompts{gap:8px!important}
.st-key-guide_prompts button{border-radius:24px;background:#f3faf7;color:#075e54;border-color:#d3e4df}
.st-key-guide_prompts button p{font-size:14px}
.lb-intro span{font:700 12px/1.4 system-ui;letter-spacing:1.5px;color:#09685f;text-transform:uppercase}
.lb-intro h1{font:bold clamp(30px,4vw,46px)/1.1 Georgia;color:#113e38;margin:8px 0!important;padding:0!important}
.lb-intro p{margin:0;color:#465e59}
[data-testid="stCaptionContainer"]{opacity:1!important;color:#45635e!important}
[data-testid="stCaptionContainer"] p{color:#45635e!important}
[class*="st-key-photo_"] button:focus-visible{outline:3px solid white!important;outline-offset:-6px;box-shadow:inset 0 0 0 4px #07564f}
@media(max-width:650px){
 .lb-hero{min-height:142px;padding:18px;border-radius:16px}
 .lb-hero b{font-size:30px;margin:8px 0}
 .lb-hero span{display:none}
 [data-testid=stForm],.st-key-trip_fields{padding:14px}
 [class*="st-key-photo_"] button{aspect-ratio:2.35}
 .country{font-size:13px}
}
[data-testid="stMain"] button[kind="primary"]:enabled,
[data-testid="stMain"] button[kind="primaryFormSubmit"]:enabled{
  background:#064b46;border-color:#064b46;color:#fff;min-height:44px}
[data-testid="stMain"] button[kind^="primary"]:enabled:hover{background:#033832;border-color:#033832}
[data-testid="stMain"] button[kind^="primary"]:focus-visible{outline:3px solid #158477;outline-offset:3px}
</style>""")

ss=st.session_state


@st.cache_resource
def airport_options():
    # Keep the IATA code as the widget value for routing and provider queries.
    labels = {}
    for iata, airport in sorted(airport_data().items()):
        location = ', '.join(dict.fromkeys(
            airport[k] for k in ('city', 'subd', 'country') if airport[k]
        ))
        labels[iata] = f"{iata} · {location} — {airport['name']}"
    return tuple(labels), labels


def choose(name=None):
    ss.current=name
    for k in ('plan','trace','search_trace','messages','review','request','panel','price_results','compare_kind','outbound_pick','previous_stay','group_sizes'):
        ss.pop(k,None)


def photo_url(row):
    photo=ROOT/'photos'/(Path(urlsplit(row['image_url']).path).name+'.jpg')
    return 'url(data:image/jpeg;base64,'+b64encode(photo.read_bytes()).decode()+')' if photo.exists() else 'none'


def reset_filters():
    for key in ('region','pick','month','daily_limit'):
        ss.pop(key,None)



def open_destination():
    if ss.destination_search:
        choose(ss.destination_search)


with st.sidebar:
    st.html('<div class="lb-bar">◈ LiveBeyond</div>')
    st.caption('Life is bigger than your routine.')
    codes,labels=airport_options()
    code=st.selectbox('Departure airport',codes,index=codes.index('PHX'),
                      format_func=labels.__getitem__,key='origin_airport',icon=':material/flight_takeoff:')
    st.caption('Search by city, airport name or code.')
    st.html('<h3 style="border-top:1px solid #bacfc9;margin:0;padding:16px 0 0;font-size:1.2rem">Filters</h3>')
    region=st.selectbox('Continent',['All continents']+sorted({r['continent'] for r in PLACES.values()}),
                        key='region')
    options=sorted(p for p,r in PLACES.items() if region=='All continents' or r['continent']==region)
    if ss.get('pick') not in ['All places',*options]:
        ss.pop('pick',None)
    picked=st.selectbox('Place',['All places']+options,key='pick')
    month=st.selectbox('Best month to visit',['Any month',*list(calendar.month_name)[1:]],key='month')
    ceiling=max(int(r['daily_budget_usd']) for r in PLACES.values())
    limit=st.slider('Max daily budget per traveler (USD)',0,ceiling,ceiling,format='$%d',
                    key='daily_limit')
    if ss.get('current'):
        st.caption('Filters apply when you return to Explore destinations.')
    st.button('Reset filters',icon=':material/restart_alt:',on_click=reset_filters,width='stretch')

place=ss.get('current')
if place not in PLACES:
    st.html("""<header class="lb-intro"><span>LiveBeyond · AI travel assistant</span>
      <h1>Where will you go next?</h1>
      <p>Explore destinations, plan your trip and ask the AI guide.</p></header>""")
    eligible=[p for p in options if picked in ('All places',p) and
              (month=='Any month' or month in PLACES[p]['best_months'].split(','))]
    results=[p for p in eligible if int(PLACES[p]['daily_budget_usd'])<=limit]
    if results:
        st.selectbox('Find a destination',results,index=None,key='destination_search',
                     placeholder='Search destinations',icon=':material/search:',on_change=open_destination)
    st.caption(f'{len(results)} of {len(PLACES)} destinations · From {code} · Change airport and filters in the sidebar')
    if not eligible:
        st.info(f"Recommended months for {picked} are {PLACES[picked]['best_months'].replace(',',', ')}."
                if picked in PLACES else f'No recommended destinations for {month} in this region.')
    elif not results:
        minimum=min(int(PLACES[p]['daily_budget_usd']) for p in eligible)
        st.info(f'Daily estimates for this selection start at USD {minimum} per traveler.')
    for offset in range(0,len(results),3):
        for i,(col,name) in enumerate(zip(st.columns(3),results[offset:offset+3]),offset):
            item=PLACES[name]
            with col,st.container(key=f'card_{i}',gap='small'):
                st.html(f'<style>.st-key-photo_{i} button {{background-image:{photo_url(item)}}}</style>')
                st.button(name,key=f'photo_{i}',width='stretch',on_click=choose,args=(name,))
                st.html(f"""<div class="caption">{escape(name)}
                    <div class="country">{escape(item['country'])} · Est. USD {item['daily_budget_usd']} / person / day</div></div>""")
                st.button('View Details & Chat',icon=':material/chat_bubble_outline:',key=f'open_{i}',help=f"Plan a trip to {name}",
                          width='stretch',on_click=choose,args=(name,))
    st.stop()
st.button('← Explore destinations',key='back',on_click=choose,type='tertiary')
row=PLACES[place]
image=photo_url(row)
st.html(f"""<div class="lb-hero" style="background-color:#11564f;background-image:linear-gradient(90deg,#032c2bed,#032c2b88),{image}">
<small>{escape(row['city_or_region'])} &nbsp; / &nbsp; {escape(row['country'])}</small>
<b>{escape(place)}</b><span>Life is bigger than your routine.</span></div>""")
plan,chat=st.tabs(['Plan a trip','AI Travel Guide'],key='panel')
with plan:
    if ss.get('plan',{}).get('choices'):
        st.caption('Rebuilding clears approval. Changing trip dates, destination, airport, travelers or currency requires new prices.')
    # Select the stay type first. Only the build button runs the planner.
    with st.container(key='trip_fields',border=True):
        st.caption(f'Departing from {code} · Change airport in the sidebar')
        arrivals=arrival_airports(place)
        arrival=next(iter(arrivals))
        if len(arrivals)>1:
            arrival=st.selectbox('Arrival airport',list(arrivals),format_func=arrivals.get,key='arrival_'+place)
            if arrival!=row['nearest_airport'][-4:-1]:
                st.caption(f'{airport_distance(place,arrival)} km straight-line distance · '+transfer_note(place,arrival))
        b,c=st.columns([2,1])
        start=b.date_input('Trip start',date.today()+timedelta(days=21),min_value=date.today())
        days=c.number_input('Days',2,7,3)
        a,b=st.columns([2,1])
        party=a.selectbox('Stay preference',STAY_OPTIONS,key='stay_preference')
        fixed=FIXED_TRAVELERS.get(party)
        if fixed is not None:
            ss.travelers=fixed
        elif ss.get('previous_stay')!=party:
            ss.travelers=ss.get('group_sizes',{}).get(party,4)
        people=b.number_input('Travelers',1,12,key='travelers',disabled=fixed is not None,
                              help='Solo sets 1 traveler and Couple sets 2. Choose Family or Friends / group to edit.')
        ss.previous_stay=party
        count_error=stay_error(party,people)
        if count_error:
            st.error(count_error)
        elif fixed is None:
            ss.setdefault('group_sizes',{})[party]=people
        a,b=st.columns([2,1])
        budget=a.number_input('Total trip budget · all travelers',value=None,min_value=0.0,
                              placeholder='Optional',key='budget',format='%.2f')
        currency=b.selectbox('Currency',CURRENCIES,key='currency')
        b,c=st.columns([2,1],vertical_alignment='bottom')
        diet=b.selectbox('Dietary preference',PREFERENCES,key='diet',
                         help='Personalizes dining suggestions and guide answers after you build the trip. No meals are ordered.')
        car=c.checkbox('Include car rental')
        rental={}
        rental_error=False
        old_plan=ss.get('plan',{})
        replacing=False
        if car:
            end=start+timedelta(days=days-1)
            left,right=st.columns(2)
            period=f'{start}_{end}'
            pickup=left.date_input('Car pickup',start,min_value=start,max_value=end,
                                   key='pickup_'+period)
            dropoff=right.date_input('Car return',end,min_value=start,max_value=end,
                                     key='dropoff_'+period)
            pickup_time=left.time_input('Pickup time',local_time(10),step=60,key='pickup_time_'+period)
            dropoff_time=right.time_input('Return time',local_time(10),step=60,key='dropoff_time_'+period)
            rental=dict(pickup=pickup,dropoff=dropoff,pickup_time=pickup_time.strftime('%H:%M'),
                        dropoff_time=dropoff_time.strftime('%H:%M'))
            try:
                window=rental_window(dict(start=start,days=days,**rental))
                st.caption(f'{rental_duration(*window)} · Times are local to {arrival}.')
            except ValueError as exc:
                rental_error=True
                st.error(str(exc))
            replacing=('Car rental' in old_plan.get('choices',{}) and
                       any(old_plan.get(k,'10:00')!=v for k,v in rental.items()))
        submit=st.button('Update rental dates' if replacing else 'Build my itinerary',
                         type='primary',width='stretch',disabled=bool(count_error or rental_error))
    draft=dict(place=place,origin=code,airport=arrival,start=start,days=days,people=people,
               party=party,diet=diet,car=car,budget=budget,currency=currency,**rental)
    previous=ss.get('plan',{})
    changed={k for k,v in draft.items() if ss.get('request',{}).get(k)!=v}
    adding_car=bool(previous) and car and not previous.get('car')
    removing_car=bool(previous) and not car and previous.get('car')
    rental_fields={'car','pickup','dropoff','pickup_time','dropoff_time'}
    if previous.get('car'):
        for k in ('pickup_time','dropoff_time'):
            if k not in ss.request and draft.get(k)=='10:00':
                changed.discard(k)
                ss.request[k]='10:00'
    apply_window=ss.pop('apply_rental_window',False)
    new_dates=bool(previous) and car and bool(changed & (rental_fields-{'car'}))
    auto_compare=new_dates and changed<=rental_fields and (not replacing or apply_window)
    switch=ss.pop('airport_switch',None)
    switching=bool(switch and switch[:2]==(place,arrival) and changed=={'airport'})
    if (submit or auto_compare or switching) and not (count_error or rental_error):
        keep=changed <= {'budget','diet'} | rental_fields
        saved=dict(previous.get('choices',{})) if keep else {}
        airport_only=changed=={'airport'}
        if airport_only:
            if hotel_dates(previous)==hotel_dates(draft) and 'Hotels' in previous.get('choices',{}):
                saved['Hotels']=previous['choices']['Hotels']
        if not car or new_dates:
            saved.pop('Car rental',None)
        try:
            new_plan,new_trace=build(dict(draft,choices=saved))
        except (ValueError,StopCalls) as exc:
            st.error(str(exc))
        else:
            ss.request=draft
            ss.pop('search_trace',None)
            ss.plan,ss.trace=new_plan,new_trace
            ss.revision=ss.get('revision',0)+1
            ss.review='review' if saved else 'edit'
            ss.pop('outbound_pick',None)
            ss.pop('compare_kind',None)
            if adding_car or new_dates or (car and not previous):
                if api_key():
                    if saved:
                        ss.compare_kind='Car rental'
                    else:
                        ss['service_'+place]='Car rental'
                else:
                    ss.review='edit'
            if switching:
                ss.flight_type='One way' if switch[2] else 'Round trip'
                if saved:
                    ss.compare_kind='Flights'
                else:
                    ss['service_'+place]='Flights'
            if not keep and previous.get('choices')!=saved and previous.get('choices'):
                st.info('Trip details changed. Check prices again for the updated trip.')
    pending_changes='plan' in ss and draft!=ss.get('request')
    if pending_changes:
        if ss.get('review')=='approved':
            ss.review='review'
        if rental_error:
            pass
        elif replacing and changed<=rental_fields:
            st.info('Update rental dates to replace the previous car quote. Your other selections will stay saved.')
        elif removing_car and changed<=rental_fields:
            st.info('Click Build my itinerary to remove the rental and keep your other selections.')
        elif adding_car:
            st.info('You also changed trip details. Click Build my itinerary to apply them and compare rental cars.')
        else:
            st.warning(f"Your previous plan from {ss.plan['origin']} is saved. Rebuild for the new details or restore your previous inputs to review it.")
    elif 'plan' not in ss:
        st.subheader('When to go')
        st.write(row['best_months'].replace(',',', ')+' · '+row['season_notes'])
        st.caption('Open the AI Travel Guide for local favorites, trails and practical travel advice.')
    else:
        s=ss.plan
        saved=s.get('choices',{})
        if car and not api_key() and ss.get('review')=='edit':
            st.info('Search for a rental, then enter the car name and full rental price under Your selections.')
            st.link_button('Search rental cars on KAYAK',s['links']['Car rental'])
        end=s['start']+timedelta(days=s['days']-1)
        summary=f"{s['start']:%b %d} – {end:%b %d, %Y} · {s['origin']} → {s['airport']} · {traveler_count(s['people'])} · {s['party']}"
        if diet!=DEFAULT:
            summary+=f' · {diet} dining'
        st.caption(summary)
        checkin,checkout=hotel_dates(s)
        if checkin>s['start'] and 'Hotels' not in saved and not ss.get('compare_kind') and checkin<checkout:
            nights=(checkout-checkin).days
            stay_label='1 night' if nights==1 else f'{nights} nights'
            st.info(f'Hotel dates based on flight arrival · {checkin:%b %d} – {checkout:%b %d} · {stay_label}.')
        if diet!=DEFAULT:
            if len(s['highlights'])>1:
                meal,url=s['highlights'][1]
                st.markdown(f'**{diet} dining** · {meal} [Menu or listing ↗]({url})')
            else:
                st.caption(missing_meal(place,diet))
                st.link_button(f'Search for {diet.lower()} restaurants on Google Maps ↗',nearby_search(row,diet))
        if saved:
            total=Decimal(s['selected_total'])
            currency=s['currency']
            budget_line=''
            if s.get('budget') is not None:
                remaining=Decimal(str(s['budget']))-total
                status='Over budget by' if remaining<0 else 'Budget remaining'
                style='lb-price-over' if remaining<0 else ''
                budget_line=f'<div class="{style}">{status} · {money(abs(remaining),currency)}</div>'
            st.html(f"""
                <section class="lb-price" aria-label="Price summary">
                  <div class="lb-price-row">
                    <div><small>Estimated total for your group</small>
                      <strong>{money(total,currency)}</strong></div>
                    <div class="lb-price-side">
                      {money(total/s['people'],currency)}<small>Average per traveler</small>
                    </div>
                  </div>
                  <div class="lb-price-row lb-price-foot">
                    <span>Includes only your selected items. Final prices may vary.</span>
                    {budget_line}
                  </div>
                </section>""")
        if not saved or ss.get('compare_kind') in s['links']:
            if saved and st.button('← Back to your selections'):
                ss.pop('outbound_pick',None)
                ss.pop('compare_kind',None)
                st.rerun()
            live_panel(s,row,build)
        if not saved and api_key():
            with st.expander('Enter prices from another site',expanded=False):
                edit_choices(s,build)
        elif not ss.get('compare_kind'):
            edit_choices(s,build,can_search=bool(saved and api_key()))
        with st.expander('Day-by-day itinerary' if saved else 'Day-by-day itinerary and budget',expanded=False):
            if not saved and s.get('budget_note'):
                st.info(s['budget_note'])
            for n,items in enumerate(s['itinerary']):
                with st.container(border=True):
                    st.markdown(f"**Day {n+1} · {(s['start']+timedelta(days=n)):%a, %b %d}**")
                    for text,url in items:
                        st.text(text)
                        if url:
                            st.markdown(f'[Guide source]({url})')
            if 'Hotels' not in s.get('choices',{}):
                h=s['lodging']
                st.caption(s['party'].upper()+' STAY · GUIDE PICK')
                st.markdown(f"**{h['hotel']}** · {h['area']}")
                st.write(h['reason'])
                st.markdown(f"[Property source]({h['url']})")
        if ss.get('review')!='approved':
            with st.expander('External search links',expanded=False):
                st.caption('Selections made on other sites won’t sync automatically.')
                for label,url in s['links'].items():
                    if label=='Hotels' and checkin>=checkout:
                        continue
                    if label=='Flights' and 'flight_type' in ss:
                        url=flight_link(s,ss.flight_type=='One way')
                    st.link_button('Open '+label.lower()+' search',url,width='stretch')
        if not CLOUD:
            with st.expander('Planner timings · this request'):
                st.caption('Critic · '+('Passed at build time' if s.get('checked') else 'Review required')+
                           f" · {len(s.get('repairs',[]))} corrections")
                st.table([{'Step':k,'Milliseconds':v} for k,v in ss.trace.items()])
                if ss.get('search_trace'):
                    st.caption('Last live search · provider steps')
                    st.table(ss.search_trace)
with chat, st.container(key='guide_window',border=True):
    messages=ss.setdefault('messages',[])
    with st.container(horizontal=True,vertical_alignment='center'):
        st.html(f'<div class="lb-guide-kicker">✦ TRAVEL GUIDE</div>'
                f'<h3 class="lb-guide-title">Ask about {escape(place)}</h3>')
        clear_slot=st.empty()
    active_diet=ss.get('plan',{}).get('diet',DEFAULT)
    if active_diet!=DEFAULT:
        st.caption(f'Dining preference · {active_diet}')
    thread_slot=st.empty()
    choice=None
    with st.container(horizontal=True,key='guide_prompts'):
        for label,q in [('Things to do','What to do here?'),('Dining','Dining options?'),('Vegetarian cafés','Which cafés serve vegetarian food?') if active_diet==DEFAULT else ('Meal ideas','What should I eat?'),('Getting there','How do I get there?')]:
            if st.button(label):
                choice=q
    q=st.chat_input('Ask a travel question…',max_chars=400,key='ask_'+place) or choice
    st.caption('Answers use destination guides. Keep contact and payment details private.')
    if messages or (q and q.strip()):
        thread=thread_slot.container(height=340,border=False,autoscroll=True,key='guide_thread')
    if q and q.strip():
        if CLOUD:
            import cloud_assets
            if cloud_assets.encoder_ready():
                cloud_assets.prepare_place(place)
        with thread, st.spinner('Checking the destination guide…'):
            import re
            if not pending_changes and ss.get('plan',{}).get('budget_note') and re.fullmatch(
                r"(?:what is |what's |show )?(?:our |my )?(?:total |trip |group )*budget[?.! ]*",q.strip(),re.I):
                reply=dict(answer=ss.plan['budget_note'],sources={})
            else:
                reply=ask(place,q.strip(),previous=messages[-1][0] if messages else '',origin=code,diet=active_diet,group=party,arrival=arrival)
            messages.append((q,reply))
            del messages[:-10]
    if not messages:
        thread_slot.markdown('Choose a topic or ask your own travel question.')
    else:
        clear_slot.button('Clear conversation',type='tertiary',icon=':material/delete_outline:',
                          on_click=messages.clear)
        with thread:
            for question,reply in messages:
                with st.chat_message('user'):
                    st.text(question)
                with st.chat_message('assistant',avatar=':material/auto_awesome:'):
                    st.text(reply['answer'])
                    if reply.get('dining_search'):
                        st.link_button('Search restaurants on Google Maps ↗',nearby_search(row,reply['dining_search']))
                    if reply['sources']:
                        with st.expander('Sources'):
                            for num,doc in reply['sources'].items():
                                st.text(f"[{num}] "+doc.get('fields',doc['topic']))
                                if doc.get('url','').startswith('https://'):
                                    st.markdown(f"[Read source {num}]({doc['url']})")


if not CLOUD:
    with st.expander('Observability · recent requests'):
        st.caption(tracing_status)
        if not trace_history:
            st.caption('Build a plan, search for prices or ask the guide to see step timings.')
        for report in reversed(trace_history):
            first=report['steps'][0]
            st.markdown(f"**{first['Step']}** · {first['Outcome']} · {first['ms']} ms")
            if report.get('export_error'):
                st.caption('Trace recording interrupted. Local timings are available.')
            elif report['trace_id']:
                st.caption('Langfuse trace ID · '+report['trace_id'])
            st.table(report['steps'])
