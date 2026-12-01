from copy import deepcopy

from returnlane.health_rules.service import inspect, materialize, run
from returnlane.runtime import instant

ROWS = [
    {'id': 'guided-health-hq', 'experiment': 'guided', 'scope': 'headquarters', 'policy': 'strict',
     'updated': '2026-11-30T00:00:00Z', 'minimum': 4, 'threshold': 1.8, 'kill': False},
    {'id': 'guided-health-store', 'experiment': 'guided', 'scope': 'store', 'policy': 'strict',
     'updated': '2026-11-28T00:00:00Z', 'minimum': 4, 'threshold': 1.8, 'kill': False},
]
GROUPS = {'returns-home': {'experiment': 'guided', 'bucket': 4574, 'arm': 'treatment', 'weight': 5000}}
BALANCED = {'guided': {'control': 2, 'treatment': 2}}
IMBALANCED = {'guided': {'control': 1, 'treatment': 9}}
QUERY = {'shop': 'warehouse-a', 'surface': 'return', 'request_id': 'req-33', 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])


def upstream(counts, polluted=()):
    return {'entry_exposures': {'items': ['guided'], 'reasons': {}, 'groups': GROUPS,
                                'surface': 'return', 'counts': counts, 'polluted': list(polluted)}}


def latest_rows(hq_updated, store_updated, *, hq_threshold=3.0, store_threshold=0.2):
    return [
        dict(ROWS[0], policy='latest', updated=hq_updated, threshold=hq_threshold),
        dict(ROWS[1], policy='latest', updated=store_updated, threshold=store_threshold),
    ]


def test_strict_pair_healthy_serves_the_experiment():
    receipt = inspect(deepcopy(ROWS), QUERY, upstream(BALANCED), AT)
    assert receipt['rejected'] == []
    decision = receipt['decision']
    assert decision['items'] == ['guided']
    assert decision['health'] == {'guided': 'healthy'}
    assert decision['adopted'] == {}
    assert {item['id'] for item in decision['evidence']['guided']} == {
        'guided-health-hq', 'guided-health-store'}


def test_strict_falls_back_when_any_rule_triggers_and_keeps_the_trigger():
    rows = [dict(ROWS[0], threshold=3.0), dict(ROWS[1], threshold=0.2)]
    decision = inspect(rows, QUERY, upstream(IMBALANCED), AT)['decision']
    assert decision['items'] == []
    assert decision['health'] == {'guided': 'traffic_imbalance'}
    assert decision['reasons']['guided'] == 'traffic_imbalance'
    assert decision['adopted'] == {'guided': 'guided-health-store'}
    store_basis = next(item for item in decision['evidence']['guided'] if item['id'] == 'guided-health-store')
    assert store_basis['adopted'] is True and store_basis['verdict'] == 'traffic_imbalance'
    hq_basis = next(item for item in decision['evidence']['guided'] if item['id'] == 'guided-health-hq')
    assert hq_basis['adopted'] is False and hq_basis['verdict'] == 'healthy'


def test_latest_uses_only_the_newest_rule_and_ignores_stale_trigger():
    rows = latest_rows('2026-12-01T00:00:00Z', '2026-11-01T00:00:00Z')
    decision = inspect(rows, QUERY, upstream(IMBALANCED), AT)['decision']
    assert decision['health'] == {'guided': 'healthy'}
    assert decision['adopted'] == {'guided': 'guided-health-hq'}
    assert decision['items'] == ['guided']


def test_latest_falls_back_when_the_newest_rule_triggers():
    rows = latest_rows('2026-11-01T00:00:00Z', '2026-12-01T00:00:00Z')
    decision = inspect(rows, QUERY, upstream(IMBALANCED), AT)['decision']
    assert decision['health'] == {'guided': 'traffic_imbalance'}
    assert decision['adopted'] == {'guided': 'guided-health-store'}
    assert decision['items'] == []


