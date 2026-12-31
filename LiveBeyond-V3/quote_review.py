"""Cross-check normalized search evidence without calling a provider."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from math import isfinite
from time import time as now

from choices import rental_dates, hotel_dates, rental_conflicts


def review_quotes(s):
    issues = []
    selected = s.get('choices', {})
    end = s['start'] + timedelta(days=s['days'] - 1)
    arrival = departure = None
    for kind, item in selected.items():
        if not any(k in item for k in ('expires', 'evidence', 'departure_token', 'detail', 'return_name')):
            continue  # Manual quotes have no provider evidence.
        try:
            expiry = item['expires']
            if not isfinite(expiry) or expiry <= now():
                issues.append(f'{kind} price expired. Search again.')
                continue
            proof = item['evidence']
            if Decimal(proof['total']) != Decimal(item['amount']):
                issues.append(f'{kind} price changed. Select a fresh quote.')
            if proof['people'] != s['people'] or proof['place'] != s['place']:
                issues.append(f'{kind} no longer matches your trip. Choose again.')
                continue
            if kind == 'Hotels':
                if (proof['start'], proof['end']) != hotel_dates(s):
                    issues.append('Choose a hotel for the current trip dates.')
            elif kind == 'Car rental':
                if proof['seats'] < s['people']:
                    issues.append('Choose a car with enough seats for everyone.')
                if any(proof.get(k,'10:00')!=s.get(k,'10:00') for k in ('pickup_time','dropoff_time')):
                    issues.append('Rental times changed. Select a new quote.')
                if proof['airport'] != s['airport'] or (proof['start'], proof['end']) != rental_dates(s):
                    issues.append('Choose a rental for the current airport and dates.')
            else:
                one_way = item.get('one_way', False)
                if ('departure_token' in item or proof['one_way'] != one_way
                        or (one_way and any(k in item for k in ('return_name','return_detail')))
                        or (not one_way and not (item.get('return_name') and item.get('return_detail')))):
                    issues.append('Choose a complete one-way flight or a matching round trip.')
                    continue
                if Decimal(proof['fare']) * s['people'] != Decimal(item['amount']):
                    issues.append('Flight fare and group price disagree. Select a new quote.')
                route = (s['origin'], s['airport'])
                for index, (origin, dest, day) in enumerate([(*route, s['start']), (*route[::-1], end)]):
                    if index and one_way:
                        break
                    leg = proof['back' if index else 'out']
                    dep = datetime.fromisoformat(leg['depart'])
                    if (leg['origin'], leg['dest'], dep.date()) != (origin, dest, day):
                        issues.append('Check flight airports and dates.')
                    if index:
                        departure = dep
                    elif leg['arrival']:
                        arrival = datetime.fromisoformat(leg['arrival'])
                    if dep.tzinfo or (arrival and arrival.tzinfo):
                        raise ValueError
        except (TypeError, KeyError, ValueError, InvalidOperation, AttributeError):
            issues.append(f'{kind} details are incomplete. Select a fresh quote.')
            if kind == 'Flights':
                arrival = departure = None
    # Compare only local times at the destination, never across time zones.
    if arrival and arrival.date() > end:
        issues.append('Your flight arrives after the trip ends. Change the dates or flight.')
    if arrival and departure and departure <= arrival:
        issues.append('Choose a return after arrival.')
    if 'Hotels' in selected and hotel_dates(s)[0] >= end:
        issues.append('No overnight stay fits these dates. Extend the trip or remove the hotel.')
    if 'Car rental' in selected:
        issues.extend(rental_conflicts(s)[0])
    return issues
