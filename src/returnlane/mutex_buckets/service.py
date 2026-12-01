from collections import Counter

from .audit import browse, review
from .contracts import key_of, live, normalize_record
from .decision import evaluate

UPSTREAM = ('launch_enrollment',)


def materialize(baseline, rows, *, allow_remove):
    records = {row['id']: row for row in baseline}
    keys = []
    for row in rows:
        try:
            keys.append(key_of(row))
        except ValueError:
            keys.append(None)
    occurrences = Counter(key for key in keys if key is not None)
    rejected = []
    for offset, (key, row) in enumerate(zip(keys, rows), 1):
        try:
            if key is None:
                key_of(row)
            if occurrences[key] > 1:
                raise ValueError('ambiguous_identifier')
            operation = row.get('operation', 'upsert')
            if operation == 'remove':
                if not allow_remove or key not in records:
                    raise ValueError('unknown_withdrawal')
                del records[key]
            elif operation == 'upsert':
                records[key] = normalize_record(row)
            else:
                raise ValueError('unrecognized_operation')
        except ValueError as exc:
            rejected.append({'row': offset, 'id': key, 'reason': str(exc)})
    accepted = [records[key] for key in sorted(records)]
    return accepted, rejected


def run(rows, request, context, at):
    dependencies = {name: context[name] for name in UPSTREAM}
    effective = [row for row in rows if live(row, at)]
    return evaluate(effective, request, dependencies, at)


def inspect(rows, request, upstream, at):
    accepted, rejected = materialize([], rows, allow_remove=False)
    known = {key: upstream[key] for key in UPSTREAM}
    decision = run(accepted, request, known, at)
    return {'evaluated': len(accepted), 'rejected': rejected, 'decision': decision}
