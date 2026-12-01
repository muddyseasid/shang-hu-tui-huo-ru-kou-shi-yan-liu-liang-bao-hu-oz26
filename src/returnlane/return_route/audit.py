from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def return_route_distribution(records):
    snapshot = {}
    experiment_samples = (item['experiment'] for item in records)
    snapshot['experiment'] = categories(experiment_samples)
    arm_samples = (item['arm'] for item in records)
    snapshot['arm'] = categories(arm_samples)
    route_samples = (item['route'] for item in records)
    snapshot['route'] = categories(route_samples)
    enabled_samples = (item['enabled'] for item in records)
    snapshot['enabled'] = toggles(enabled_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=return_route_distribution)
    impact["prior_warnings"] = return_route_warnings(previous)
    impact["current_warnings"] = return_route_warnings(proposed)
    return impact


def return_route_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['arm'] not in {'control','treatment'}:
            signals.append('unrecognized_return_arm')
        if any(token in entry['route'] for token in (' ', '/', '..')):
            signals.append('bad_route_segment')
        if not entry['enabled']:
            signals.append('route_for_inactive_arm')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def return_route_filters(record, query):
    if 'experiment' in query and record.get('experiment') != query['experiment']:
        return False
    if 'arm' in query and record.get('arm') != query['arm']:
        return False
    if 'route' in query and record.get('route') != query['route']:
        return False
    if 'enabled' in query and record.get('enabled') != query['enabled']:
        return False
    return True


def normalize_return_route_filters(options):
    filters = {}
    if 'experiment' in options:
        filters['experiment'] = Field('experiment', 'text', True).parse(options['experiment'])
    if 'arm' in options:
        filters['arm'] = Field('arm', 'text', True).parse(options['arm'])
    if 'route' in options:
        filters['route'] = Field('route', 'text', True).parse(options['route'])
    if 'enabled' in options:
        filters['enabled'] = Field('enabled', 'flag', True).parse(options['enabled'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'experiment',
        'arm',
        'route',
        'enabled',
    })
    query = normalize_return_route_filters(options)
    matching = [record for record in rows if live(record, at) and return_route_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
