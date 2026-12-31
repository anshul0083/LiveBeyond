from datetime import date
from streamlit.testing.v1 import AppTest
from live_search import params_for
from lodging import GROUP, STAY_OPTIONS
from planner import PLACES,build,supervisor
from travel_rag import ask

for place in PLACES:
    for expected,n in [('Solo',1),('Couple',2),('Family',3),(GROUP,4)]:
        plan,_=build(dict(place=place,start=date.today(),days=3,people=n,origin='PHX',
                          party=expected,car=False,currency='USD',budget=900))
        assert plan['party']==plan['lodging']['group']==expected
        assert params_for(plan,'Hotels',place,30)['adults']==n
        if n==1:
            assert '1 traveler over' in plan['budget_note']
            answer=ask(place,'Where should I stay?',group=expected,include_pdf=False)
            assert 'Solo travelers' in answer['answer'] and 'Couples' not in answer['answer']
            assert answer['sources']['1']['url']==plan['lodging']['url']

for party in STAY_OPTIONS:
    for count in range(14):
        valid = (count==1 if party=='Solo' else count==2 if party=='Couple' else 2<=count<=12)
        try:
            supervisor(dict(place='Santorini',origin='PHX',days=3,party=party,people=count,car=False))
        except ValueError:
            assert not valid,(party,count)
        else:
            assert valid,(party,count)

a=AppTest.from_file('app.py',default_timeout=45).run()
def click(label):
    next(b for b in a.button if b.label==label).click().run()
    assert not a.exception
click('Santorini')
for party,n,locked in [('Couple',2,True),('Solo',1,True),('Family',4,False),
                       ('Couple',2,True),(GROUP,4,False),('Family',6,False),(GROUP,5,False),('Solo',1,True)]:
    a.selectbox(key='stay_preference').select(party).run()
    box=a.selectbox(key='stay_preference')
    count=a.number_input(key='travelers')
    assert not box.disabled and box.options==list(STAY_OPTIONS)
    assert count.value==n and count.disabled==locked, (party,count.value,count.disabled)
    if not locked:
        for value in (1,2,6 if party=='Family' else 5):
            a.number_input(key='travelers').set_value(value).run()
            assert a.selectbox(key='stay_preference').value==party
            assert next(b for b in a.button if b.label=='Build my itinerary').disabled==(value==1)
            assert bool(a.error)==(value==1)
            if value==1:
                assert 'at least 2 travelers' in a.error[0].value
    assert 'plan' not in a.session_state
click('Build my itinerary')
assert a.session_state['plan']['party']=='Solo'
assert any('1 traveler · Solo' in c.value for c in a.caption)
a.selectbox(key='stay_preference').select(GROUP).run()
assert a.warning
click('Build my itinerary')
assert a.session_state['plan']['party']==GROUP and a.session_state['plan']['people']==5
print('60 plans, hotel counts, guide replies and stay-first traveler controls passed')
