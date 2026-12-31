"""Exercise every destination and preference without live price searches."""
from datetime import date
from streamlit.testing.v1 import AppTest
from dietary import PREFERENCES, DEFAULT
from planner import PLACES, DINING, build
from travel_rag import ask

counts = dict.fromkeys(PREFERENCES,0)
for place in PLACES:
    for diet in PREFERENCES:
        plan = build(dict(place=place,origin='PHX',start=date.today(),days=7,party='Couple',
                          people=2,car=False,diet=diet))[0]
        assert plan['diet']==diet and plan['checked']
        if diet==DEFAULT:
            assert DINING[place]['local'] in str(plan['itinerary'])
            continue
        reply=ask(place,'Dining options?',diet=diet,include_pdf=False)
        activities=ask(place,'What to do here?',diet=diet,include_pdf=False)
        assert DINING[place]['local'] not in activities['answer']
        if reply['sources']:
            counts[diet]+=1
            source=reply['sources']['1']
            assert source['place']==place and source['url']==DINING[place]['veg_url']
            assert source['fact'] in str(plan['itinerary']) and source['fact'] in reply['answer']
            if diet=='Vegan':
                assert 'vegan' in source['fact'].lower()
        else:
            assert reply['dining_search']==diet
            assert 'no verified' in str(plan['itinerary'])
            assert DINING[place]['veg_url'] not in str(plan['itinerary'])
assert counts['Vegetarian']==15 and counts['Vegan']==8 and not counts['Jain'] and not counts['Halal']
a=AppTest.from_file('app.py',default_timeout=45).run()
def click(label):
    next(b for b in a.button if b.label==label).click().run()
    assert not a.exception
click('Eiffel Tower')
assert a.selectbox(key='diet').options==list(PREFERENCES)
a.selectbox(key='diet').select('Vegan')
click('Build my itinerary')
assert any('vegan croissant' in m.value for m in a.markdown)
n=a.session_state['revision']
a.text_input(key=f'name_{n}_Hotels').set_value('Demo')
a.text_input(key=f'price_{n}_Hotels').set_value('400')
click('Update itinerary and budget')
a.selectbox(key='diet').select('Jain')
click('Build my itinerary')
assert a.session_state['plan']['selected_total']=='400'
assert any('no verified jain' in x.value.lower() for x in a.caption)
a.session_state['panel']='AI Travel Guide'
a.run()
click('Dining')
assert a.session_state['messages'][-1][1]['dining_search']=='Jain'
print('75 itinerary combinations, guide citations, dietary UI and preserved selections passed')
