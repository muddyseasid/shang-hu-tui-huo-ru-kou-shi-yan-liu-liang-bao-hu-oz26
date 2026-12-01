from math import sqrt

from ..semantics import outcome


def health(rule, assignment, counts, polluted):
    if rule is None or rule['kill'] or rule['threshold'] <= 0:
        return 'administratively_paused', None
    n = sum(counts.values())
    if n < max(1, rule['minimum']):
        return 'insufficient_exposures', None
    p = assignment['weight'] / 10000
    z = abs(counts.get('treatment', 0)-n*p) / sqrt(n*p*(1-p))
    if polluted:
        return 'polluted_exposures', round(z, 3)
    return ('traffic_imbalance' if z > rule['threshold'] else 'healthy'), round(z, 3)


def evaluate(rows, request, upstream, at):
    exposure = upstream['entry_exposures']
    rules = {record['experiment']: record for record in rows}
    ready, figures, state = [], {}, {}
    for context in exposure['groups'].values():
        key = context['experiment']
        verdict, signal = health(rules.get(key), context, exposure['counts'].get(key, {}), exposure['polluted'])
        if verdict == 'healthy':
            ready.append(key)
        state[key], figures[key] = verdict, signal
    return outcome(ready, reasons=exposure['reasons'], health=state, imbalance=figures,
                   groups=exposure['groups'], surface=exposure['surface'])
