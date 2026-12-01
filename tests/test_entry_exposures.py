from copy import deepcopy

from returnlane.entry_exposures.service import inspect, materialize, run
from returnlane.runtime import instant


ROWS = [{'id': 'receipt-1',
  'exposure': 'x1',
  'experiment': 'guided',
  'group': 'control',
  'observed': '2026-12-01T07:50:00Z',
  'shown': True},
 {'id': 'receipt-2',
  'exposure': 'x2',
  'experiment': 'guided',
  'group': 'treatment',
  'observed': '2026-12-01T07:50:00Z',
  'shown': True},
 {'id': 'receipt-3',
  'exposure': 'x3',
  'experiment': 'guided',
  'group': 'control',
  'observed': '2026-12-01T07:50:00Z',
  'shown': True},
 {'id': 'receipt-4',
  'exposure': 'x4',
  'experiment': 'guided',
  'group': 'treatment',
  'observed': '2026-12-01T07:50:00Z',
  'shown': True}]
UPSTREAM = {'mutex_buckets': {'items': ['guided'],
                   'reasons': {},
                   'groups': {'returns-home': {'experiment': 'guided',
                                               'bucket': 4574,
                                               'arm': 'treatment',
                                               'weight': 5000}},
                   'layer_conflicts': ['banner'],
                   'surface': 'return'}}
QUERY = {'shop': 'warehouse-a', 'surface': 'return', 'request_id': 'req-33', 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])
EXPECTED = {'counts': {'guided': {'control': 2, 'treatment': 2}}}


def test_current_entry_exposures_decision_matches_reference():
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
    accepted, rejected = materialize([], [dict(ROWS[0], exposure=None), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {row['id'] for row in ROWS[1:]}
    assert len(rejected) == 1
    assert rejected[0]['row'] == 1
    assert rejected[0]['reason'].startswith('exposure:')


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


def test_cross_arm_duplicate_is_removed_from_both_counts():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    rows.append(dict(rows[0], id="duplicate-event", group="treatment"))
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["counts"]["guided"] == {"control":1,"treatment":2}
    assert decision["polluted"] == ["x1"]
