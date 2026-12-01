from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def mutex_buckets_distribution(records):
    snapshot = {}
    layer_samples = (item['layer'] for item in records)
    snapshot['layer'] = categories(layer_samples)
    active_samples = (item['active'] for item in records)
    snapshot['active'] = toggles(active_samples)
    salt_prefix_samples = (item['salt_prefix'] for item in records)
    snapshot['salt_prefix'] = categories(salt_prefix_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=mutex_buckets_distribution)
    impact["prior_warnings"] = mutex_buckets_warnings(previous)
    impact["current_warnings"] = mutex_buckets_warnings(proposed)
    return impact


def mutex_buckets_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['salt_prefix'] == '*':
            signals.append('empty_layer_salt_namespace')
        if any(character.isspace() for character in entry['layer']):
            signals.append('layer_name_has_whitespace')
        if entry['layer'] == entry['salt_prefix']:
            signals.append('same_named_layer_with_salt')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def mutex_buckets_filters(record, query):
    if 'layer' in query and record.get('layer') != query['layer']:
        return False
    if 'active' in query and record.get('active') != query['active']:
        return False
    if 'salt_prefix' in query and record.get('salt_prefix') != query['salt_prefix']:
        return False
    return True


def normalize_mutex_buckets_filters(options):
    filters = {}
    if 'layer' in options:
        filters['layer'] = Field('layer', 'text', True).parse(options['layer'])
    if 'active' in options:
        filters['active'] = Field('active', 'flag', True).parse(options['active'])
    if 'salt_prefix' in options:
        filters['salt_prefix'] = Field('salt_prefix', 'text', True).parse(options['salt_prefix'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'layer',
        'active',
        'salt_prefix',
    })
    query = normalize_mutex_buckets_filters(options)
    matching = [record for record in rows if live(record, at) and mutex_buckets_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
