import asyncio
from unittest.mock import patch, AsyncMock
from datetime import date, timedelta
import unittest
from streamlit.testing.v1 import AppTest
import live_search as ls

S=dict(links=['Hotels','Flights','Car rental'],start=date(2030,5,1),days=3,airport='JTR',origin='PHX',people=2,currency='USD')
HOTELS={'properties':[dict(name='Hotel A',total_rate={'extracted_after_taxes_fees':321.50}),dict(name='Nightly only',rate_per_night={'extracted_lowest':55})]}


class Live(unittest.TestCase):
    def test_selection_summary(self):
        from choices import selection_summary
        options={'Hotels':dict(name='Hotel <A>',amount='46',detail='Taxes & fees'),
                 'Flights':dict(name='AC 1720',amount='3290'),
                 'Car rental':dict(name='Compact',amount='120')}
        html=selection_summary(dict(S,choices=options))
        for text in ('Hotel &lt;A&gt;', 'Taxes &amp; fees','2 nights','PHX → JTR',
                     'USD 3,290.00','Compact','USD 120.00'):
            self.assertIn(text,html)
        self.assertEqual(html.count('<li>'),3)

    def test_hotel(self):
        self.assertEqual(ls.params_for(S,'Hotels','Oia',30)['check_out_date'],'2030-05-03')
        self.assertEqual([x['amount'] for x in ls.options(HOTELS,'Hotels',S)],['321.5'])
        with self.assertRaises(ls.Unavailable):
            ls.options(HOTELS,'Hotels',dict(S,currency='INR'))

    def test_flight(self):
        leg=dict(departure_airport=dict(id='PHX',time='2030-05-01 10:00'),arrival_airport=dict(id='JTR'),airline='Demo')
        data=dict(best_flights=[dict(flights=[leg],price=400,departure_token='out')])
        self.assertEqual(ls.options(data,'Flights',S)[0]['amount'],'800')
        self.assertEqual(ls.options(data,'Flights',dict(S,origin='JFK')),[])

        del data['best_flights'][0]['departure_token']
        self.assertEqual(ls.options(data,'Flights',S),[])
        self.assertEqual(ls.options(data,'Flights',S,outbound={'name':'Demo','detail':'PHX'}),[])

    def test_one_way(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',new_callable=AsyncMock) as fetch:
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(x for x in a.button if x.label==label).click().run()
                self.assertFalse(a.exception)
            click('Moraine Lake')
            a.selectbox(key='currency').select('CAD')
            click('Build my itinerary')
            start=a.session_state['plan']['start']
            n=a.session_state['revision']
            a.text_input(key=f'name_{n}_Hotels').set_value('Hotel')
            a.text_input(key=f'price_{n}_Hotels').set_value('632')
            click('Update itinerary and budget')
            click('Add flight')
            self.assertEqual(a.radio(key='flight_type').value,'Round trip')
            a.radio(key='flight_type').set_value('One way').run()
            fetch.assert_not_called()
            leg=dict(departure_airport=dict(id='PHX',time=f'{start} 10:00'),arrival_airport=dict(id='YYC'),airline='Demo')
            fetch.return_value=dict(search_parameters=dict(currency='CAD'),best_flights=[
                dict(flights=[leg],price=111,type='One way'),dict(flights=[leg],price=75,type='Round trip')])
            click('Search one-way flights')
            params=fetch.await_args.args[0]
            self.assertEqual(params['type'],2)
            self.assertEqual(params['outbound_date'],str(start))
            self.assertNotIn('return_date',params)
            self.assertNotIn('departure_token',params)
            self.assertEqual(sum(b.label=='Select one-way flight' for b in a.button),1)
            a.radio(key='flight_type').set_value('Round trip').run()
            self.assertTrue(any(b.label=='Search round trips' for b in a.button))
            a.radio(key='flight_type').set_value('One way').run()
            click('Select one-way flight')
            plan=a.session_state['plan']
            self.assertEqual(plan['selected_total'],'854')
            self.assertIn('one+way',plan['links']['Flights'])
            self.assertNotIn('returning',plan['links']['Flights'])
            self.assertIn('One-way flight',str(plan['itinerary'][0]))
            self.assertNotIn('return to YYC',str(plan['itinerary'][-1]))
            self.assertIn('Check out',str(plan['itinerary'][-1]))
            click('Confirm selections')
            self.assertEqual(a.session_state['review'],'approved')
            fetch.assert_awaited_once()

    def test_rome_overnight_arrival(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',new_callable=AsyncMock) as fetch:
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(x for x in a.button if x.label==label).click().run()
                self.assertFalse(a.exception)
            click('Colosseum')
            next(x for x in a.number_input if x.label=='Days').set_value(5)
            click('Build my itinerary')
            start=a.session_state['plan']['start']
            arrival=start+timedelta(days=2)
            end=start+timedelta(days=4)
            def flight(origin,dest,depart,land):
                leg=dict(airline='Demo',departure_airport=dict(id=origin,time=depart),
                         arrival_airport=dict(id=dest,time=land))
                return dict(best_flights=[dict(flights=[leg],price=1103,departure_token='out')])
            def hotel(price):
                return dict(properties=[dict(name='Hotel Impero',total_rate=dict(extracted_lowest=price))])
            fetch.side_effect=[hotel(304),flight('PHX','FCO',f'{start} 23:59',f'{arrival} 09:40'),
                               flight('FCO','PHX',f'{end} 19:45',f'{end+timedelta(days=1)} 22:34'),hotel(180)]
            click('Compare Google Hotels')
            click('Add to itinerary')
            click('Add flight')
            click('Search round trips')
            click('Select flight and remove hotel')
            self.assertEqual(a.session_state['plan']['selected_total'],'2206')
            self.assertEqual(fetch.await_count,3)
            click('Add hotel')
            click('Compare Google Hotels')
            params=fetch.await_args.args[0]
            self.assertEqual((params['check_in_date'],params['check_out_date']),(str(arrival),str(end)))
            click('Add to itinerary')
            plan=a.session_state['plan']
            self.assertEqual(plan['selected_total'],'2386')
            self.assertTrue(plan['checked'])
            self.assertIn(str(arrival),plan['links']['Hotels'])
            self.assertIn('In transit',str(plan['itinerary'][1]))
            self.assertIn('Hotel Impero',str(plan['itinerary'][2]))
            self.assertIn('Leonardo Express',str(plan['itinerary'][2]))
            click('Confirm selections')
            self.assertEqual(fetch.await_count,4)

    def test_alternate_airport(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',new_callable=AsyncMock) as fetch:
            fetch.side_effect=[HOTELS,{},{}]
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(x for x in a.button if x.label.startswith(label)).click().run()
                self.assertFalse(a.exception)
            click('Taj Mahal')
            click('Build my itinerary')
            click('Compare Google Hotels')
            click('Add to itinerary')
            click('Add flight')
            a.radio(key='flight_type').set_value('One way').run()
            click('Search one-way flights')
            self.assertTrue(any('Jaipur (JAI)' in b.label for b in a.button))
            click('Use New Delhi (DEL)')
            self.assertEqual(fetch.await_count,2)
            plan=a.session_state['plan']
            self.assertEqual(plan['airport'],'DEL')
            self.assertEqual(plan['selected_total'],'321.5')
            self.assertIn('From DEL',str(plan['itinerary']))
            self.assertEqual(a.radio(key='flight_type').value,'One way')
            click('Search one-way flights')
            p1,p2=[c.args[0] for c in fetch.await_args_list[1:]]
            self.assertEqual(p1['arrival_id'],'AGR')
            self.assertEqual(p2,dict(p1,arrival_id='DEL'))
            self.assertEqual(fetch.await_count,3)

    def test_rome(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',return_value={}) as fetch:
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(x for x in a.button if x.label==label).click().run()
                self.assertFalse(a.exception)
            a.selectbox(key='origin_airport').select('BOM')
            click('Colosseum')
            for airport,transfer in [('FCO','Leonardo Express'),('CIA','Ciampino')]:
                if airport=='CIA':
                    a.selectbox(key='arrival_Colosseum').select('CIA')
                click('Build my itinerary')
                self.assertIn(transfer,str(a.session_state['plan']['itinerary']))
                a.radio(key='service_Colosseum').set_value('Flights').run()
                click('Search round trips')
                params=fetch.await_args.args[0]
                self.assertEqual((params['departure_id'],params['arrival_id']),('BOM',airport))
                self.assertTrue(any('BOM → '+airport in w.value for w in a.warning))
            self.assertEqual(fetch.await_count,2)

    def test_rental(self):
        car=dict(supplier='Sample',name='Compact',seats=4,extracted_price=90)
        with patch.object(ls,'request',new_callable=AsyncMock) as fetch:
            fetch.side_effect=[dict(suggestions=[dict(type='airport',id='123',name='Santorini (JTR)')]),
                               dict(cars=[car,dict(car,seats=1)])]
            result=asyncio.run(ls.search(S,'Car rental','Oia',30,'fake'))
            self.assertEqual(len(result),1)
            self.assertEqual(fetch.call_args.args[0]['pick_up_id'],'123')
            self.assertEqual(fetch.await_count,2)
            self.assertEqual(fetch.await_args_list[0].args[2],5)
            self.assertEqual(fetch.await_args_list[1].args[2],18)

    def test_rental_period(self):
        from choices import rental_dates, rental_duration, rental_average
        start=S['start']
        self.assertEqual(rental_duration(*rental_dates(S)),'2 rental days')
        self.assertEqual(rental_average(S,'48.54'),'USD 24.27 per day on average')
        self.assertEqual(rental_duration(*rental_dates(dict(S,days=2))),'1 rental day')
        for first,last in [(-1,2),(1,1),(2,1),(0,3)]:
            with self.assertRaises(ValueError):
                ls.params_for(dict(S,pickup=start+timedelta(days=first),dropoff=start+timedelta(days=last)),'Car rental','Oia',30)

    def test_rental_added_later(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',new_callable=AsyncMock) as fetch:
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(x for x in a.button if x.label==label).click().run()
                self.assertFalse(a.exception)
            def rental(value):
                next(x for x in a.checkbox if x.label=='Include car rental').set_value(value).run()
                self.assertFalse(a.exception)
            click('Colosseum')
            a.selectbox(key='stay_preference').select('Family').run()
            next(x for x in a.number_input if x.label=='Days').set_value(7)
            a.number_input(key='travelers').set_value(5)
            click('Build my itinerary')
            rental(True)
            self.assertEqual(a.radio(key='service_Colosseum').value,'Car rental')
            rental(False)
            click('Build my itinerary')
            for kind,amount in [('Hotels','400'),('Flights','900')]:
                n=a.session_state['revision']
                a.text_input(key=f'name_{n}_{kind}').set_value('Demo '+kind)
                a.text_input(key=f'price_{n}_{kind}').set_value(amount)
            click('Update itinerary and budget')
            click('Confirm selections')
            rental(True)
            self.assertFalse(a.warning)
            start=a.session_state['plan']['start']
            def set_date(label,offset):
                next(x for x in a.date_input if x.label==label).set_value(start+timedelta(days=offset)).run()
                self.assertFalse(a.exception)
            set_date('Car pickup',2)
            set_date('Car return',2)
            self.assertTrue(a.error)
            self.assertTrue(next(x for x in a.button if x.label=='Build my itinerary').disabled)
            set_date('Car return',4)
            self.assertEqual(a.session_state['review'],'review')
            self.assertEqual(a.session_state['plan']['selected_total'],'1300')
            fetch.assert_not_called()
            fetch.side_effect=[dict(suggestions=[dict(type='airport',id='123',code='FCO')]),
                               dict(cars=[dict(supplier='Sample',name='SUV',seats=5,extracted_price=90)])]
            click('Search rental cars')
            params=fetch.await_args.args[0]
            self.assertEqual(params['pick_up_date'],str(start+timedelta(days=2)))
            self.assertEqual(params['drop_off_date'],str(start+timedelta(days=4)))
            self.assertEqual(params['pick_up_time'],params['drop_off_time'])
            self.assertTrue(any('USD 45.00 per day' in x.value for x in a.caption))
            click('Select car')
            card=next(x.proto.body for x in a.get('html') if 'Sample · SUV' in x.proto.body)
            for text in ('2 rental days','45.00 per day','90.00 total','10 AM'):
                self.assertIn(text,card)
            schedule=a.session_state['plan']['itinerary']
            self.assertIn('Collect rental',str(schedule[2]))
            self.assertIn('Return rental',str(schedule[4]))
            self.assertNotIn('SUV',str(schedule[0]+schedule[-1]))
            self.assertEqual(a.session_state['plan']['selected_total'],'1390')
            self.assertIn('SUV',str(a.session_state['plan']['itinerary']))
            set_date('Car return',5)
            self.assertEqual(a.session_state['plan']['selected_total'],'1390')
            click('Update rental dates')
            self.assertEqual(a.session_state['plan']['selected_total'],'1300')
            self.assertTrue(any(x.label=='Search rental cars' for x in a.button))
            set_date('Car return',4)
            click('Select car')
            rental(False)
            self.assertEqual(a.session_state['plan']['selected_total'],'1390')
            click('Build my itinerary')
            self.assertEqual(a.session_state['plan']['selected_total'],'1300')
            self.assertEqual(set(a.session_state['plan']['choices']),{'Flights','Hotels'})
            self.assertEqual(fetch.await_count,2)

    def test_rental_flight_conflict(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',new_callable=AsyncMock) as fetch:
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(b for b in a.button if b.label==label).click().run()
                self.assertFalse(a.exception)
            click('Santorini')
            next(x for x in a.checkbox if x.label=='Include car rental').check()
            click('Build my itinerary')
            start=a.session_state['plan']['start']
            end=start+timedelta(days=2)
            def flight(origin,dest,depart,land):
                leg=dict(airline='Demo',departure_airport=dict(id=origin,time=depart),
                         arrival_airport=dict(id=dest,time=land))
                return dict(best_flights=[dict(flights=[leg],price=200,departure_token='out')])
            airport=dict(suggestions=[dict(type='airport',id='123',code='JTR')])
            car=dict(cars=[dict(supplier='Demo',name='Car',seats=5,extracted_price=90)])
            fetch.side_effect=[airport,car,HOTELS,flight('PHX','JTR',f'{start} 02:00',f'{start} 15:20'),
                               flight('JTR','PHX',f'{end} 09:00',f'{end} 19:30'),airport,car]
            for label in ('Search rental cars','Select car','Add hotel','Compare Google Hotels',
                          'Add to itinerary','Add flight','Search round trips','Select round trip'):
                click(label)
            self.assertFalse(a.session_state['plan']['checked'])
            self.assertFalse(any(b.label=='Confirm selections' for b in a.button))
            click('Use suggested rental times')
            plan=a.session_state['plan']
            self.assertEqual(set(plan['choices']),{'Hotels','Flights'})
            self.assertEqual(plan['selected_total'],'721.5')
            self.assertEqual(fetch.await_count,5)
            click('Search rental cars')
            params=fetch.await_args.args[0]
            self.assertEqual((params['pick_up_time'],params['drop_off_time']),('16:20','06:00'))
            click('Select car')
            plan=a.session_state['plan']
            self.assertTrue(plan['checked'])
            self.assertIn('4:20 PM',str(plan['itinerary']))
            self.assertIn('6 AM',str(plan['itinerary']))
            self.assertEqual(fetch.await_count,7)
            click('Confirm selections')

    def test_timeout(self):
        with patch.object(ls,'request',side_effect=TimeoutError) as fetch:
            with self.assertRaises(ls.StopCalls):
                asyncio.run(ls.search(S,'Hotels','Oia',30,'fake'))
            fetch.assert_awaited_once()

    def test_form(self):
        with patch.object(ls,'api_key',return_value='fake'), patch.object(ls,'request',return_value=HOTELS) as fetch:
            a=AppTest.from_file('app.py',default_timeout=45).run()
            def click(label):
                next(x for x in a.button if x.label==label).click().run()
                self.assertFalse(a.exception)
            click('Santorini')
            a.number_input(key='budget').set_value(1000.)
            click('Build my itinerary')
            fetch.assert_not_called()
            click('Compare Google Hotels')
            click('Add to itinerary')
            self.assertIn('678.50',a.session_state['plan']['budget_note'])
            s=a.session_state['plan']
            self.assertIn('Hotel A',str(s['itinerary'][0]))
            self.assertIn('Hotel A',str(s['itinerary'][-1]))
            self.assertIn('Hotel+A',s['links']['Hotels'])
            self.assertFalse(any(x.label=='Add to itinerary' for x in a.button))
            def check_summary():
                headers=[x.value for x in a.subheader]
                self.assertIn('Your selections',headers)
                details=next(e for e in a.expander if e.label=='Day-by-day itinerary')
                self.assertFalse(details.proto.expanded)
                self.assertTrue(any('Day 1' in x.value for x in details.markdown))
                card=next(x.proto.body for x in a.get('html') if 'Estimated total for your group' in x.proto.body)
                self.assertIn('Budget remaining',card)
                self.assertIn('USD 721.50' if 'Flights' in a.session_state['plan']['choices'] else 'USD 321.50',card)
                self.assertIn('USD 360.75' if 'Flights' in a.session_state['plan']['choices'] else 'USD 160.75',card)
                self.assertNotIn('Compare travel options',headers)
                self.assertFalse(any(x.label=='Search for' for x in a.radio))
            check_summary()
            click('Change hotel')
            self.assertNotIn('Your selections',[x.value for x in a.subheader])
            click('← Back to your selections')
            check_summary()
            fetch.assert_awaited_once()
            from datetime import timedelta
            start=s['start']
            end=start+timedelta(days=s['days']-1)
            leg=dict(departure_airport=dict(id='PHX',time=f'{start} 10:00'),arrival_airport=dict(id='JTR'),airline='Demo')
            back=dict(departure_airport=dict(id='JTR',time=f'{end} 15:00'),arrival_airport=dict(id='PHX'),airline='Home')
            fetch.side_effect=[
                dict(best_flights=[dict(flights=[leg],price=210,departure_token='other'),
                                   dict(flights=[leg],price=180,departure_token='pair123')]),
                dict(other_flights=[dict(flights=[back],price=200,type='Round trip')])]
            click('Add flight')
            click('Search round trips')
            for call in fetch.await_args_list[-2:]:
                self.assertEqual(call.args[0]['outbound_date'],str(start))
                self.assertEqual(call.args[0]['return_date'],str(end))
            self.assertTrue(any(x.value=='Outbound · Demo' for x in a.text))
            self.assertTrue(any(x.value=='Return · Home' for x in a.text))
            self.assertTrue(any(x.label=='Select round trip' for x in a.button))
            a.run()
            self.assertEqual(fetch.await_count,3)
            self.assertEqual(fetch.await_args.args[0]['departure_token'],'pair123')
            self.assertNotIn('Flights',a.session_state['plan']['choices'])
            click('Change outbound')
            click('View round trips')
            click('Select round trip')
            plan=a.session_state['plan']
            self.assertIn('Home',str(plan['itinerary'][-1]))
            self.assertIn('Demo',str(plan['itinerary'][0]))
            self.assertNotIn('pair123',str(plan))
            check_summary()
            self.assertIn('278.50',a.session_state['plan']['budget_note'])
            self.assertEqual(set(a.session_state['plan']['choices']),{'Hotels','Flights'})
            click('Confirm selections')
            card=next(x.proto.body for x in a.get('html') if 'Search hotels' in x.proto.body)
            self.assertIn('Search flights',card)
            self.assertNotIn('Search rentals',card)
            a.session_state['plan']['choices']['Hotels']['expires']=0
            a.run()
            self.assertEqual(a.session_state['review'],'review')
            self.assertFalse(any('Search hotels' in x.proto.body for x in a.get('html')))
            self.assertEqual(fetch.await_count,3)

if __name__=='__main__':
    unittest.main()
