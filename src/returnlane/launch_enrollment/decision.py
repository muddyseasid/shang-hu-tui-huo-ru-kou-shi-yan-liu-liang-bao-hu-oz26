from ..semantics import outcome


def enrollments(rows, identity):
    candidates = []
    for row in rows:
        if not row['enabled'] or row['surface'] != identity['surface'] or row['cohort'] != identity['cohort']:
            continue
        if not 0 < row['weight'] < 10000 or not row['layer'].strip():
            continue
        candidates.append(row)
    return sorted(candidates, key=lambda row: (-row['priority'], row['id']))


def evaluate(rows, request, upstream, at):
    owner = upstream['merchant_identity']
    queue = enrollments(rows, owner)
    reasons = dict(owner['reasons'])
    if not queue and owner.get('merchant'):
        reasons['enrollment'] = 'no_eligible_experiment'
    return outcome([record['id'] for record in queue], reasons=reasons,
                   candidates=queue, merchant=owner.get('merchant'), request_id=owner['request_id'],
                   surface=owner['surface'])
