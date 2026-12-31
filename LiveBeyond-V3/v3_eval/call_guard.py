"""V3 single-process reference guard. Share one instance across the whole request."""
import asyncio
from contextlib import contextmanager, asynccontextmanager
import json
from threading import Lock
from time import monotonic


class StopCalls(RuntimeError):
    pass


class CallGuard:
    def __init__(self, limit=6, steps=12, seconds=20, clock=monotonic):
        self.remaining = limit
        self.steps = steps
        self.clock = clock
        self.deadline = clock() + seconds
        self.lock = Lock()
        self.seen = set()
        self.results = {}
        self._paused_left = None
        self._active = 0
        self._phase = False

    def _time_left(self):
        if self._paused_left is not None:
            raise StopCalls('waiting for human')
        left = self.deadline - self.clock()
        if left <= 0:
            raise StopCalls('deadline')
        return left

    def pause_for_review(self):
        with self.lock:
            if self._active or self._phase:
                raise StopCalls('work still running')
            self._paused_left = self._time_left()

    def resume_after_review(self):
        with self.lock:
            if self._paused_left is None:
                raise StopCalls('no pending review')
            self.deadline = self.clock() + self._paused_left
            self._paused_left = None
            # No cache hits across a human wait. A fresh quote needs a new revision.
            self.results.clear()

    @asynccontextmanager
    async def active_phase(self):
        """Wrap each supervisor phase, including its structured child tasks."""
        with self.lock:
            left = self._time_left()
            if self._phase:
                raise StopCalls('phase already running')
            self._phase = True
        timer = asyncio.timeout(left)
        try:
            async with timer:
                yield
            with self.lock:
                self._time_left()
        except ExceptionGroup as exc:
            # Concurrent child deadlines can fire alongside the supervisor timer.
            _, other = exc.split(lambda e: isinstance(e, StopCalls) and str(e) == 'deadline')
            if other is None:
                raise StopCalls('deadline') from exc
            raise
        except TimeoutError as exc:
            if timer.expired():
                raise StopCalls('deadline') from exc
            raise
        finally:
            with self.lock:
                self._phase = False
                if timer.expired():
                    self.deadline = self.clock()

    def enter_node(self):
        with self.lock:
            self._time_left()
            if self.steps <= 0:
                raise StopCalls('step limit')
            self.steps -= 1

    @contextmanager
    def _request(self, operation, normalized_args):
        key = (operation, json.dumps(normalized_args, sort_keys=True, allow_nan=False))
        with self.lock:
            self._time_left()
            if key in self.seen and key not in self.results:
                raise StopCalls('duplicate in progress or previously failed')
            cached = key in self.results
            self.seen.add(key)
            self._active += 1
        try:
            yield key, cached
        finally:
            with self.lock:
                self._active -= 1

    def _reserve(self, cap=5):
        with self.lock:
            timeout = min(self._time_left(), cap)
            if self.remaining <= 0:
                raise StopCalls('request limit')
            self.remaining -= 1
            return timeout

    def _save(self, key, result):
        with self.lock:
            self._time_left()
            self.results[key] = result
            return result

    def read(self, operation, normalized_args, fetch, *, retry_safe=False):
        """Synchronous callbacks must enforce the supplied timeout themselves."""
        with self._request(operation, normalized_args) as (key, cached):
            if cached:
                return self.results[key]
            for attempt in range(2):
                timeout = self._reserve()
                try:
                    result = fetch(timeout)
                except TimeoutError:
                    if attempt or not retry_safe:
                        raise StopCalls('timeout') from None
                    continue
                return self._save(key, result)

    async def read_async(self, operation, normalized_args, fetch, *, retry_safe=False, timeout_cap=5):
        """For cooperative reads only. No SDK retries or detached tasks."""
        with self._request(operation, normalized_args) as (key, cached):
            if cached:
                return self.results[key]
            for attempt in range(2):
                timeout = self._reserve(timeout_cap)
                timer = asyncio.timeout(timeout)
                try:
                    async with timer:
                        result = await fetch(timeout)
                    if timer.expired():
                        raise TimeoutError
                except TimeoutError:
                    with self.lock:
                        self._time_left()
                    if attempt or not retry_safe:
                        raise StopCalls('timeout') from None
                    continue
                return self._save(key, result)
