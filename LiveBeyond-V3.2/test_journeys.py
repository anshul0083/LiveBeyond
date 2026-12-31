"""Local PostgreSQL integration. No remote prices, weather, or model calls."""
import unittest,secrets
from datetime import date,timedelta
from unittest.mock import patch
import api,agent32,journeys
from fastapi import HTTPException

class Journeys(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        journeys.initialize()
        self.device=secrets.token_hex(32)
        self.trip=api.Trip(place='Taj Mahal',origin='PHX',airport='AGR',party='Couple',
            people=2,days=5,start=date.today()+timedelta(days=30),currency='USD',
            diet='Vegetarian',reserve=50,budget=2000)
        async def simulated(*args):
            return await agent32.propose(*args,decide=lambda ctx,actions:actions[0])
        self.enterContext(patch.object(api,'propose',simulated))

    def tearDown(self):
        for row in journeys.listing(self.device):
            snap=row['snapshot']
            journeys.remove(self.device,snap['tripId'],snap['version'])

    def commit(self,plan):
        self.assertTrue(plan['ticket'],plan['issues'])
        result=api.decision(api.Decision(ticket=plan['ticket'],approve=True))
        req=api.SaveTrip(token=result['saveToken'],device=self.device)
        saved=api.save_trip(req)
        self.assertEqual(saved,api.save_trip(req))
        return saved['snapshot']

    async def first(self):
        return self.commit(await api.agent(api.Request32(trip=self.trip,mode='demo',priority='low cost')))

    async def add(self,snap,service):
        return await api.add_service(api.Addition(device=self.device,tripId=snap['tripId'],
                                                   version=snap['version'],service=service))

    async def test_both_orders(self):
        for first,second in [('Flights','Hotels'),('Hotels','Flights')]:
            self.trip.flight=first=='Flights'
            self.trip.hotel=first=='Hotels'
            snap=await self.first()
            proposal=await self.add(snap,second)
            self.assertEqual(proposal['offers'][first]['name'],snap['offers'][first]['name'])
            self.assertFalse(any(e.get('agent')==('flight' if self.trip.flight else 'hotel') for e in proposal['events']))
            with self.assertRaises(HTTPException):
                api.revise(api.Revision(draft=proposal['draft'],service=first,index=None))
            updated=self.commit(proposal)
            final=self.commit(await self.add(updated,'Car rental'))
            self.assertEqual(snap['tripId'],final['tripId'])
            self.assertEqual(final['bookingIds'][first],snap['bookingIds'][first])
            self.assertEqual(len(set(final['bookingIds'].values())),3)
            self.assertEqual(float(final['total']),sum(float(q['amount']) for q in final['offers'].values())+50)
            self.assertEqual(final['version'],3)
            with self.assertRaises(HTTPException):await self.add(final,first)
            self.tearDown()

    async def test_decline_stale_and_access(self):
        self.trip.hotel=False
        snap=await self.first()
        stale=await self.add(snap,'Hotels')
        discard=await self.add(snap,'Hotels')
        api.decision(api.Decision(ticket=discard['ticket'],approve=False))
        self.assertEqual(journeys.listing(self.device)[0]['snapshot'],snap)
        self.commit(await self.add(snap,'Car rental'))
        result=api.decision(api.Decision(ticket=stale['ticket'],approve=True))
        with self.assertRaises(HTTPException) as err:
            api.save_trip(api.SaveTrip(token=result['saveToken'],device=self.device))
        self.assertEqual(err.exception.status_code,409)
        with self.assertRaises(HTTPException):journeys.load(secrets.token_hex(32),snap['tripId'],2)

    async def test_over_budget(self):
        self.trip.hotel=False
        self.trip.budget=600
        snap=await self.first()
        plan=await self.add(snap,'Hotels')
        self.assertFalse(plan['ticket'])
        self.assertTrue(any('Over budget' in issue for issue in plan['issues']))
        self.assertEqual(journeys.listing(self.device)[0]['snapshot'],snap)


    async def test_readd_and_extend_draft(self):
        snap=await self.first()
        req=api.EditTrip(device=self.device,tripId=snap['tripId'],version=1)
        plan=await api.edit_trip(req)
        removed=self.commit(api.revise(api.Revision(draft=plan['draft'],service='Hotels',action='remove')))
        req.version=removed['version']
        draft=await api.edit_trip(req)
        hotel=api.DraftAddition(draft=draft['draft'],service='Hotels')
        plan=await api.add_draft(hotel)
        with self.assertRaises(HTTPException):await api.add_draft(hotel)
        chosen=api.revise(api.Revision(draft=plan['draft'],service='Hotels',index=2))
        result=await api.add_draft(api.DraftAddition(draft=chosen['draft'],service='Car rental'))
        self.assertEqual(result['offers']['Hotels'],chosen['offers']['Hotels'])
        self.assertEqual(result['options']['Hotels'],chosen['options']['Hotels'])
        self.assertEqual(journeys.listing(self.device)[0]['snapshot'],removed)
        final=self.commit(result)
        self.assertEqual(final['tripId'],snap['tripId'])
        self.assertEqual(set(final['bookingIds']),{'Flights','Hotels','Car rental'})
        self.assertEqual(final['bookingIds']['Flights'],snap['bookingIds']['Flights'])
        self.assertNotEqual(final['bookingIds']['Hotels'],snap['bookingIds']['Hotels'])
        self.assertEqual(float(final['total']),sum(float(q['amount']) for q in final['offers'].values())+50)

    async def test_edit_saved(self):
        snap=await self.first()
        req=api.EditTrip(device=self.device,tripId=snap['tripId'],version=1)
        plan=await api.edit_trip(req)
        self.assertEqual(set(plan['locks']),{'Flights','Hotels'})
        revised=api.revise(api.Revision(draft=plan['draft'],service='Hotels',index=2))
        self.assertEqual(journeys.listing(self.device)[0]['snapshot'],snap)
        updated=self.commit(revised)
        self.assertEqual(updated['tripId'],snap['tripId'])
        self.assertEqual(updated['version'],2)
        self.assertEqual(updated['bookingIds']['Flights'],snap['bookingIds']['Flights'])
        self.assertNotEqual(updated['bookingIds']['Hotels'],snap['bookingIds']['Hotels'])
        self.assertEqual(len(journeys.listing(self.device)),1)
        with self.assertRaises(HTTPException):await api.edit_trip(req)
        self.trip.hotel=False
        self.trip.budget=1500
        req.version=2
        req.request=api.Request32(trip=self.trip,mode='demo',priority='low cost')
        updated=self.commit(await api.edit_trip(req))
        saved,fixed=journeys.load(self.device,snap['tripId'],3)
        self.assertEqual(set(fixed),{'Flights'})
        self.assertEqual(saved['budget'],1500)
        self.assertEqual(updated['bookingIds']['Flights'],snap['bookingIds']['Flights'])

    async def test_edit_before_save(self):
        plan=await api.agent(api.Request32(trip=self.trip,mode='demo',priority='low cost'))
        result=api.decision(api.Decision(ticket=plan['ticket'],approve=True))
        req=api.EditTrip(device=self.device,tripId=result['tripId'],version=1,token=result['saveToken'])
        proposal=await api.edit_trip(req)
        self.assertEqual(journeys.listing(self.device),[])
        saved=self.commit(proposal)
        self.assertEqual(saved['version'],1)
        self.assertEqual(saved['tripId'],result['tripId'])
        self.assertEqual(saved['bookingIds'],result['bookingIds'])
        self.assertEqual(len(journeys.load(self.device,saved['tripId'],1)[1]),2)

    async def test_remove_restore_and_save(self):
        self.trip.car=True
        original=await self.first()
        req=api.EditTrip(device=self.device,tripId=original['tripId'],version=1)
        def revise(plan,kind,action='remove'):
            return api.revise(api.Revision(draft=plan['draft'],service=kind,action=action))
        plan=await api.edit_trip(req)
        for kind in ('Flights','Hotels','Car rental'):
            before=plan
            plan=revise(plan,kind)
            self.assertIsNone(plan['date_tip'])
            self.assertNotIn(kind,plan['options'])
            self.assertNotIn(kind,plan['offers'])
            self.assertNotIn(kind,plan['locks'])
            self.assertEqual(float(plan['total']),float(before['total'])-float(before['offers'][kind]['amount']))
            with self.assertRaises(HTTPException):revise(before,kind)
            plan=revise(plan,kind,'restore')
            self.assertEqual(plan['offers'],before['offers'])
        plan=revise(plan,'Flights')
        api.decision(api.Decision(ticket=plan['draft'],approve=False))
        self.assertEqual(journeys.listing(self.device)[0]['snapshot'],original)
        plan=await api.edit_trip(req)
        for kind in ('Flights','Hotels','Car rental'):
            plan=revise(plan,kind)
            saved=self.commit(plan)
            req.version+=1
            row,fixed=journeys.load(self.device,req.tripId,req.version)
            self.assertEqual(saved['tripId'],original['tripId'])
            self.assertNotIn(kind,fixed)
            self.assertNotIn(kind,saved['bookingIds'])
            self.assertNotIn('simulation',saved)
            for k in fixed:self.assertEqual(saved['bookingIds'][k],original['bookingIds'][k])
            if fixed:plan=await api.edit_trip(req)
        self.assertEqual(float(saved['total']),50)
        self.assertEqual(len(saved['days']),5)
        plan=await api.edit_trip(req)
        for kind in ('Car rental','Hotels','Flights'):
            plan=await api.add_draft(api.DraftAddition(draft=plan['draft'],service=kind))
        restored=self.commit(plan)
        self.assertEqual(restored['tripId'],original['tripId'])
        self.assertEqual(set(restored['bookingIds']),set(original['bookingIds']))
