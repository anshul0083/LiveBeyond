"""No credentials, real searches or Redis commands required."""
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
import cache32 as c
import api,free_search as f

class TestCache(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(c,'remote',('https://test.upstash.io','test',Fernet(Fernet.generate_key()),b'test')))
        self.enterContext(patch.object(c,'cooldown',0))
        c.LOCAL.clear()
        self.addCleanup(c.LOCAL.clear)

    async def test_encrypted_hit_and_expiration(self):
        store={}
        async def command(op,key,*args):
            if op=='GET':return store.get(key)
            store[key]=args[0]
            self.assertEqual(args[1:],('EX',900))
            return 'OK'
        with patch.object(c,'command',command):
            params={'q':'San Francisco'}
            result={'properties':[{'name':'Synthetic Hotel'}]}
            expiry=await c.put('google_hotels',params,result)
            self.assertNotIn('San Francisco',str(store))
            self.assertNotIn('Synthetic Hotel',str(store))
            c.LOCAL.clear()
            self.assertEqual(await c.get('google_hotels',params),(expiry,result))
            with patch.object(c.time,'time',return_value=expiry+1):
                self.assertIsNone(await c.get('google_hotels',params))

    async def test_outage_local_fallback(self):
        with patch.object(c.httpx.AsyncClient,'post',side_effect=TimeoutError()) as request:
            self.assertIsNone(await c.get('weather',{}))
            await c.put('weather',{},dict(days={}))
            self.assertIsNotNone(await c.get('weather',{}))
            request.assert_awaited_once()
            self.assertTrue(c.metrics()['cooldown'])

    async def test_invalid_remote_data(self):
        with patch.object(c,'command',return_value='invalid'):
            self.assertIsNone(await c.get('weather',{}))

    def test_filter(self):
        data=f.compact('google_hotels',dict(api_key='secret',search_metadata={'email':'secret'},
              properties=[dict(name='Example',address='secret',total_rate={'extracted_lowest':10})]))
        self.assertNotIn('secret',str(data))
