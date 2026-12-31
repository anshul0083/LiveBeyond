"""Offline regression cases for planning, approval and provider routing."""
import asyncio
from copy import deepcopy
from datetime import date
from time import time
import unittest
from unittest.mock import patch

import live_search as live
import planner

TRIP = dict(place='Moraine Lake', origin='PHX', start=date(2030,5,1), days=3,
            party='Couple', people=2, car=True, currency='CAD', diet='Vegetarian',
            choices={'Hotels':dict(name='Hotel',amount='632',currency='CAD')})


def flight(origin, dest, day, arrival):
    leg = dict(airline='Demo', departure_airport=dict(id=origin,time=f'2030-05-0{day} 09:00'),
               arrival_airport=dict(id=dest,time=f'2030-05-0{day} {arrival}'))
    return dict(search_parameters=dict(currency='CAD'),
                best_flights=[dict(price=100,flights=[leg],departure_token='private')])


class Critic(unittest.TestCase):
    def test_audit(self):
        plan,trace = planner.build(TRIP)
        self.assertEqual(len(trace),7)
        for bad,node in [
            (dict(selected_total='999999'),'budget_check'),
            (dict(over_budget=True),'budget_check'),
            (dict(itinerary=[[('meaningless','')]]*3),'itinerary'),
            (dict(highlights=[]),'destination'),
            (dict(highlights=plan['highlights'][:1]+[('Wrong meal','https://invalid.example')]),'destination'),
            (dict(links={}), 'transport'),
            (dict(lodging=dict(plan['lodging'],hotel='Wrong hotel')), 'accommodation')]:
            result = planner.critic(dict(plan, **bad))
            self.assertFalse(result['checked'])
            self.assertEqual(result['retry_node'],node)

    def test_repairs(self):
        correct = planner.budget_check(TRIP)
        with patch.object(live,'request') as provider, patch.object(planner,'destination',
                side_effect=[dict(highlights=[]),planner.destination(TRIP)]), patch.object(
                planner,'budget_check',side_effect=[dict(correct,selected_total='999999'),correct]):
            plan,trace = planner.build(TRIP)
            self.assertTrue(plan['checked'])
            self.assertEqual(plan['selected_total'],'632')
            self.assertEqual(plan['repairs'],['destination','budget_check'])
            self.assertIn('Critic recheck 2',trace)
            provider.assert_not_called()

    def test_limit(self):
        with patch.object(live,'request') as provider, patch.object(planner,'itinerary',
                return_value=dict(itinerary=[[('junk','')]]*3)) as run:
            with self.assertRaisesRegex(ValueError,'two corrections'):
                planner.build(TRIP)
            self.assertEqual(run.call_count,3)
            provider.assert_not_called()

    def test_flights_and_rental(self):
        s,_ = planner.build(deepcopy(TRIP))
        trace = []
        with patch.object(live,'request',side_effect=[flight('PHX','YYC',1,'12:00'),
                                                     flight('YYC','PHX',3,'14:00')]) as fetch:
            out = asyncio.run(live.search(s,'Flights','Banff',30,'fake',trace=trace))[0]
            pair = asyncio.run(live.search(s,'Flights','Banff',30,'fake',outbound=out))[0]
            self.assertEqual(fetch.await_count,2)
        self.assertEqual([step['Step'] for step in trace],['supervisor','flight_search','quote_check'])
        self.assertNotIn('private',str(pair))
        pair['expires'] = time()+600
        s['choices']['Flights'] = pair
        self.assertTrue(planner.build(s)[0]['checked'])
        for bad in (dict(expires=0), dict(return_name=''), dict(return_detail=''),
                    dict(one_way=True), dict(amount='1')):
            altered = deepcopy(s)
            altered['choices']['Flights'].update(bad)
            plan,_ = planner.build(altered)
            self.assertFalse(plan['checked'])
            self.assertFalse(plan['repairs'])
        car = dict(supplier='Demo',name='Car',seats=4,extracted_price=99)
        data = dict(search_parameters=dict(currency='CAD'),cars=[car])
        quote = live.options(data,'Car rental',s)[0]
        quote['expires'] = time()+600
        quote['evidence']['seats'] = 1
        s['choices']['Car rental'] = quote
        plan,_ = planner.build(s)
        self.assertFalse(plan['checked'])
        for word in ('pickup','seats','before the flight'):
            self.assertIn(word,str(plan['review_issues']))

    def test_hotel(self):
        s,_ = planner.build(deepcopy(TRIP))
        data = dict(search_parameters=dict(currency='CAD'),
                    properties=[dict(name='Hotel',total_rate=dict(extracted_lowest=632))])
        with patch.object(live,'request',return_value=data) as fetch:
            trace = []
            hotel = asyncio.run(live.search(s,'Hotels','Banff',30,'fake',trace=trace))[0]
            self.assertEqual(trace[1]['Step'],'hotel_search')
            hotel['expires'] = time()+600
            s['choices']['Hotels'] = hotel
            self.assertTrue(planner.build(s)[0]['checked'])
            hotel['evidence']['end'] = s['start']
            self.assertFalse(planner.build(s)[0]['checked'])
            fetch.assert_awaited_once()


if __name__=='__main__':
    unittest.main()
