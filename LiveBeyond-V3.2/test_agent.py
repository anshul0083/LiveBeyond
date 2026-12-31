"""No provider network calls. Use the installed Qwen and the same graph as the UI."""
import asyncio,unittest,time,tempfile
from unittest.mock import patch
from datetime import date,timedelta
import api,agent32,free_search
from fastapi import HTTPException

class AgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.t=api.Trip(place='Taj Mahal',origin='PHX',airport='AGR',party='Couple',people=2,days=5,start=date.today()+timedelta(days=30),currency='USD',diet='Vegetarian')
        api.pending.clear()
        self.enterContext(patch.object(free_search.cache32,'remote',None))
        free_search.CACHE.clear()
        self.addCleanup(free_search.CACHE.clear)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(free_search,'DB',tmp.name+'/quota.sqlite'))
        self.enterContext(patch.object(api,'key',None))
        self.info=dict(plan_id='free',plan_monthly_price=0,account_status='Active',
                       plan_renewal_date=str(date.today()+timedelta(days=5)),searches_per_month=250,
                       this_month_usage=66,plan_searches_left=184)
        self.status=self.enterContext(patch.object(free_search,'account',return_value=self.info))
    async def plan(self,mode='demo',nearby=False):
        return await api.agent(api.Request32(trip=self.t,mode=mode,nearby=nearby,priority='low cost'))
    def approve(self,r,yes=True):
        return api.decision(api.Decision(ticket=r['ticket'],approve=yes))
    async def test_recovery_and_single_use(self):
        self.t.car=True
        r=await self.plan('recovery',True)
        self.assertEqual(r['airport'],'DEL')
        self.assertEqual(set(r['offers']),{'Hotels','Flights','Car rental'})
        result=self.approve(r)
        self.assertEqual(result['status'],'approved')
        self.assertEqual(result['links'],{})
        self.assertEqual(result['simulation']['inbound'],r['offers']['Flights']['return_name'])
        with self.assertRaises(HTTPException):self.approve(r)
    async def test_no_airport_permission(self):
        r=await self.plan('recovery')
        self.assertEqual(r['airport'],'AGR')
        self.assertFalse(r['ticket'])
        self.assertTrue(r['issues'])
    async def test_budget(self):
        self.t.budget=1
        r=await self.plan()
        self.assertIsNone(r['ticket'])
        self.assertIn('budget',str(r['issues']))
    async def test_decline(self):
        r=await self.plan()
        self.assertEqual(self.approve(r,False)['status'],'declined')
        with self.assertRaises(HTTPException): self.approve(r)
    async def test_expired_quote(self):
        r=await self.plan()
        api.pending[r['ticket']][1]['choices']['Hotels']['expires']=time.time()-1
        with self.assertRaises(HTTPException):self.approve(r)
    async def test_one_way(self):
        self.t.one_way=True
        r=await self.plan()
        self.assertNotIn('return_name',r['offers']['Flights'])
    async def test_tool_boundary(self):
        with self.assertRaises(ValueError):
            await agent32.propose(self.t.model_dump(exclude_none=True),'demo','low cost',False,None,lambda *_:'pay')
    async def test_live_adapter_with_fixtures(self):
        calls=[]
        async def fake(params,key,timeout):
            calls.append(params['engine'])
            if params['engine']=='google_hotels':
                return dict(properties=[dict(name="Fixture Inn",total_rate=dict(extracted_lowest=200))])
            back='departure_token' in params
            a,b=('AGR','PHX') if back else ('PHX','AGR')
            day=self.t.start+timedelta(days=4 if back else 0)
            leg=dict(airline='Fixture',departure_airport=dict(id=a,time=f'{day} 10:00'),arrival_airport=dict(id=b,time=f'{day} 19:00'))
            return dict(best_flights=[dict(flights=[leg],price=300,departure_token='out')])
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',fake):
            r=await self.plan('live')
            self.assertEqual(len(calls),3)
            self.assertEqual(set(self.approve(r)['links']),{'Hotels','Flights'})
    async def test_parallel_provider_calls_and_arrival_merge(self):
        self.t.car=True
        self.t.one_way=True
        started={name:asyncio.Event() for name in ('google_hotels','skyscanner_car_rental')}
        calls=[]
        arrival=self.t.start+timedelta(days=1)
        async def fake(params,key,timeout):
            name=params['engine']
            calls.append(params)
            if name=='google_flights':
                leg=dict(airline='Fixture',departure_airport=dict(id='PHX',time=f'{self.t.start} 10:00'),
                         arrival_airport=dict(id='AGR',time=f'{arrival} 09:00'))
                return dict(best_flights=[dict(flights=[leg],price=300)])
            if name=='skyscanner_autocomplete':
                return dict(suggestions=[dict(type='airport',code='AGR',id='123')])
            # A serial implementation cannot clear this barrier.
            started[name].set()
            for event in started.values():
                await asyncio.wait_for(event.wait(),2)
            if name=='google_hotels':
                return dict(properties=[dict(name='Fixture Inn',total_rate=dict(extracted_lowest=200))])
            return dict(cars=[dict(name='Van',supplier='Fixture',extracted_price=110,seats=5)])
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',fake):
            r=await self.plan('live')
        self.assertEqual(calls[0]['engine'],'google_flights')
        self.assertEqual(len(calls),4)
        self.assertEqual(self.status.await_count,4)
        self.assertEqual(set(r['offers']),{'Hotels','Flights','Car rental'},r['issues'])
        params={x['engine']:x for x in calls}
        self.assertEqual(params['google_hotels']['check_in_date'],str(arrival))
        self.assertEqual(params['skyscanner_car_rental']['pick_up_date'],str(arrival))
        self.assertTrue(r['ticket'],r['issues'])

    async def test_parallel_failure_preserves_sibling(self):
        self.t.flight=False
        self.t.car=True
        async def fake(params,key,timeout):
            if params['engine']=='google_hotels':
                return dict(properties=[dict(name='Fixture Inn',total_rate=dict(extracted_lowest=200))])
            raise api.live_search.Unavailable('Fixture outage')
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',fake):
            r=await self.plan('live')
        self.assertEqual(set(r['offers']),{'Hotels'})
        self.assertTrue(any('Car rental' in i for i in r['issues']))
        self.assertIsNone(r['ticket'])

    async def test_parallel_last_free_search(self):
        self.t.flight=False
        self.t.car=True
        self.info.update(this_month_usage=199,plan_searches_left=51)
        calls=[]
        async def fake(params,key,timeout):
            calls.append(params['engine'])
            return {}
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',fake):
            r=await self.plan('live')
        self.assertEqual(len(calls),1)
        self.assertEqual(r['mode'],'demo')
        self.assertTrue(r['fallback'])

    async def test_invalid_group(self):
        self.t.people=1
        with self.assertRaises(HTTPException):await self.plan()
    async def test_all_service_combinations(self):
        import itertools
        for flags in itertools.product((False,True),repeat=3):
            self.t.flight,self.t.hotel,self.t.car=flags
            r=await self.plan()
            expected={k for k,on in zip(('Flights','Hotels','Car rental'),flags) if on}
            self.assertEqual(set(r['offers']),expected)
            self.assertEqual(len(r['days']),5)
            self.assertTrue(r['ticket'])
            self.assertEqual(self.approve(r)['links'],{})
    async def test_lock_budget_and_reapproval(self):
        self.t.budget=800
        self.t.reserve=50
        r=await self.plan()
        self.assertEqual(float(r['total']),800)
        def revise(r,kind,i):
            return api.revise(api.Revision(draft=r['draft'],service=kind,index=i))
        new=revise(r,'Hotels',2)
        self.assertFalse(new['ticket'])
        self.assertTrue(new['issues'])
        with self.assertRaises(HTTPException):self.approve(r)
        with self.assertRaises(HTTPException):self.approve(dict(ticket=new['draft']))
        again=revise(new,'Flights',1)
        self.assertEqual(new['offers']['Hotels'],again['offers']['Hotels'])
        self.assertEqual(len(again['locks']),2)
        again=revise(again,'Hotels',None)
        self.assertIsNone(again['ticket'])
        again=revise(again,'Flights',None)
        self.assertTrue(again['ticket'])
    async def test_hotel_only_live_fixture(self):
        self.t.flight=False
        async def fake(params,key,timeout):
            self.assertEqual(params['engine'],'google_hotels')
            return dict(properties=[dict(name='Demo',total_rate=dict(extracted_lowest=100))])
        with patch.object(api,'key','fake'),patch.object(api.live_search,'request',fake):
            r=await self.plan('live')
            self.assertEqual(list(self.approve(r)['links']),['Hotels'])

    async def test_preferred_and_budget_recovery(self):
        self.t.departure='morning'
        self.t.min_rating=4
        self.t.budget=800
        r=await self.plan()
        self.assertIn('07:30',r['offers']['Flights']['detail'])
        self.assertIn('Rating 4.4',r['offers']['Hotels']['detail'])
        self.assertFalse(r['ticket'])
        tip=r['suggestion']
        self.assertEqual(tip['period'],'afternoon')
        self.assertEqual(float(tip['savings']),110)
        revised=api.revise(api.Revision(draft=r['draft'],service=tip['service'],index=tip['index']))
        self.assertEqual(revised['total'],tip['total'])
        self.assertTrue(revised['ticket'])
        self.assertEqual(revised['offers']['Hotels'],r['offers']['Hotels'])
        self.assertIsNone(revised['suggestion'])

    async def test_rental_blocks_incompatible_tip(self):
        self.t.car=True
        self.t.departure='morning'
        self.t.min_rating=4
        r=await self.plan()
        self.assertTrue(r['ticket'])
        self.assertIsNone(r['suggestion'])

    async def test_unmatched_preferences_require_review(self):
        self.t.departure='late night'
        self.t.min_rating=5
        r=await self.plan()
        self.assertIsNone(r['ticket'])
        self.assertIn('late night',str(r['issues']))
        self.assertIn('guest score',str(r['issues']))

    async def test_duration_tip_uses_reported_minutes(self):
        self.t.one_way=True
        self.t.hotel=False
        self.t.departure="morning"
        async def fake(params,key,timeout):
            def row(hour,duration):
                leg=dict(airline="Fixture",departure_airport=dict(id="PHX",time=f"{self.t.start} {hour}:00"),
                         arrival_airport=dict(id="AGR",time=f"{self.t.start} 21:00"))
                return dict(flights=[leg],price=300,total_duration=duration)
            return dict(best_flights=[row("08",800),row("13",660)])
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',fake):
            r=await self.plan("live")
            self.assertIn("two hours",r["suggestion"]["reason"])
            self.assertEqual(r["suggestion"]["period"],"afternoon")

    async def test_flex_accept(self):
        self.t.flex_days=7
        self.t.car=True
        self.t.reserve=200
        self.t.pickup_time='17:00'
        r=await self.plan()
        self.assertEqual(len(r['checked_dates']),14)
        self.assertEqual(r['start'],self.t.start)
        tip=r['date_tip']
        self.assertEqual(tip['start'],self.t.start+timedelta(days=2))
        self.assertEqual(float(tip['savings']),140)
        new=api.revise(api.Revision(draft=r['draft'],service='Dates'))
        self.assertEqual(new['start'],tip['start'])
        self.assertEqual(new['total'],tip['total'])
        self.assertEqual(new['offers'],tip['offers'])
        self.assertTrue(new['rental'].startswith(str(tip['start'])))
        self.assertEqual(len(new['days']),5)
        with self.assertRaises(HTTPException):self.approve(r)
        self.assertEqual(self.approve(new)['links'],{})

    async def test_flex_live_limit(self):
        self.t.flex_days=3
        calls=[]
        async def fake(params,key,timeout):
            calls.append(params['engine'])
            if params['engine']=='google_hotels':
                return dict(properties=[dict(name='Demo',total_rate=dict(extracted_lowest=100))])
            back='departure_token' in params
            a,b=('AGR','PHX') if back else ('PHX','AGR')
            day=params['return_date' if back else 'outbound_date']
            leg=dict(airline='Sample',departure_airport=dict(id=a,time=f'{day} 08:00'),arrival_airport=dict(id=b,time=f'{day} 14:00'))
            return dict(best_flights=[dict(flights=[leg],price=300 if params['outbound_date']==str(self.t.start) else 200,departure_token='out')])
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',fake):
            r=await self.plan('live')
            self.assertEqual(len(calls),6)
            self.assertEqual(len(r['checked_dates']),1)
            self.assertEqual(float(r['date_tip']['savings']),200)
            self.assertTrue(self.approve(r)['links'])
            self.assertEqual(len(calls),6)

    async def test_flex_budget_and_lock(self):
        self.t.flex_days=1
        self.t.budget=700
        r=await self.plan()
        self.assertEqual(len(r['checked_dates']),2)
        self.assertFalse(r['ticket'])
        self.assertTrue(r['date_tip'])
        changed=api.revise(api.Revision(draft=r['draft'],service='Hotels',index=2))
        self.assertFalse(changed['date_tip'])
        with self.assertRaises(HTTPException):api.revise(api.Revision(draft=changed['draft'],service='Dates'))

    async def test_weather_dates_and_reuse(self):
        self.t.include_weather=True
        self.t.start=date.today()+timedelta(days=4)
        self.t.flight=False
        self.t.hotel=False
        day=str(self.t.start)
        data=dict(days={day:dict(low=9,high=15,rain=67),'2000-01-01':dict(low=1,high=7,rain=30)},as_of=str(date.today()))
        with patch.object(api,'key','fixture'), patch.object(api.trip_weather,'forecast',return_value=data) as lookup:
            r=await self.plan('live')
            self.assertEqual(list(r['weather']['days']),[day])
            self.assertEqual(self.approve(r)['links'],{})
            self.t.include_weather=False
            self.assertIsNone((await self.plan())['weather'])
            lookup.assert_awaited_once()

    async def test_forecast_timeout_and_horizon(self):
        with patch.object(api.trip_weather.httpx.AsyncClient,'get',side_effect=TimeoutError()) as get:
            for start in (date.today(),date.today()+timedelta(days=40)):
                self.assertEqual(await api.trip_weather.forecast(api.PLACES[self.t.place],start,0),{})
            get.assert_awaited_once()

    async def test_free_preview(self):
        with patch.object(api.live_search,'request') as provider:
            self.assertFalse(api.places()['live'])
            with self.assertRaises(HTTPException):await self.plan('live')
            with self.assertRaises(HTTPException):await api.search(self.t,'Flights')
            provider.assert_not_called()

    async def test_carrier_preference_and_simulation(self):
        self.t.airlines=['AA','DL']
        with patch.object(api.live_search,'request') as network:
            r=await self.plan()
            self.assertNotIn('simulation',r)
            self.assertIn('Delta Air Lines',r['offers']['Flights']['name'])
            tip=r['suggestion']
            self.assertIn('Outside your preferred airlines',tip['reason'])
            new=api.revise(api.Revision(draft=r['draft'],service='Flights',index=tip['index']))
            with self.assertRaises(HTTPException):self.approve(r)
            result=self.approve(new)
            self.assertTrue(result['simulation']['reference'].startswith('DEMO-'))
            self.assertIn('United Airlines',result['simulation']['outbound'])
            with self.assertRaises(HTTPException):self.approve(new)
            network.assert_not_called()

    async def test_booking_boundaries(self):
        self.t.airlines=['ZZ']
        with self.assertRaises(HTTPException):await self.plan()
        self.t.airlines=['BA']
        self.t.one_way=True
        r=await self.plan()
        self.assertIn('British Airways',r['offers']['Flights']['name'])
        self.assertIsNone(self.approve(r)['simulation']['inbound'])
        self.assertNotIn('simulation',self.approve(await self.plan(),False))
        self.t.flight=False
        self.assertNotIn('simulation',self.approve(await self.plan()))

    async def test_protected_fallback(self):
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request') as provider:
            for change in (dict(plan_id='paid'),dict(plan_monthly_price=1),dict(plan_searches_left=50),dict(this_month_usage=200)):
                self.status.return_value=dict(self.info,**change)
                r=await self.plan('live')
                self.assertEqual(r['mode'],'demo')
                self.assertTrue(r['fallback'])
                self.assertFalse(self.approve(r)['links'])
            provider.assert_not_called()

    async def test_free_cache(self):
        self.t.flight=False
        with patch.object(api,'key','fixture'),patch.object(api.live_search,'request',return_value=dict(properties=[dict(name='Demo',total_rate=dict(extracted_lowest=100))])) as provider:
            original=await self.plan('live')
            cached=await self.plan('live')
            self.assertEqual(provider.await_count,1)
            self.assertEqual(cached['mode'],'live')
            self.assertLessEqual(cached['offers']['Hotels']['expires'],original['offers']['Hotels']['expires'])

    def test_cycle_renewal(self):
        info=dict(self.info,this_month_usage=199,plan_searches_left=51)
        free_search.reserve(info,free_search.DB)
        with self.assertRaises(free_search.Blocked):free_search.reserve(info,free_search.DB)
        new=dict(self.info,plan_renewal_date=str(date.today()+timedelta(days=35)),this_month_usage=0,plan_searches_left=250)
        free_search.reserve(new,free_search.DB)
