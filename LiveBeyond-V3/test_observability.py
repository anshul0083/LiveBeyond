"""Use the installed Langfuse SDK and a memory-only exporter. No remote calls."""
import asyncio
from unittest.mock import patch
from langfuse import Langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
import observability as obs
from test_critic import TRIP
import planner
import live_search
import travel_rag

sink=InMemorySpanExporter()
client=Langfuse(public_key='pk-lf-offline',secret_key='sk-lf-offline',
                tracer_provider=TracerProvider(),span_exporter=sink)
history=[]
obs.configure(history,{'LANGFUSE_ENABLED':False})
secret='private-example-only'
with patch.object(obs,'_client',client):
    plan,trace=planner.build(TRIP)
    assert len(history)==1 and len(history[0]['steps'])==8,history
    with patch.object(live_search,'request',return_value={'search_parameters':{'currency':'CAD'}}):
        assert not asyncio.run(live_search.search(plan,'Hotels',secret,30,secret))
    travel_rag.ask('Moraine Lake','opening hours today '+secret,refine=False,include_pdf=False)
    with patch.object(planner,'itinerary',side_effect=ValueError(secret)):
        try:
            planner.build(TRIP)
        except ValueError as exc:
            assert str(exc)==secret
        else:
            raise AssertionError('Expected validation failure')
    client.flush()
spans=sink.get_finished_spans()
assert len(history)==4,history
assert len(set(span.context.trace_id for span in spans))==4
assert sum(span.parent is None for span in spans)==4
assert {'critic','guide.ask','guide.retrieve','guide.respond','hotel_search','quote_check'} <= {s.name for s in spans}
assert history[-1]['steps'][0]['Outcome']=='error'
assert history[1]['steps'][0]['Outcome']=='no_match'
for word in [secret,'PHX','Moraine Lake','632.00','Vegetarian']:
    assert word not in str(history)
    assert all(word not in str((s.attributes,s.events,s.status.description)) for s in spans)
with patch.object(obs,'_client') as broken:
    broken.start_observation.side_effect=RuntimeError(secret)
    assert planner.build(TRIP)[0]['checked']
    assert history[-1]['export_error']
print(len(spans),'observations across four offline Langfuse traces. Privacy and fallback checks passed.')
