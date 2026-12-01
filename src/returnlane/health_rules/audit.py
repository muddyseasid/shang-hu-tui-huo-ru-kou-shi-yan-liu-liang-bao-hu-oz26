from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import POLICIES, SCOPES, Field, live


def health_rules_distribution(records):
    snapshot = {
        'experiment': categories(item['experiment'] for item in records),
        'scope': categories(item['scope'] for item in records),
        'policy': categories(item['policy'] for item in records),
        'minimum': magnitudes(item['minimum'] for item in records),
        'threshold': magnitudes(item['threshold'] for item in records),
        'kill': toggles(item['kill'] for item in records),
    }
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=health_rules_distribution)
    impact['prior_warnings'] = health_rules_warnings(previous)
    impact['current_warnings'] = health_rules_warnings(proposed)
    return impact


def health_rules_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['minimum'] <= 0:
            signals.append('health_rule_requires_positive_sample')
        if not 0.5 <= entry['threshold'] <= 10:
            signals.append('too_sensitive_health_rule')
        if entry['scope'] not in SCOPES:
            signals.append('unknown_rule_scope')
        if entry['policy'] not in POLICIES:
            signals.append('unknown_rule_policy')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def health_rules_filters(record, query):
    if 'experiment' in query and record.get('experiment') != query['experiment']:
        return False
    if 'scope' in query and record.get('scope') != query['scope']:
        return False
    if 'policy' in query and record.get('policy') != query['policy']:
        return False
    if 'kill' in query and record.get('kill') != query['kill']:
        return False
    if 'updated_minimum' in query and record.get('updated') < query['updated_minimum']:
        return False
    if 'updated_maximum' in query and record.get('updated') > query['updated_maximum']:
        return False
    return True


def normalize_health_rules_filters(options):
    filters = {}
    if 'experiment' in options:
        filters['experiment'] = Field('experiment', 'text', True).parse(options['experiment'])
    if 'scope' in options:
        filters['scope'] = Field('scope', 'text', True).parse(options['scope'])
    if 'policy' in options:
        filters['policy'] = Field('policy', 'text', True).parse(options['policy'])
    if 'kill' in options:
        filters['kill'] = Field('kill', 'flag', True).parse(options['kill'])
    if 'updated_minimum' in options:
        filters['updated_minimum'] = Field('updated_minimum', 'instant', True).parse(options['updated_minimum'])
    if 'updated_maximum' in options:
        filters['updated_maximum'] = Field('updated_maximum', 'instant', True).parse(options['updated_maximum'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'experiment', 'scope', 'policy', 'kill', 'updated_minimum', 'updated_maximum',
    })
    query = normalize_health_rules_filters(options)
    matching = [record for record in rows if live(record, at) and health_rules_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
