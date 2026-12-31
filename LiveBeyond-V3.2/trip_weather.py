"""One optional destination forecast per live plan, shared across date revisions."""
import asyncio
from datetime import date, timedelta, datetime, timezone
import math
import httpx
import cache32

URL='https://api.open-meteo.com/v1/forecast'

async def forecast(place,start,window):
    if start-timedelta(days=window)>date.today()+timedelta(days=15):
        return {}
    try:
        location=[place['latitude'],place['longitude'],str(date.today())]
        cached=await cache32.get('weather',location)
        if cached:return cached[1]
        async with asyncio.timeout(3), httpx.AsyncClient(timeout=2.7) as client:
            response=await client.get(URL,params=dict(latitude=float(place['latitude']),
                longitude=float(place['longitude']),timezone='auto',forecast_days=16,
                daily='temperature_2m_min,temperature_2m_max,precipitation_probability_max'))
            response.raise_for_status()
            data=response.json()['daily']
            days={}
            for day,low,high,rain in zip(data['time'],data['temperature_2m_min'],
                    data['temperature_2m_max'],data['precipitation_probability_max']):
                if not all(type(x) in (float,int) and math.isfinite(x) for x in (low,high)) or low>high: continue
                days[date.fromisoformat(day).isoformat()]=dict(low=round(low),high=round(high),
                    rain=round(rain) if type(rain) in (float,int) and 0<=rain<=100 else None)
            result=dict(days=days,as_of=datetime.now(timezone.utc).date().isoformat())
        if days:await cache32.put('weather',location,result)
        return result
    except (httpx.HTTPError,TimeoutError,ValueError,TypeError,KeyError,OverflowError):
        return {}

def for_trip(state,raw):
    days={}
    for i in range(state['days']):
        day=str(state['start']+timedelta(days=i))
        if day in raw.get('days',{}):days[day]=raw['days'][day]
    return dict(days=days,as_of=raw.get('as_of')) if days else None
