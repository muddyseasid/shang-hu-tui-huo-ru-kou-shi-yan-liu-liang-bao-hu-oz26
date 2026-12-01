from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def entry_exposures_distribution(records):
    snapshot = {}
    exposure_samples = (item['exposure'] for item in records)
    snapshot['exposure'] = categories(exposure_samples)
    experiment_samples = (item['experiment'] for item in records)
    snapshot['experiment'] = categories(experiment_samples)
    group_samples = (item['group'] for item in records)
    snapshot['group'] = categories(group_samples)
    observed_samples = (item['observed'] for item in records)
    snapshot['observed'] = magnitudes(observed_samples)
    shown_samples = (item['shown'] for item in records)
    snapshot['shown'] = toggles(shown_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=entry_exposures_distribution)
    impact["prior_warnings"] = entry_exposures_warnings(previous)
    impact["current_warnings"] = entry_exposures_warnings(proposed)
    return impact


def entry_exposures_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['shown'] and entry['group'] not in {'control','treatment'}:
            signals.append('unknown_shown_arm')
        if entry['exposure'] == '*':
            signals.append('anonymous_exposure_receipt')
        if 'ends' in entry and entry['observed'] >= entry['ends']:
            signals.append('exposure_outside_retention')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def entry_exposures_filters(record, query):
    if 'exposure' in query and record.get('exposure') != query['exposure']:
        return False
    if 'experiment' in query and record.get('experiment') != query['experiment']:
        return False
    if 'group' in query and record.get('group') != query['group']:
        return False
    if 'observed_minimum' in query:
        threshold = query['observed_minimum']
        if 'observed' not in record or record['observed'] < threshold:
            return False
    if 'observed_maximum' in query:
        threshold = query['observed_maximum']
        if 'observed' not in record or record['observed'] > threshold:
            return False
    if 'shown' in query and record.get('shown') != query['shown']:
        return False
    return True


def normalize_entry_exposures_filters(options):
    filters = {}
    if 'exposure' in options:
        filters['exposure'] = Field('exposure', 'text', True).parse(options['exposure'])
    if 'experiment' in options:
        filters['experiment'] = Field('experiment', 'text', True).parse(options['experiment'])
    if 'group' in options:
        filters['group'] = Field('group', 'text', True).parse(options['group'])
    if 'observed_minimum' in options:
        filters['observed_minimum'] = Field('observed_minimum', 'instant', True).parse(options['observed_minimum'])
    if 'observed_maximum' in options:
        filters['observed_maximum'] = Field('observed_maximum', 'instant', True).parse(options['observed_maximum'])
    if 'observed_minimum' in filters and 'observed_maximum' in filters:
        if filters['observed_minimum'] > filters['observed_maximum']:
            raise ValueError('observed:invalid_range')
    if 'shown' in options:
        filters['shown'] = Field('shown', 'flag', True).parse(options['shown'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'exposure',
        'experiment',
        'group',
        'observed_minimum',
        'observed_maximum',
        'shown',
    })
    query = normalize_entry_exposures_filters(options)
    matching = [record for record in rows if live(record, at) and entry_exposures_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
