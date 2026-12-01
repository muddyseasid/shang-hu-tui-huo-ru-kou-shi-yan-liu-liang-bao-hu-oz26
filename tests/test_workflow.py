import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from returnlane.runtime import Conflict, digest
from returnlane.workflow import CHANNELS, demonstration, fixture, open_store


def test_publication_propagates_and_rollback_recovers_after_reopen(tmp_path):
    data = fixture()
    database = tmp_path / 'service.sqlite'
    store = open_store(database)
    case = data['change']
    before = store.decide(data['request'])
    channel = case['channel']
    store.publish(channel, case['publication'])
    restarted = open_store(database)
    after = restarted.decide(dict(data['request'], at=case['after']))
    assert before['result'] != after['result']
    assert restarted.decide(data['request'])['result'] == before['result']
    starting = next(index for index, row in enumerate(before['trace']) if row['channel'] == channel)
    affected = list(zip(before['trace'][starting:], after['trace'][starting:]))
    assert len(affected) >= 3
    assert all(a['fingerprint'] != b['fingerprint'] for a, b in affected)
    for stage in after['trace']:
        module = CHANNELS[stage['channel']]
        for name in module.UPSTREAM:
            upstream_step = next(step for step in after['trace'] if step['channel'] == name)
            assert stage['depends_on'][name] == upstream_step['fingerprint']
    restarted.rollback(channel, case['rollback'])
    last = open_store(database).decide(dict(data['request'], at=case['restored']))
    assert last['result'] == before['result']
    assert open_store(database).receipt(before['receipt']) == before
    assert last['trace'][starting]['activation'] != before['trace'][starting]['activation']


