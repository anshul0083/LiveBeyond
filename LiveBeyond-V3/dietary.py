"""Dining evidence shared by the itinerary and destination guide."""
import re
from urllib.parse import urlencode

from dining import food_chunks, dining_topic

PREFERENCES = ('No preference', 'Vegetarian', 'Vegan', 'Jain', 'Halal')
DEFAULT = PREFERENCES[0]


def meal_source(place, preference):
    # A vegetarian listing alone does not establish any stricter dietary claim.
    if preference not in ('Vegetarian', 'Vegan'):
        return None
    for doc in food_chunks():
        if doc.id != f'{place}/Vegetarian':
            continue
        source = doc.metadata.copy()
        if preference == 'Vegan':
            if not re.search(r'\bvegan\b', source['fact'].partition('ask for ')[2], re.I):
                return None
            # Only the croissant is explicitly described as vegan in this listing.
            if place == 'Eiffel Tower':
                source['fact'] = source['fact'].replace(' or a hummus sandwich', '')
            source['topic'] = 'Vegan'
        return source


def missing_meal(place, preference):
    return (f'The guide has no verified {preference.lower()} dining option for {place}. '
            'Check ingredients and preparation directly with the restaurant.')


def nearby_search(row, preference):
    query = f"{preference} restaurants near {row['city_or_region']}, {row['country']}"
    return 'https://www.google.com/maps/search/?' + urlencode({'api': 1, 'query': query})


def dietary_reply(place, question, preference):
    q = question.casefold()
    explicit = [d for d in PREFERENCES[1:] if re.search(rf'\b{d.lower()}\b', q)]
    if len(explicit)>1:
        return dict(answer='Which dietary preference should I check first?', sources={},
                    retrieved=[], mode='Clarification')
    diet = explicit[0] if explicit else preference
    if diet == DEFAULT:
        return None
    if re.search(r'\b(allerg\w*|gluten|kosher|nut.free|eggless|dairy.free|certified|strictly|only|pure veg|open|hours|reserv\w*|book\w*|prices?|costs?|delivery|today|tomorrow|tonight|now|flights?|airlines?|hotels?)\b', q):
        return None
    if not (dining_topic(q) or re.search(r'\b(dining|eat|food|breakfast|lunch|dinner|brunch|meals?|restaurants?|caf[eé]s?|cuisine|dishes)\b',q)
            or (explicit and re.search(r'\b(options?|places?)\b', q))):
        return None
    source = meal_source(place, diet)
    if not source:
        return dict(answer=missing_meal(place, diet), sources={}, retrieved=[],
                    mode='Guide coverage', dining_search=diet)
    return dict(answer=f"{diet} dining · {source['fact']} [1] Confirm the current menu with staff.",
                sources={'1': source}, retrieved=[source], mode='Destination guide')
