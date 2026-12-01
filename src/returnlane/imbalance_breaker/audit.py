from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def imbalance_breaker_distribution(records):
    snapshot = {}
    experiment_samples = (item['experiment'] for item in records)
    snapshot['experiment'] = categories(experiment_samples)
    minimum_samples = (item['minimum'] for item in records)
    snapshot['minimum'] = magnitudes(minimum_samples)
    threshold_samples = (item['threshold'] for item in records)
    snapshot['threshold'] = magnitudes(threshold_samples)
    kill_samples = (item['kill'] for item in records)
    snapshot['kill'] = toggles(kill_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=imbalance_breaker_distribution)
    impact["prior_warnings"] = imbalance_breaker_warnings(previous)
    impact["current_warnings"] = imbalance_breaker_warnings(proposed)
    return impact


def imbalance_breaker_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['minimum'] <= 0:
            signals.append('srm_input_requires_positive_sample')
        if not 0.5 <= entry['threshold'] <= 10:
            signals.append('too_sensitive_breaker')
        if entry['experiment'] == '*':
            signals.append('all_experiments_guarded_by_one_rule')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def imbalance_breaker_filters(record, query):
    if 'experiment' in query and record.get('experiment') != query['experiment']:
        return False
    if 'minimum_minimum' in query:
        threshold = query['minimum_minimum']
        if 'minimum' not in record or record['minimum'] < threshold:
            return False
    if 'minimum_maximum' in query:
        threshold = query['minimum_maximum']
        if 'minimum' not in record or record['minimum'] > threshold:
            return False
    if 'threshold_minimum' in query:
        threshold = query['threshold_minimum']
        if 'threshold' not in record or record['threshold'] < threshold:
            return False
    if 'threshold_maximum' in query:
        threshold = query['threshold_maximum']
        if 'threshold' not in record or record['threshold'] > threshold:
            return False
    if 'kill' in query and record.get('kill') != query['kill']:
        return False
    return True


def normalize_imbalance_breaker_filters(options):
    filters = {}
    if 'experiment' in options:
        filters['experiment'] = Field('experiment', 'text', True).parse(options['experiment'])
    if 'minimum_minimum' in options:
        filters['minimum_minimum'] = Field('minimum_minimum', 'integer', True).parse(options['minimum_minimum'])
    if 'minimum_maximum' in options:
        filters['minimum_maximum'] = Field('minimum_maximum', 'integer', True).parse(options['minimum_maximum'])
    if 'minimum_minimum' in filters and 'minimum_maximum' in filters:
        if filters['minimum_minimum'] > filters['minimum_maximum']:
            raise ValueError('minimum:invalid_range')
    if 'threshold_minimum' in options:
        filters['threshold_minimum'] = Field('threshold_minimum', 'decimal', True).parse(options['threshold_minimum'])
    if 'threshold_maximum' in options:
        filters['threshold_maximum'] = Field('threshold_maximum', 'decimal', True).parse(options['threshold_maximum'])
    if 'threshold_minimum' in filters and 'threshold_maximum' in filters:
        if filters['threshold_minimum'] > filters['threshold_maximum']:
            raise ValueError('threshold:invalid_range')
    if 'kill' in options:
        filters['kill'] = Field('kill', 'flag', True).parse(options['kill'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'experiment',
        'minimum_minimum',
        'minimum_maximum',
        'threshold_minimum',
        'threshold_maximum',
        'kill',
    })
    query = normalize_imbalance_breaker_filters(options)
    matching = [record for record in rows if live(record, at) and imbalance_breaker_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
