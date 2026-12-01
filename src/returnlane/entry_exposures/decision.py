from collections import Counter, defaultdict

from .contracts import seconds_until
from ..semantics import outcome


def aggregate(rows, eligible, now):
    groups = defaultdict(set)
    for receipt in rows:
        age = seconds_until(now, receipt['observed'])
        if (receipt['experiment'] not in eligible or not receipt['shown'] or not 0 <= age < 3600
                or receipt['group'] not in {'control', 'treatment'}):
            continue
        key = (receipt['experiment'], receipt['exposure'])
        groups[key].add(receipt['group'])
    buckets, clashes = defaultdict(Counter), []
    for (test, exposure), arms in groups.items():
        if len(arms) != 1:
            clashes.append(exposure)
            continue
        buckets[test][next(iter(arms))] += 1
    return {key: dict(counter) for key, counter in buckets.items()}, sorted(clashes)


def evaluate(rows, request, upstream, at):
    buckets = upstream['mutex_buckets']
    counts, polluted = aggregate(rows, set(buckets['items']), at)
    return outcome(buckets['items'], reasons=buckets['reasons'], groups=buckets['groups'],
                   surface=buckets['surface'], counts=counts, polluted=polluted)
