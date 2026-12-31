"""Manual quotes are unverified group totals. Never accept a checkout URL."""
from datetime import datetime, timedelta
from decimal import Decimal
from html import escape
import re
from v3_eval.call_guard import StopCalls
from observability import step
import time


def money(value, code):
    return f"{code} {value:,.{0 if code == 'JPY' else 2}f}"


def hotel_dates(s):
    """Provider arrival times are local to the destination airport."""
    flight = s.get('choices', {}).get('Flights', {})
    start = s['start']
    try:
        arrival = datetime.fromisoformat(flight['evidence']['out']['arrival']).date()
    except (KeyError, ValueError, TypeError):
        arrival = start
    return max(start, arrival), start + timedelta(days=s['days']-1)


def changes_stay(s, draft):
    return ('Hotels' in s.get('choices', {}) and 'Hotels' in draft
            and hotel_dates(s) != hotel_dates(dict(s, choices=draft)))


def rental_window(s):
    start=s['start']
    end=start+timedelta(days=s['days']-1)
    pickup=s.get('pickup',start)
    dropoff=s.get('dropoff',end)
    first=datetime.combine(pickup,datetime.strptime(s.get('pickup_time','10:00'),'%H:%M').time())
    last=datetime.combine(dropoff,datetime.strptime(s.get('dropoff_time','10:00'),'%H:%M').time())
    if not start<=pickup<=dropoff<=end or first>=last:
        raise ValueError('Choose a return after pickup, within the trip dates.')
    return first,last


def rental_dates(s):
    return tuple(t.date() for t in rental_window(s))


def rental_clock(t):
    return t.strftime('%I:%M %p' if t.minute else '%I %p').lstrip('0')


