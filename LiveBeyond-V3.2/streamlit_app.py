"""Run the V3.2 UI and API together without an external server."""
import asyncio
import os
from pathlib import Path
import sys
import httpx
import streamlit as st
from streamlit.components.v1 import declare_component

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
os.environ["LIVEBEYOND_STREAMLIT"] = "1"
os.environ["LIVEBEYOND_MODE"] = "cloud"
import api

st.set_page_config(page_title="LiveBeyond V3.2", layout="wide")
st.html("""<style>
[data-testid="stMainBlockContainer"] {padding:0;max-width:none}
[data-testid="stHeader"] {display:none}
iframe[title*="livebeyond"] {height:99dvh;display:block}
</style>""")
render = declare_component("livebeyond", path=str(HERE / 'component'))
allowed = {'places','airports','guide','agent','revise','decision',
           'trips/list','trips/add','trips/add-draft','trips/edit','trips/save','trips/delete'}


async def handle(msg):
    name = msg['path'].split('?',1)[0]
    if name not in allowed:
        return {'error':'Unknown action.'}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app),base_url='http://localhost') as client:
        if name in ('places','airports'):
            response = await client.get('/'+msg['path'])
        else:
            response = await client.post('/'+name,json=msg['body'])
    data = response.json()
    if response.is_success:
        return {'result':data}
    detail = data.get('detail')
    return {'error':detail if isinstance(detail,str) else 'Check your trip details.'}


reply = st.session_state.get('reply', {})
msg = render(reply=reply, height=860, key='editor', default=None)
if msg and msg.get('id') != reply.get('id'):
    try:
        result = asyncio.run(handle(msg))
    except Exception:
        result = {'error':'Unable to complete this step. Check your selections and retry.'}
    st.session_state.reply = dict(id=msg['id'], **result)
    st.rerun()
