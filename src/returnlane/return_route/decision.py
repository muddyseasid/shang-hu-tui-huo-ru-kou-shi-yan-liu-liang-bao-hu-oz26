from ..semantics import outcome


def active_entries(rows):
    blocked = {(row['experiment'], row['arm']) for row in rows if not row['enabled']}
    enabled = {}
    for route in rows:
        group = (route['experiment'], route['arm'])
        if group in blocked:
            continue
        existing = enabled.get(group)
        if existing is not None and existing != route['route']:
            blocked.add(group)
            del enabled[group]
        else:
            enabled[group] = route['route']
    return enabled


def evaluate(rows, request, upstream, at):
    guard = upstream['health_rules']
    paths = active_entries(rows)
    reasons = dict(guard['reasons'])
    for group in guard['groups'].values():
        experiment, arm = group['experiment'], group['arm']
        chosen = paths.get((experiment, arm))
        if experiment in guard['items'] and chosen:
            return outcome([chosen], reasons=reasons, experiment=experiment, arm=arm,
                           entry=chosen, health=guard['health'],
                           health_evidence=guard['evidence'], adopted_rule=guard['adopted'])
        reasons[experiment] = guard['health'][experiment] if experiment not in guard['items'] else 'route_unpublished'
    return outcome(['standard-return'], reasons=reasons, experiment=None, entry='standard-return',
                   health=guard['health'], health_evidence=guard['evidence'],
                   adopted_rule=guard['adopted'])