def rental_duration(pickup,dropoff):
    delta=dropoff-pickup
    days=delta.days
    minutes=delta.seconds//60
    if not minutes:
        return f"{days} rental day{'s' if days!=1 else ''}"
    return ' '.join(f'{n}{unit}' for n,unit in ((days,'d'),(minutes//60,'h'),(minutes%60,'m')) if n)


def rental_average(s,amount):
    first,last=rental_window(s)
    if (last-first).seconds:
        return 'Total for '+rental_duration(first,last)
    return money(Decimal(amount)/(last-first).days,s['currency'])+' per day on average'


def rental_conflicts(s):
    """Only compare local timestamps at the selected airport."""
    flight=s.get('choices',{}).get('Flights',{})
    proof=flight.get('evidence',{})
    first,last=rental_window(s)
    issues=[]
    for leg,field in [('out','arrival'),('back','depart')]:
        if leg=='back' and flight.get('one_way'):
            continue
        try:
            t=datetime.fromisoformat(proof[leg][field])
            if t.tzinfo:
                continue
        except (KeyError,TypeError,ValueError):
            continue
        if leg=='out' and first<=t:
            issues.append(f'Flight arrives {t:%b %d} at {rental_clock(t)}. Move pickup after arrival.')
            first=t+timedelta(hours=1)
        if leg=='back' and last>=t:
            issues.append(f'Flight departs {t:%b %d} at {rental_clock(t)}. Return the rental before the flight home.')
            last=t-timedelta(hours=3)
    return issues,first,last


def apply_rental_window(period,first,last):
    import streamlit as st
    for key,t in (('pickup',first),('dropoff',last)):
        st.session_state[key+'_'+period]=t.date()
        st.session_state[key+'_time_'+period]=t.time()
    st.session_state.apply_rental_window=True


def rental_fix(s):
    import streamlit as st
    issues,first,last=rental_conflicts(s)
    if not issues:
        return False
    for issue in issues:
        st.warning(issue)
    end=s['start']+timedelta(days=s['days']-1)
    if first<last and s['start']<=first.date()<=last.date()<=end:
        st.caption(f"Suggested at {s['airport']} · {first:%b %d} at {rental_clock(first)} – {last:%b %d} at {rental_clock(last)}. Check transfer time and desk hours.")
        if 'Car rental' in s.get('choices',{}):
            st.caption('Using these times clears only the rental quote. Search again for an updated price.')
        st.button('Use suggested rental times',on_click=apply_rental_window,
                  args=(f"{s['start']}_{end}",first,last),type='primary')
    else:
        st.info('Adjust the rental dates or times above, change flights or remove the rental.')
    return True


def validate(choices, allowed, code):
    for kind, item in choices.items():
        name = item['name']
        if kind not in allowed or not name.strip() or len(name)>80:
            raise ValueError('Check the selection name and trip options.')
        if re.search(r'https?://|www\.|@|(?:\d[ -]?){12}|[<>\r\n]', name, re.I):
            raise ValueError('Enter only a name or flight number, without links or private details.')
        raw = str(item['amount'])
        if not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,2})?',raw) or Decimal(raw) <= 0:
            raise ValueError(f'{kind} needs a positive group total without commas or symbols.')
        if item['currency'] != code:
            raise ValueError('All selections must use your trip currency.')
        if code == 'JPY' and Decimal(raw) % 1:
            raise ValueError('Enter whole yen.')


def summarize(s):
    code = s['currency']
    total = sum(Decimal(x['amount']) for x in s['choices'].values())
    text = f"Selected group total · {money(total,code)}. "
    over = False
    if s.get('budget') is not None:
        budget = Decimal(str(s['budget']))
        delta = budget - total
        over = delta < 0
        text += f"Budget · {money(budget,code)}. "
        text += ('Over budget by ' if over else 'Remaining for other expenses · ') + money(abs(delta),code)+'. '
    else:
        text += 'No budget set. '
    return dict(budget_note=text+'Only entered prices are included. Allow for meals, activities and other costs.',
                over_budget=over, selected_total=str(total))


_SERVICE = {
    'Hotels': ('Hotel', 'M3 19V5M3 16h18v3M3 13h18v-2a3 3 0 0 0-3-3h-6v5M8 8a2 2 0 1 0 0 4 2 2 0 0 0 0-4'),
    'Flights': ('Flight', 'M21 16v-2l-7-5V4a2 2 0 0 0-4 0v5l-7 5v2l7-2v4l-2 2v1l4-1 4 1v-1l-2-2v-4z'),
    'Car rental': ('Car rental', 'M3 18v-6l2-6h14l2 6v6H3zm0-6h18M6 15h2m8 0h2M5 18v2m14-2v2'),
}


def selection_summary(s, *, approved=False):
    rows=[]
    for kind,(label,path) in _SERVICE.items():
        item=s['choices'].get(kind)
        if not item:
            continue
        context=''
        if kind=='Flights':
            context=f" · {s['origin']} → {s['airport']}"
            if item.get('one_way'):
                context+=' · One way'
        elif kind=='Hotels':
            checkin,checkout=hotel_dates(s)
            nights=(checkout-checkin).days
            context=f" · {nights} night{'s' if nights!=1 else ''}"
        detail=escape(item.get('detail') or 'Manually entered price')
        if kind=='Hotels':
            detail=f"Check-in {checkin:%b %d, %Y} · Check-out {checkout:%b %d, %Y}<br>{detail}"
        inbound=''
        if kind=='Flights' and item.get('return_name'):
            context=' · Round trip'
            inbound=f"""<strong>Return · {escape(item['return_name'])}</strong>
                        <div class="lb-meta">{escape(item['return_detail'])}</div>"""
        price=money(Decimal(item['amount']),s['currency'])
        if kind=='Car rental':
            pickup,dropoff=rental_window(s)
            context=' · '+rental_duration(pickup,dropoff)
            detail=(f"Pickup {pickup:%b %d, %Y} at {rental_clock(pickup)} · Return {dropoff:%b %d, %Y} at {rental_clock(dropoff)}<br>"
                    f"{escape(s['airport'])} · Local time<br>{detail}")
            price+=' total'
            inbound=f'<div class="lb-meta">{escape(rental_average(s,item["amount"]))}</div>'
        link=''
        if approved:
            action={'Hotels':'Search hotels','Flights':'Search flights','Car rental':'Search rentals'}[kind]
            link=(f'<a href="{escape(s["links"][kind])}" target="_blank" rel="noopener noreferrer">'
                  f'{action} <span aria-hidden="true">↗</span></a>')
        rows.append(f"""
          <li>
            <span class="lb-service-icon" aria-hidden="true">
              <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                   stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="{path}"/></svg>
            </span>
            <div class="lb-item-copy">
              <div class="lb-category">{label}{escape(context)}</div>
              <strong>{escape(item['name'])}</strong>
              <div class="lb-meta">{detail}</div>{inbound}
            </div>
            <div class="lb-item-price">{escape(price)}{link}</div>
          </li>""")
    return """<style>
    .lb-items{container-type:inline-size;border:1px solid #d6e4e1;background:white;border-radius:18px;
      box-shadow:0 3px 10px #123b4206;color:#153933;font:15px/1.45 system-ui,sans-serif}
    .lb-items ul{list-style:none;margin:0;padding:0 22px}
    .lb-items li{display:grid;grid-template-columns:42px minmax(0,1fr) fit-content(38%);
      gap:16px;align-items:center;margin:0;padding:20px 0;overflow-wrap:anywhere}
    .lb-items li+li{border-top:1px solid #e0eae7}
    .lb-items .lb-service-icon{display:grid;place-items:center;background:#eaf6f2;
      color:#06675b;width:42px;height:42px;border-radius:13px}
    .lb-category{font-size:12px;letter-spacing:1px;text-transform:uppercase;font-weight:700;color:#096b5f}
    .lb-item-copy strong{display:block;font-size:17px;line-height:1.35;margin:4px 0;font-weight:650}
    .lb-meta{font-size:14px;color:#516863}
    .lb-item-price{font-size:18px;font-weight:650;text-align:right;font-variant-numeric:tabular-nums}
    .lb-item-price a{display:block;width:fit-content;margin:8px 0 0 auto;color:white!important;background:#064b46;border-radius:10px;
      font:600 14px/1.5 system-ui;text-decoration:none;padding:10px 14px}
    .lb-item-price a:hover{background:#033832}
    @container (max-width:540px){
      .lb-item-price a{margin-left:0}
      .lb-items ul{padding:0 14px}
      .lb-items li{grid-template-columns:32px minmax(0,1fr);gap:8px 12px;align-items:start;padding:16px 0}
      .lb-items .lb-service-icon{width:32px;height:32px;border-radius:10px}
      .lb-item-price{grid-column:2;text-align:left;font-size:16px}
    }
    </style><div class="lb-items"><ul aria-label="Selected travel options">""" + ''.join(rows) + '</ul></div>'


def edit_choices(s, build, *, can_search=False):
    import streamlit as st
    ss = st.session_state
    code=s['currency']
    saved=s.get('choices',{})
    flight=saved.get('Flights',{})
    incomplete='expires' in flight and not flight.get('one_way') and not flight.get('return_name')
    expired=any(item.get('expires',float('inf'))<=time.time() for item in saved.values())
    if ss.get('review')=='approved':
        if ('Car rental' in saved and rental_conflicts(s)[0]) or incomplete or expired or not s.get('checked') or s.get('over_budget'):
            ss.review='review'
        else:
            st.subheader('Selections confirmed',anchor=False)
            st.caption('Nothing has been booked or paid. These links open provider searches. Confirm dates and prices there.')
            st.html(selection_summary(s,approved=True))
            if st.button('Modify itinerary',icon=':material/edit:'):
                ss.review='review'
                st.rerun()
            return
    st.subheader('Your selections',anchor=False)
    if ss.get('review','edit')=='edit':
        st.caption('Only enter prices manually if you chose options elsewhere. Use the full price for everyone, including taxes, in '+code+
               '. Leave unused rows blank. Skip personal details, confirmation codes and payment information.')
        checkin,checkout=hotel_dates(s)
        st.caption(f'Hotel dates · {checkin:%b %d, %Y} – {checkout:%b %d, %Y}')
        with st.form(f"quotes_{ss.revision}"):
            draft={}
            for kind in s['links']:
                old=saved.get(kind,{})
                if kind=='Flights':
                    manual_type=st.radio('Flight quote type',['Round trip','One way'],horizontal=True,
                                         index=int(old.get('one_way',False)),key=f'manual_type_{ss.revision}')
                a,b=st.columns([2,1])
                sample={'Hotels':'Hotel name · entire stay','Flights':'Airline or flight number',
                        'Car rental':'Company and car · full rental'}[kind]
                name=a.text_input(kind,value=old.get('name',''),placeholder=sample,max_chars=80,
                                  key=f'name_{ss.revision}_{kind}').strip()
                raw=b.text_input(f'{kind} total ({code})',value=old.get('amount',''),placeholder='0',
                                 max_chars=13,key=f'price_{ss.revision}_{kind}').strip()
                if name or raw:
                    draft[kind]=(old if (name,raw)==(old.get('name'),old.get('amount'))
                                 else dict(name=name,amount=raw,currency=code))
                    if kind=='Flights':
                        one_way=manual_type=='One way'
                        if draft[kind] is not old or one_way!=old.get('one_way',False):
                            draft[kind]=dict(name=name,amount=raw,currency=code,one_way=one_way)
            apply=st.form_submit_button('Update itinerary and budget',type='primary')
        if apply:
            if changes_stay(s,draft):
                st.error('Changing this flight changes your hotel dates. Clear the hotel name and price first, then enter a new quote for the updated dates.')
                return
            try:
                new,trace=build(dict(ss.request,choices=draft))
            except (ValueError, StopCalls) as exc:
                st.error(str(exc))
            else:
                ss.plan,ss.trace=new,trace
                ss.review='review' if draft else 'edit'
                ss.revision+=1
                st.rerun()
        return
    st.html(selection_summary(s))
    if can_search:
        for column,kind in zip(st.columns(len(s['links'])),s['links']):
            action='Change' if kind in saved else 'Add'
            if column.button(f'{action} {_SERVICE[kind][0].lower()}',key='trip_action_'+kind,type='primary',width='stretch'):
                ss.compare_kind=kind
                st.rerun()
    if st.button('Edit selections'):
        ss.review='edit'
        st.rerun()
    if 'Car rental' in saved and rental_fix(s):
        return
    if incomplete:
        st.warning('Choose both flights or enter a verified round-trip quote.')
    elif expired:
        st.warning('A price has expired. Search again or enter a verified quote.')
    elif s['over_budget']:
        st.warning('Reduce your selections or rebuild with a revised budget before approval.')
    elif not s.get('checked'):
        for issue in s.get('review_issues') or ['Rebuild the trip before confirming.']:
            st.warning(issue)
    elif ss.review=='review':
        st.caption('Confirm these selections to view provider links. You’ll complete booking and payment on their sites.')
        if st.button('Confirm selections',type='primary'):
            with step('traveler.confirm'):
                ss.review='approved'
            st.rerun()
