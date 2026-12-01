from collections.abc import Mapping
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .runtime import Registry
from .merchant_identity import service as merchant_identity
from .launch_enrollment import service as launch_enrollment
from .mutex_buckets import service as mutex_buckets
from .entry_exposures import service as entry_exposures
from .imbalance_breaker import service as imbalance_breaker
from .health_rules import service as health_rules
from .return_route import service as return_route

TITLE = '商户退货入口实验流量保护'
CHANNELS = {
    'merchant_identity': merchant_identity,
    'launch_enrollment': launch_enrollment,
    'mutex_buckets': mutex_buckets,
    'entry_exposures': entry_exposures,
    'imbalance_breaker': imbalance_breaker,
    'health_rules': health_rules,
    'return_route': return_route,
}
SAMPLE = Path(__file__).resolve().parents[2] / 'sample_data' / 'operations.json'


def fixture():
    source = Path(os.environ.get('SERVICE_FIXTURE', SAMPLE))
    return json.loads(source.read_text(encoding='utf-8'))


def open_store(path=None):
    target = path or os.environ.get('SERVICE_DB', 'var/state.sqlite3')
    store = Registry(target, CHANNELS)
    store.provision(fixture())
    return store


def summarize(result):
    if result['status'] != 'served':
        return result
    return {'receipt': result.get('receipt'), 'result': result['result'],
            'versions': {stage['channel']: stage['revision'] for stage in result['trace']},
            'quarantined': {stage['channel']: stage['quarantined'] for stage in result['trace'] if stage['quarantined']}}


def demonstration():
    sample = fixture()
    with TemporaryDirectory(prefix='service-demo-') as directory:
        database = Path(directory) / 'decisions.sqlite'
        store = open_store(database)
        change = sample['change']
        channel = change['channel']
        baseline = store.decide(sample['request'])
        update = store.publish(channel, change['publication'])
        changed = open_store(database).decide(dict(sample['request'], at=change['after']))
        reversal = store.rollback(channel, change['rollback'])
        restored = open_store(database).decide(dict(sample['request'], at=change['restored']))
        dirty_request = sample['degraded']
        if not isinstance(dirty_request, Mapping):
            raise ValueError('degraded fixture must be a request object')
        degraded = store.decide(dirty_request)
        return {'service': TITLE, 'baseline': summarize(baseline), 'publication': update,
                'changed': summarize(changed), 'rollback': reversal,
                'restored': summarize(restored), 'degraded': summarize(degraded)}
