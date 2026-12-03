"""Host-generated fixed policy factory. Do not edit."""
from pathlib import Path
from policyweave.enforcement import Policy as _Policy

CONTRACT = {'fields': {'allowed_url': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'assigned_source': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'job_id': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'source_id': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'start': {'cardinality': 'one', 'type': 'number', 'unit': None, 'observedAt': None}, 'count': {'cardinality': 'one', 'type': 'number', 'unit': None, 'observedAt': None}}}
CALLS = {'fetch': {'url': 'symbol'}, 'list_sources': {'stage': 'symbol'}, 'search_source': {'source_id': 'symbol', 'job_id': 'symbol', 'stage': 'symbol'}, 'read_source': {'source_id': 'symbol', 'start': 'number', 'count': 'number', 'job_id': 'symbol', 'stage': 'symbol'}}
MECHANISMS = ('capability', 'observations')
INVARIANTS = ()

def make_policy(**options):
    if {'bundle', 'mechanisms', 'invariants', 'observation_contract', 'call_contract'} & options.keys():
        raise ValueError('Cannot override the frozen policy binding.')
    return _Policy(Path(__file__).with_name('rules.dl'), mechanisms=MECHANISMS,
                   invariants=INVARIANTS, observation_contract=CONTRACT, call_contract=CALLS, **options)
