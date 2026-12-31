"""Compare bounded shortlists without model arithmetic or additional searches."""
from decimal import Decimal
from itertools import product
from quote_review import review_quotes
from choices import hotel_dates
from planner import transfer_note

def compare(trip,inventory,locks,priority):
    budget=Decimal(str(trip.get('budget','Infinity')))
    reserve=Decimal(str(trip.get('reserve',0)))
    best=None
    count=0
    for indexes in product(*([locks[k]] if k in locks else range(len(rows)) for k,rows in inventory.items())):
        chosen={k:inventory[k][i] for k,i in zip(inventory,indexes)}
        state=dict(trip,choices=chosen)
        if review_quotes(state):continue
        count+=1
        price=sum((Decimal(v['amount']) for v in chosen.values()),reserve)
        f=chosen.get('Flights',{})
        stops=sum(f.get(k,'').count('→') for k in ('detail','return_detail'))
        rating=Decimal(str(chosen.get('Hotels',{}).get('rating',0)))
        if price>budget or priority=='low cost':
            score=(price,stops,-rating)
        elif priority=='convenience':
            score=(stops,-rating,price)
        else:
            # Value: allow up to 8% per connection and 4% per hotel rating point.
            legs=int(bool(f))+int(bool(f.get('return_detail')))
            penalty=(stops-legs)*8+(5-rating)*4
            score=((price-reserve)*(100+penalty),price,stops)
        # Specialist picks break ties only after all traveler criteria.
        deviations=sum(v!=trip['choices'][k] for k,v in chosen.items() if k in trip.get('choices',{}))
        rank=(len(misses(state,locks)),price>budget,score,deviations)
        if best is None or rank<best[0]:best=(rank,state,price)
    if best is None:raise ValueError('No compatible combination. Unlock a choice or change trip details.')
    _,s,total=best
    return s,total,count

def itinerary(state,plan):
    days=[list(d) for d in plan['itinerary']]
    if not state.get('flight',True):
        transfer=transfer_note(state['place'],state['airport'])
        days=[[item for item in day if item[0]!=transfer and not item[0].startswith('Leave time for your return to ')] for day in days]
    if not state.get('hotel',True):
        days=[[('Explore the neighborhood around your destination.','') if 'Confirm a suitable route with your hotel' in text else (text,url) for text,url in day] for day in days]
    for day in days:
        if not day:day.append(('Free time for your own plans.',''))
    return days

def period(offer):
    from datetime import datetime
    try:
        hour=datetime.fromisoformat(offer['evidence']['out']['depart']).hour
    except (KeyError,ValueError,TypeError):
        return 'unknown'
    if 5<=hour<12:return 'morning'
    if 12<=hour<17:return 'afternoon'
    if 17<=hour<22:return 'evening'
    return 'late night'

def misses(s,locks):
    choices=s['choices']
    issues=[]
    if 'Flights' in choices and 'Flights' not in locks and s.get('airlines') and choices['Flights'].get('carrier') not in s['airlines']:
        issues.append('No compatible preferred airline. Edit itinerary to confirm an alternative.')
    if 'Flights' in choices and 'Flights' not in locks and s.get('departure','flexible') not in ('flexible',period(choices['Flights'])):
        issues.append(f"No compatible {s['departure']} departure found. Edit itinerary to confirm another flight.")
    if 'Hotels' in choices and 'Hotels' not in locks and s.get('min_rating',0)>choices['Hotels'].get('rating',0):
        issues.append(f"No compatible hotel with a verified guest score of {s['min_rating']}/5 or higher. Edit itinerary to confirm another hotel.")
    return issues

def recommendation(s,report,total):
    """Preview the same revision the user can accept. Never change other selections."""
    budget=Decimal(str(s.get('budget','Infinity')))
    chosen=s['choices']
    locks=report['locks']
    best=None
    for kind in ('Flights','Hotels'):
        if kind in locks or kind not in chosen:continue
        current=chosen[kind]
        for i,item in enumerate(report['inventory'][kind]):
            if item==current:continue
            price=Decimal(current['amount'])
            savings=price-Decimal(item['amount'])
            if total-savings>budget:continue
            reasons=[]
            if total>budget: reasons.append('Brings your trip within budget')
            if savings>=price/10:reasons.append('At least 10% cheaper')
            if kind=='Flights':
                def stops(v):
                    return sum(max(0,v.get(k,'').count('→')-1) for k in ('detail','return_detail'))
                if stops(item)==0 and stops(current)>0:reasons.append('Fly nonstop')
                def minutes(v):
                    return v.get('duration')
                if minutes(item) and minutes(current) and minutes(current)-minutes(item)>=120:
                    reasons.append('Saves at least two hours outbound')
            elif item.get('rating',0)>current.get('rating',0)>0 and savings>=-price*Decimal('0.05'):
                reasons.append('Higher guest rating')
            if not reasons:continue
            if kind=='Flights' and s.get('airlines') and item.get('carrier') not in s['airlines']:
                reasons.append('Outside your preferred airlines')
            try:
                candidate,new_total,_=compare(s,report['inventory'],{**locks,kind:i},report['priority'])
            except ValueError:continue
            if any(candidate['choices'][k]!=v for k,v in chosen.items() if k!=kind):continue
            score=(savings,len(reasons))
            if best is None or score>best[0]:
                best=(score,dict(service=kind,index=i,reason=' · '.join(reasons),savings=str(savings),total=str(new_total),
                                 period=period(item) if kind=='Flights' else None))
    return best[1] if best else None