def test_replayed_publication_is_idempotent_and_regression_is_refused(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    case = fixture()['change']
    channel = case['channel']
    envelope = case['publication']
    original = store.publish(channel, envelope)
    repeated = store.publish(channel, envelope)
    assert repeated == original
    with pytest.raises(Conflict):
        store.publish(channel, dict(envelope, revision='another-revision'))
    assert [row['revision'] for row in store.history(channel)] == [envelope['revision'], 'baseline']


def test_unreviewed_partial_revision_is_atomic(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    case = fixture()['change']
    channel = case['channel']
    original = store.history(channel)
    envelope = dict(case['publication'], rows=[{}, *case['publication']['rows']], accept_partial=False)
    with pytest.raises(ValueError, match='rejected rows'):
        store.publish(channel, envelope)
    assert store.history(channel) == original


def test_demo_reports_actual_quarantine_and_changed_decision():
    report = demonstration()
    assert report['baseline']['result'] == report['restored']['result']
    assert report['baseline']['result'] != report['changed']['result']
    assert len(report['degraded']['quarantined']) >= 3
    assert report['degraded']['result'] != report['baseline']['result']
    assert digest(report['baseline']['result']) == digest(report['restored']['result'])


def test_cli_round_trip_persists_business_receipt(tmp_path):
    prefix = [sys.executable, '-m', 'returnlane.cli', '--db', str(tmp_path / 'state.db'), '--brief']
    environment = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
    served = subprocess.run([*prefix, 'route-entry'], check=True, text=True, capture_output=True, env=environment)
    output = json.loads(served.stdout)
    assert output['status'] == 'served'
    assert [step['channel'] for step in output['trace']] == list(CHANNELS)
    response = subprocess.run([*prefix, 'receipt', output['receipt']], check=True, text=True, capture_output=True, env=environment)
    assert json.loads(response.stdout) == output


def test_publication_review_reports_the_change_without_moving_the_head(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    case = fixture()['change']
    channel = case['channel']
    original = store.history(channel)
    plan = store.review(channel, case['publication'])
    assert plan['publishable']
    assert plan['impact']['inserted'] or plan['impact']['updated'] or plan['impact']['withdrawn']
    assert plan['impact']['old_profile'] != plan['impact']['new_profile']
    assert store.history(channel) == original
    malformed = store.review(channel, dict(case['publication'], rows=[{}]))
    assert malformed['publishable'] is False
    assert malformed['rejected'] == [{'row': 1, 'id': None, 'reason': 'missing_identifier'}]


def test_browse_pages_only_the_current_published_records(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()
    channel = data['change']['channel']
    when = data['request']['at']
    full = store.browse(channel, {'at': when})
    first = store.browse(channel, {'at': when, 'limit': 1})
    assert first['version'] == 'baseline'
    assert first['next_after_id'] == first['records'][0]['id']
    rest = store.browse(channel, {'at': when, 'after_id': first['next_after_id']})
    assert first['records'] + rest['records'] == full['records']
    store.publish(channel, data['change']['publication'])
    assert store.browse(channel, {'at': when}) == full
    assert store.browse(channel, {'at': data['change']['after']})['version'] != full['version']
    with pytest.raises(ValueError, match='unrecognized filters'):
        store.browse(channel, {'at': when, 'unknown_column': 1})


def test_concurrent_writers_publish_only_one_head(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()['change']
    barrier = Barrier(2)

    def publish(revision):
        barrier.wait(timeout=5)
        try:
            return store.publish(data['channel'], dict(data['publication'], revision=revision))['revision']
        except Conflict:
            return 'conflict'

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(publish, ('candidate-a', 'candidate-b')))
    assert results.count('conflict') == 1
    assert len(store.history(data['channel'])) == 2


def test_health_rule_trigger_returns_next_entry_to_stable_and_keeps_receipt(tmp_path):
    store = open_store(tmp_path / 'health.sqlite')
    data = fixture()
    baseline = store.decide(data['request'])
    assert baseline['result']['entry'] == 'assisted-return'
    assert baseline['result']['health'] == {'guided': 'healthy'}
    assert baseline['result']['health_evidence']['guided']
    fingerprint = digest(baseline)

    envelope = {
        'revision': 'guided-kill-published', 'effective': '2026-12-01T09:00:00Z',
        'expected': 'baseline', 'mode': 'delta',
        'rows': [{
            'id': 'guided-health-hq', 'experiment': 'guided', 'scope': 'headquarters',
            'policy': 'strict', 'updated': '2026-12-01T08:30:00Z',
            'minimum': 4, 'threshold': 1.8, 'kill': True,
        }],
    }
    store.publish('health_rules', envelope)
    restarted = open_store(tmp_path / 'health.sqlite')
    later = restarted.decide(dict(data['request'], at='2026-12-01T09:00:00Z'))
    assert later['result']['entry'] == 'standard-return'
    assert later['result']['experiment'] is None
    assert later['result']['health'] == {'guided': 'administratively_paused'}
    # 换规则不能改写已签发入口，回执按标识原样可查。
    assert digest(restarted.receipt(baseline['receipt'])) == fingerprint
    # 发布前的观察时刻仍得到与基线一致的裁决。
    assert restarted.decide(data['request'])['result'] == baseline['result']


def test_health_rule_rollback_restores_the_experimental_entry(tmp_path):
    store = open_store(tmp_path / 'rollback.sqlite')
    data = fixture()
    envelope = {
        'revision': 'guided-kill-published', 'effective': '2026-12-01T08:20:00Z',
        'expected': 'baseline', 'mode': 'delta',
        'rows': [{
            'id': 'guided-health-hq', 'experiment': 'guided', 'scope': 'headquarters',
            'policy': 'strict', 'updated': '2026-12-01T08:10:00Z',
            'minimum': 4, 'threshold': 1.8, 'kill': True,
        }],
    }
    store.publish('health_rules', envelope)
    blocked = store.decide(dict(data['request'], at='2026-12-01T08:20:00Z'))
    assert blocked['result']['entry'] == 'standard-return'
    store.rollback('health_rules', {
        'revision': 'baseline', 'expected': 'guided-kill-published',
        'effective': '2026-12-01T08:40:00Z',
    })
    restored = open_store(tmp_path / 'rollback.sqlite').decide(
        dict(data['request'], at='2026-12-01T08:40:00Z'))
    assert restored['result']['entry'] == 'assisted-return'
    assert restored['result']['health'] == {'guided': 'healthy'}


def test_repeated_decisions_keep_the_same_verdict_and_keep_receipts(tmp_path):
    store = open_store(tmp_path / 'idempotent.sqlite')
    data = fixture()
    first = store.decide(data['request'])
    second = store.decide(data['request'])
    # 业务裁决与逐阶段指纹完全一致，仅回执标识不同。
    assert first['result'] == second['result']
    assert first['trace'] == second['trace']
    assert first['receipt'] != second['receipt']
    # 两份回执都持久化且可按标识回查，互不覆盖。
    assert store.receipt(first['receipt']) == first
    assert store.receipt(second['receipt']) == second
