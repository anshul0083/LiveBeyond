"""Explicit metadata-only spans. Never pass inputs, outputs or exceptions to the SDK."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from inspect import iscoroutinefunction
from threading import Lock
from time import perf_counter
from urllib.parse import urlsplit
import os

_parent = ContextVar('lb_parent', default=None)
_history = ContextVar('lb_history', default=None)
_lock = Lock()
_client = None
_status = 'Local only'


def configure(history, secrets=None):
    """Bind a per-session local report. Only the SDK client is process-wide."""
    global _client, _status
    _history.set(history)
    def setting(key):
        return str(os.environ.get(key, (secrets or {}).get(key, ''))).strip()
    with _lock:
        if _client is not None:
            return _status
        if setting('LANGFUSE_ENABLED').lower() != 'true':
            return 'Local only'
        try:
            url = setting('LANGFUSE_BASE_URL').rstrip('/')
            pk, sk = setting('LANGFUSE_PUBLIC_KEY'), setting('LANGFUSE_SECRET_KEY')
            host = urlsplit(url)
            if not (pk and sk and host.hostname and not host.username and not host.password
                    and (host.scheme == 'https' or (host.scheme == 'http' and
                         host.hostname in ('localhost', '127.0.0.1', '::1')))):
                return 'Local only · check Langfuse URL and keys'
            from langfuse import Langfuse
            from opentelemetry.sdk.trace import TracerProvider
            _client = Langfuse(public_key=pk, secret_key=sk, base_url=url,
                               tracer_provider=TracerProvider(), timeout=3,
                               environment='cloud' if os.getenv('LIVEBEYOND_MODE')=='cloud' else 'local')
            _status = 'Langfuse configured · delivery unverified'
        except Exception:
            _status = 'Local only · Langfuse initialization failed'
        return _status


@contextmanager
def step(name, kind='span'):
    parent = _parent.get()
    root = parent is None
    report = {'steps':[], 'trace_id':''} if root else parent[1]
    span = None
    start = perf_counter()
    row = {'Step':name, 'Outcome':'ok'}
    report['steps'].append(row)
    owner = _client if root else parent[0]
    if owner is not None:
        try:
            span = owner.start_observation(name=name, as_type=kind)
            if root:
                report['trace_id'] = span.trace_id
        except Exception:
            report['export_error'] = True
    token = _parent.set((span,report))
    metrics = {}
    try:
        yield metrics
    except BaseException:
        metrics['outcome'] = 'error'
        raise
    finally:
        _parent.reset(token)
        row['ms'] = round((perf_counter()-start)*1000,2)
        row['Outcome'] = metrics.get('outcome','ok')
        if span is not None:
            try:
                level = {'error':'ERROR','review':'WARNING','no_match':'WARNING'}.get(row['Outcome'],'DEFAULT')
                span.update(metadata=metrics,level=level)
            except Exception:
                report['export_error'] = True
            finally:
                try:
                    span.end()
                except Exception:
                    report['export_error'] = True
        history = _history.get()
        if root and history is not None:
            history.append(report)
            del history[:-10]


def traced(name, kind='span'):
    """Decorate fixed operations without recording function arguments or return values."""
    def decorate(fn):
        def summarize(result, meta):
            if name == 'trip.plan':
                plan = result[0]
                meta.update(corrections=len(plan['repairs']),issues=len(plan['review_issues']),
                            outcome='passed' if plan['checked'] else 'review')
            elif name in ('travel.search','guide.retrieve'):
                meta.update(count=len(result),outcome='ok' if result else 'no_match')
            elif name == 'guide.ask':
                mode = result.get('mode')
                meta.update(citations=len(result.get('sources') or {}),
                            refined='refinement' in result,
                            outcome={'No match':'no_match','Search error':'error',
                                     'Clarification':'clarify'}.get(mode,'answered'))
            return result

        @wraps(fn)
        def sync(*args, **kwargs):
            with step(name,kind) as meta:
                return summarize(fn(*args,**kwargs),meta)

        @wraps(fn)
        async def asynchronous(*args, **kwargs):
            with step(name,kind) as meta:
                return summarize(await fn(*args,**kwargs),meta)
        return asynchronous if iscoroutinefunction(fn) else sync
    return decorate
