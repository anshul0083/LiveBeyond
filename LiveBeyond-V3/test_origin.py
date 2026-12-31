"""Exercise airport selection and query building without making a provider request."""
from streamlit.testing.v1 import AppTest
from live_search import params_for
from routes import airport_data

app = AppTest.from_file('app.py', default_timeout=45).run()


def click(label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


click('Santorini')
origin = app.selectbox(key='origin_airport')
assert origin.value == 'PHX'
assert len(origin.options) == len(airport_data())
assert any(x.startswith('PHX · Phoenix') and 'Sky Harbor' in x for x in origin.options)
assert any(x.startswith('JFK · ') and 'Kennedy' in x for x in origin.options)
for code in ('JFK','DEL','JTR','PHX'):
    app.selectbox(key='origin_airport').select(code)
    click('Build my itinerary')
    plan = app.session_state['plan']
    assert plan['origin'] == code
    if code == 'JTR':
        assert 'Flights' not in plan['links']
    else:
        assert code in plan['links']['Flights']
        assert params_for(plan,'Flights','Oia',30)['departure_id'] == code
print('Origin airport selector and flight parameters passed')
