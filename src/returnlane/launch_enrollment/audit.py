from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def launch_enrollment_distribution(records):
    snapshot = {}
    surface_samples = (item['surface'] for item in records)
    snapshot['surface'] = categories(surface_samples)
    cohort_samples = (item['cohort'] for item in records)
    snapshot['cohort'] = categories(cohort_samples)
    layer_samples = (item['layer'] for item in records)
    snapshot['layer'] = categories(layer_samples)
    priority_samples = (item['priority'] for item in records)
    snapshot['priority'] = magnitudes(priority_samples)
    weight_samples = (item['weight'] for item in records)
    snapshot['weight'] = magnitudes(weight_samples)
    salt_samples = (item['salt'] for item in records)
    snapshot['salt'] = categories(salt_samples)
    enabled_samples = (item['enabled'] for item in records)
    snapshot['enabled'] = toggles(enabled_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=launch_enrollment_distribution)
    impact["prior_warnings"] = launch_enrollment_warnings(previous)
    impact["current_warnings"] = launch_enrollment_warnings(proposed)
    return impact


def launch_enrollment_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['enabled'] and not 0 < entry['weight'] < 10000:
            signals.append('active_experiment_has_degenerate_weight')
        if entry['priority'] < 0:
            signals.append('negative_launch_priority')
        if len(entry['salt']) < 4:
            signals.append('salt_is_less_than_four_characters')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def launch_enrollment_filters(record, query):
    if 'surface' in query and record.get('surface') != query['surface']:
        return False
    if 'cohort' in query and record.get('cohort') != query['cohort']:
        return False
    if 'layer' in query and record.get('layer') != query['layer']:
        return False
    if 'priority_minimum' in query:
        threshold = query['priority_minimum']
        if 'priority' not in record or record['priority'] < threshold:
            return False
    if 'priority_maximum' in query:
        threshold = query['priority_maximum']
        if 'priority' not in record or record['priority'] > threshold:
            return False
    if 'weight_minimum' in query:
        threshold = query['weight_minimum']
        if 'weight' not in record or record['weight'] < threshold:
            return False
    if 'weight_maximum' in query:
        threshold = query['weight_maximum']
        if 'weight' not in record or record['weight'] > threshold:
            return False
    if 'salt' in query and record.get('salt') != query['salt']:
        return False
    if 'enabled' in query and record.get('enabled') != query['enabled']:
        return False
    return True


def normalize_launch_enrollment_filters(options):
    filters = {}
    if 'surface' in options:
        filters['surface'] = Field('surface', 'text', True).parse(options['surface'])
    if 'cohort' in options:
        filters['cohort'] = Field('cohort', 'text', True).parse(options['cohort'])
    if 'layer' in options:
        filters['layer'] = Field('layer', 'text', True).parse(options['layer'])
    if 'priority_minimum' in options:
        filters['priority_minimum'] = Field('priority_minimum', 'integer', True).parse(options['priority_minimum'])
    if 'priority_maximum' in options:
        filters['priority_maximum'] = Field('priority_maximum', 'integer', True).parse(options['priority_maximum'])
    if 'priority_minimum' in filters and 'priority_maximum' in filters:
        if filters['priority_minimum'] > filters['priority_maximum']:
            raise ValueError('priority:invalid_range')
    if 'weight_minimum' in options:
        filters['weight_minimum'] = Field('weight_minimum', 'integer', True).parse(options['weight_minimum'])
    if 'weight_maximum' in options:
        filters['weight_maximum'] = Field('weight_maximum', 'integer', True).parse(options['weight_maximum'])
    if 'weight_minimum' in filters and 'weight_maximum' in filters:
        if filters['weight_minimum'] > filters['weight_maximum']:
            raise ValueError('weight:invalid_range')
    if 'salt' in options:
        filters['salt'] = Field('salt', 'text', True).parse(options['salt'])
    if 'enabled' in options:
        filters['enabled'] = Field('enabled', 'flag', True).parse(options['enabled'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'surface',
        'cohort',
        'layer',
        'priority_minimum',
        'priority_maximum',
        'weight_minimum',
        'weight_maximum',
        'salt',
        'enabled',
    })
    query = normalize_launch_enrollment_filters(options)
    matching = [record for record in rows if live(record, at) and launch_enrollment_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
