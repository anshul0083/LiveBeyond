import unittest
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor
from call_guard import CallGuard, StopCalls


class Limits(unittest.TestCase):
    def test_duplicate(self):
        g, api = CallGuard(), Mock(return_value=42)
        g.read('flight',{'from':'PHX','to':'JTR'},api)
        self.assertEqual(42,g.read('flight',{'to':'JTR','from':'PHX'},api))
        api.assert_called_once()

    def test_concurrent_duplicate(self):
        g = CallGuard()
        def fetch(timeout):
            with self.assertRaises(StopCalls):
                g.read('weather',{},self.fail)
            return 42
        self.assertEqual(g.read('weather',{},fetch),42)

    def test_timeout(self):
        g, api = CallGuard(), Mock(side_effect=TimeoutError)
        for _ in range(5):
            with self.assertRaises(StopCalls):
                g.read('weather',{},api,retry_safe=True)
        self.assertEqual(api.call_count,2)

    def test_nonretryable(self):
        g, api = CallGuard(), Mock(side_effect=PermissionError)
        with self.assertRaises(PermissionError):
            g.read('flight',{},api,retry_safe=True)
        with self.assertRaises(StopCalls):
            g.read('flight',{},api)
        api.assert_called_once()

    def test_parallel_limit(self):
        g = CallGuard()
        def attempt(n):
            try:
                return g.read('search',{'id':n},lambda timeout: 1)
            except StopCalls:
                return 0
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(attempt,range(30))),6)

    def test_supervisor_loop(self):
        g = CallGuard()
        for _ in range(12):
            g.enter_node()
        with self.assertRaises(StopCalls):
            g.enter_node()

    def test_deadline(self):
        now = [0]
        g = CallGuard(clock=lambda:now[0])
        now[0] = 20
        with self.assertRaises(StopCalls):
            g.read('weather',{},self.fail)

    def test_default_no_retry(self):
        g, api = CallGuard(), Mock(side_effect=TimeoutError)
        with self.assertRaises(StopCalls):
            g.read('flight',{},api)
        api.assert_called_once()


if __name__ == '__main__':
    unittest.main()
