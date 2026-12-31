from streamlit.testing.v1 import AppTest
from choices import validate

a=AppTest.from_file('app.py',default_timeout=45).run()
def click(label):
    next(x for x in a.button if x.label==label).click().run()
    assert not a.exception

def fill(kind,name,amount):
    n=a.session_state['revision']
    a.text_input(key=f'name_{n}_{kind}').set_value(name)
    a.text_input(key=f'price_{n}_{kind}').set_value(amount)

save='Update itinerary and budget'
approve='Confirm selections'
click('Santorini')
a.number_input(key='budget').set_value(1500.0)
next(x for x in a.checkbox if x.label=='Include car rental').check()
click('Build my itinerary')
fill('Hotels','Sample hotel','500')
fill('Flights','Demo 321','900')
fill('Car rental','Sample car','100')
click(save)
s=a.session_state['plan']
assert s['selected_total']=='1500' and not s['over_budget']
assert all(x in str(s['itinerary']) for x in ('Sample hotel','Demo 321','Sample car'))
click(approve)
assert a.session_state['review']=='approved'
assert any(h.value=='Selections confirmed' for h in a.subheader)
card=next(x.proto.body for x in a.get('html') if 'Search hotels' in x.proto.body)
assert all(label in card for label in ('Search hotels','Search flights','Search rentals'))
assert card.count('target="_blank"')==3
assert not any(e.label=='External search links' for e in a.expander)
assert 'Sample+hotel' in s['links']['Hotels']
a.selectbox(key='region').select('Europe').run()
assert a.session_state['plan']['choices']==s['choices']
a.selectbox(key='origin_airport').select('JFK').run()
assert a.session_state['review']=='review' and a.warning
assert not any(b.label==approve for b in a.button)
a.selectbox(key='origin_airport').select('PHX').run()
click(approve)
a.number_input(key='budget').set_value(0.)
click('Build my itinerary')
assert a.error and a.session_state['plan']['choices']==s['choices']
assert a.session_state['request']['budget']==1500 and a.session_state['review']=='review'
a.number_input(key='budget').set_value(1500.)
click('Build my itinerary')
click(approve)
click('Modify itinerary')
assert a.session_state['review']=='review' and a.session_state['plan']['choices']==s['choices']
click('Edit selections')
fill('Hotels','Sample hotel','500.01')
click(save)
assert a.session_state['plan']['over_budget'] and not any(b.label==approve for b in a.button)
a.number_input(key='budget').set_value(1650.0)
click('Build my itinerary')
assert '149.99' in a.session_state['plan']['budget_note']
assert a.session_state['review']=='review'
click('Edit selections')
fill('Car rental','','')
click(save)
assert a.session_state['plan']['selected_total']=='1400.01'
click('Explore destinations' if any(b.label=='Explore destinations' for b in a.button) else '← Explore destinations')
click('Eiffel Tower')
assert 'plan' not in a.session_state
for raw in ('NaN','0','-2','1.234','1e3',''):
    try:
        validate({'Hotels':dict(name='Example',amount=raw,currency='USD')},{'Hotels'},'USD')
    except ValueError:
        continue
    raise AssertionError(raw)
print('Selection, approval, repricing, reset and validation checks passed')
