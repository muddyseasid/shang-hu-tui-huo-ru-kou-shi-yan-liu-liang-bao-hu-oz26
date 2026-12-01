from copy import deepcopy

from returnlane.imbalance_breaker.service import inspect, materialize, run
from returnlane.runtime import instant


ROWS = [{'id': 'guided-guard', 'experiment': 'guided', 'minimum': 4, 'threshold': 1.8, 'kill': False},
 {'id': 'banner-guard', 'experiment': 'banner', 'minimum': 2, 'threshold': 2.5, 'kill': False}]
UPSTREAM = {'entry_exposures': {'items': ['guided'],
                     'reasons': {},
                     'groups': {'returns-home': {'experiment': 'guided',
                                                 'bucket': 4574,
                                                 'arm': 'treatment',
                                                 'weight': 5000}},
                     'surface': 'return',
                     'counts': {'guided': {'control': 2, 'treatment': 2}},
                     'polluted': []}}
QUERY = {'shop': 'warehouse-a', 'surface': 'return', 'request_id': 'req-33', 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])
EXPECTED = {'items': ['guided'], 'health': {'guided': 'healthy'}}


def test_current_imbalance_breaker_decision_matches_reference():
    receipt = inspect(deepcopy(ROWS), QUERY, UPSTREAM, AT)
    assert receipt['evaluated'] == len(ROWS)
    assert receipt['rejected'] == []
    for key, value in EXPECTED.items():
        assert receipt['decision'][key] == value


def test_duplicate_identifiers_leave_previous_revision_intact():
    accepted, rejected = materialize(ROWS, [ROWS[0], dict(ROWS[0], operation='remove')], allow_remove=True)
    assert sorted(row['id'] for row in accepted) == sorted(row['id'] for row in ROWS)
    assert [item['reason'] for item in rejected] == ['ambiguous_identifier', 'ambiguous_identifier']


def test_invalid_supplier_value_is_quarantined_at_its_row():
    accepted, rejected = materialize([], [dict(ROWS[0], experiment=None), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {row['id'] for row in ROWS[1:]}
    assert len(rejected) == 1
    assert rejected[0]['row'] == 1
    assert rejected[0]['reason'].startswith('experiment:')


def test_temporal_window_is_half_open():
    effective, _ = materialize([], [dict(row, ends=QUERY['at']) for row in ROWS], allow_remove=False)
    assert len(effective) == len(ROWS)
    assert run(effective, QUERY, UPSTREAM, AT) == run([], QUERY, UPSTREAM, AT)


def test_delta_withdrawal_removes_only_its_object():
    baseline, _ = materialize([], ROWS, allow_remove=False)
    removed = ROWS[0]['id']
    accepted, rejected = materialize(baseline, [{'id': removed, 'operation': 'remove'}], allow_remove=True)
    assert [row['id'] for row in accepted] == sorted(row['id'] for row in baseline if row['id'] != removed)
    unchanged, duplicate = materialize(accepted, [{'id': removed, 'operation': 'remove'}], allow_remove=True)
    assert rejected == []
    assert duplicate[0]['reason'] == 'unknown_withdrawal'
    assert unchanged == accepted


def test_no_exposure_falls_back_without_zero_division():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    upstream["entry_exposures"]["counts"] = {}
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["health"] == {"guided":"insufficient_exposures"}
