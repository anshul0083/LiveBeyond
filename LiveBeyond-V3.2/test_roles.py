"""Offline checks for role-scoped decisions and handoffs."""
import unittest
from datetime import date, timedelta
import api, agent32


class RoleTests(unittest.IsolatedAsyncioTestCase):
    def trip(self):
        t=api.Trip(place='Taj Mahal',origin='PHX',airport='AGR',party='Couple',
                   people=2,days=5,start=date.today()+timedelta(days=30),
                   currency='USD',diet='Vegetarian',car=True,pickup_time='17:00')
        s=t.model_dump(exclude_none=True)
        return dict(s,pickup=t.start,dropoff=t.start+timedelta(days=4))

    async def test_recovery_and_role_boundaries(self):
        calls=[]
        def decide(ctx,actions):
            role=ctx['role']
            calls.append((role,ctx,actions))
            return actions[-1]
        result=await agent32.propose(self.trip(),'recovery','low cost',True,None,decide)
        self.assertEqual(set(r for r,_,_ in calls),set(agent32.ROLES))
        self.assertEqual(result['trip']['airport'],'DEL')
        self.assertEqual([r for r,_,_ in calls].count('flight'),2)
        for role,ctx,actions in calls:
            if role in ('hotel','rental'):
                self.assertEqual(ctx['airport'],'DEL')
                self.assertEqual(actions,agent32.STRATEGIES[role])
            self.assertNotIn('pay',actions)
        self.assertEqual(calls[-1][0],'critic')
        self.assertTrue(any(e['tool']=='transfer_review' for e in result['events']))
        self.assertTrue(any('Terrace Suites' in e['result'] for e in result['events']))
        self.assertEqual(result['trip']['choices']['Hotels']['name'],'Sample City Inn')

    async def test_specialist_cannot_cross_roles(self):
        def decide(ctx,actions):
            return 'hotel' if ctx['role']=='flight' else actions[-1]
        with self.assertRaisesRegex(ValueError,'Invalid flight'):
            await agent32.propose(self.trip(),'demo','best value',False,None,decide)

    async def test_critic_cannot_issue_approval(self):
        def decide(ctx,actions):
            return 'approve' if ctx['role']=='critic' else actions[0]
        with self.assertRaisesRegex(ValueError,'Invalid critic'):
            await agent32.propose(self.trip(),'demo','best value',False,None,decide)