def test_latest_tie_prefers_headquarters():
    rows = latest_rows('2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
    decision = inspect(rows, QUERY, upstream(IMBALANCED), AT)['decision']
    assert decision['adopted'] == {'guided': 'guided-health-hq'}
    assert decision['health'] == {'guided': 'healthy'}


def test_missing_rule_conservatively_falls_back():
    decision = inspect([], QUERY, upstream(BALANCED), AT)['decision']
    assert decision['health'] == {'guided': 'rule_missing'}
    assert decision['items'] == []
    assert decision['reasons']['guided'] == 'rule_missing'


def test_duplicate_scope_is_rejected_conservatively():
    rows = [ROWS[0], dict(ROWS[0], id='guided-health-hq-2', updated='2026-11-29T00:00:00Z'), ROWS[1]]
    decision = inspect(rows, QUERY, upstream(BALANCED), AT)['decision']
    assert decision['health'] == {'guided': 'duplicate_scope_rule'}
    assert decision['items'] == []
    assert decision['adopted'] == {}


def test_policy_conflict_between_the_pair_falls_back():
    rows = [ROWS[0], dict(ROWS[1], policy='latest')]
    decision = inspect(rows, QUERY, upstream(BALANCED), AT)['decision']
    assert decision['health'] == {'guided': 'policy_conflict'}
    assert decision['items'] == []


def test_kill_switch_and_pollution_force_fallback():
    killed = inspect([dict(ROWS[0], kill=True), ROWS[1]], QUERY, upstream(BALANCED), AT)['decision']
    assert killed['health'] == {'guided': 'administratively_paused'}
    assert killed['adopted'] == {'guided': 'guided-health-hq'}
    polluted = inspect(deepcopy(ROWS), QUERY, upstream(BALANCED, polluted=['x1']), AT)['decision']
    assert polluted['health'] == {'guided': 'polluted_exposures'}
    assert polluted['items'] == []


def test_evidence_records_the_full_rule_basis_and_one_adopted_flag():
    rows = latest_rows('2026-12-01T00:00:00Z', '2026-11-01T00:00:00Z')
    basis = inspect(rows, QUERY, upstream(IMBALANCED), AT)['decision']['evidence']['guided']
    required = {'id', 'scope', 'policy', 'updated', 'verdict', 'signal', 'minimum', 'threshold', 'kill', 'adopted'}
    assert all(required <= set(item) for item in basis)
    assert [item['adopted'] for item in basis].count(True) == 1


def test_repeated_decisions_are_deterministic():
    rows = latest_rows('2026-12-01T00:00:00Z', '2026-11-01T00:00:00Z')
    first = inspect(rows, QUERY, upstream(IMBALANCED), AT)['decision']
    second = inspect(deepcopy(rows), QUERY, upstream(IMBALANCED), AT)['decision']
    assert first == second


def test_duplicate_identifiers_leave_previous_revision_intact():
    accepted, rejected = materialize(ROWS, [ROWS[0], dict(ROWS[0], operation='remove')], allow_remove=True)
    assert sorted(row['id'] for row in accepted) == sorted(row['id'] for row in ROWS)
    assert [item['reason'] for item in rejected] == ['ambiguous_identifier', 'ambiguous_identifier']


def test_invalid_scope_and_policy_are_quarantined():
    accepted, rejected = materialize([], [dict(ROWS[0], scope='regional'), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {ROWS[1]['id']}
    assert rejected[0]['reason'] == 'scope:allowed_value'
    accepted, rejected = materialize([], [dict(ROWS[0], policy='relaxed'), *ROWS[1:]], allow_remove=False)
    assert rejected[0]['reason'] == 'policy:allowed_value'


def test_temporal_window_is_half_open():
    effective, _ = materialize([], [dict(row, ends=QUERY['at']) for row in ROWS], allow_remove=False)
    assert len(effective) == len(ROWS)
    assert run(effective, QUERY, upstream(BALANCED), AT) == run([], QUERY, upstream(BALANCED), AT)


def test_delta_withdrawal_removes_only_its_object():
    baseline, _ = materialize([], ROWS, allow_remove=False)
    removed = ROWS[0]['id']
    accepted, rejected = materialize(baseline, [{'id': removed, 'operation': 'remove'}], allow_remove=True)
    assert [row['id'] for row in accepted] == sorted(row['id'] for row in baseline if row['id'] != removed)
    unchanged, duplicate = materialize(accepted, [{'id': removed, 'operation': 'remove'}], allow_remove=True)
    assert rejected == []
    assert duplicate[0]['reason'] == 'unknown_withdrawal'
    assert unchanged == accepted
