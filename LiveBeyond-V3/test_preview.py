from datetime import date
from streamlit.testing.v1 import AppTest
from planner import PLACES, build, ROOT
from urllib.parse import urlsplit
from pathlib import Path
from travel_rag import ask

for place,row in PLACES.items():
    assert (ROOT/'photos'/(Path(urlsplit(row['image_url']).path).name+'.jpg')).exists(),place
    for group,days,veg in [('Family',7,True),('Couple',2,False)]:
        plan,trace=build(dict(place=place,origin='PHX',start=date.today(),days=days,party=group,people=2 if group=='Couple' else 3,car=veg,veg=veg))
        assert plan['checked'] and len(trace)==7 and len(plan['airport'])==3
        assert ('Car rental' in plan['links'])==veg
        answer=ask(place,'Where should we stay as a '+group.lower()+'?')
        assert answer['sources']['1']['place']==place
print('30 plans and stay citations passed')
a=AppTest.from_file('app.py',default_timeout=45).run()
assert not a.exception and not a.get('plotly_chart')
assert not a.chat_input and a.selectbox(key='pick').value == 'All places'
assert len(a.sidebar.selectbox)==4
a.selectbox(key='region').select('Europe').run()
assert 'Table Mountain' not in a.selectbox(key='pick').options
a.selectbox(key='pick').select('Santorini').run()
a.slider(key='daily_limit').set_value(1).run()
assert any('USD 190' in x.value for x in a.info)
next(b for b in a.button if b.label=='Reset filters').click().run()
assert len([b for b in a.button if b.label=='View Details & Chat'])==len(PLACES)
next(b for b in a.button if b.label=='Santorini').click().run()
def submit():
    next(b for b in a.button if b.label=='Build my itinerary').click().run()
a.number_input(key='budget').set_value(900.0)
submit()
assert '240.00 above' in a.session_state['plan']['budget_note']
a.selectbox(key='currency').select('INR')
submit()
assert 'INR 150.00' in a.session_state['plan']['budget_note']
assert 'not been compared' in a.session_state['plan']['budget_note']
assert not a.exception and a.session_state['plan']['checked']
a.session_state['panel']='AI Travel Guide'
a.run()
def check_empty_chat():
    assert not any(n.proto.id.endswith('-guide_thread') for n in a.get('flex_container'))
    assert not any(b.label=='Clear conversation' for b in a.button)
    assert len(a.chat_input)==1 and any(b.label=='Dining' for b in a.button)
check_empty_chat()
a.chat_input[0].set_value('Who are you?').run()
assert any(n.proto.id.endswith('-guide_thread') for n in a.get('flex_container'))
assert not a.exception and 'LiveBeyond' in a.session_state['messages'][-1][1]['answer']
a.chat_input[0].set_value('What can you do?').run()
assert not a.exception and len(a.chat_message)==4
thread=next(n for n in a.get('flex_container') if n.proto.id.endswith('-guide_thread'))
assert thread.proto.height_config.pixel_height==340 and thread.proto.autoscroll
assert len(thread.get('chat_message'))==4 and not thread.get('chat_input')
assert len(a.chat_input)==1
next(b for b in a.button if b.label=='Clear conversation').click().run()
assert not a.exception and not a.session_state['messages']
check_empty_chat()
a.button(key='back').click().run()
a.selectbox(key='pick').select('Eiffel Tower').run()
a.button(key='open_0').click().run()
assert a.session_state['current']=='Eiffel Tower'
assert not a.exception and not a.session_state['messages'] and 'plan' not in a.session_state
print('Trip studio, chat and session reset passed')
