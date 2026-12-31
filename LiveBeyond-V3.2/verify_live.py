"""Explicit one-off check. Never part of unattended tests."""
import asyncio,api,live_search
from datetime import date,timedelta
from unittest.mock import patch

async def verify():
    calls=[]
    real=live_search.request
    async def counted(params,*args,**kwargs):
        if len(calls)>=3:raise RuntimeError('Search budget exhausted')
        calls.append(params['engine'])
        return await real(params,*args,**kwargs)
    t=api.Trip(place='Golden Gate Bridge',airport='SFO',origin='PHX',start=date.today()+timedelta(days=42),currency='USD',party='Solo',people=1,days=4,diet='No preference')
    with patch.object(live_search,'request',counted):
        try:
            r=await api.agent(api.Request32(trip=t,mode='live',priority='low cost'))
            print(r['events'],r['issues'],r['elapsed'],list(r['offers']))
            if r['ticket']:print(api.decision(api.Decision(ticket=r['ticket'],approve=False)))
        finally:print('Requests:',calls)
if __name__=='__main__':asyncio.run(verify())
