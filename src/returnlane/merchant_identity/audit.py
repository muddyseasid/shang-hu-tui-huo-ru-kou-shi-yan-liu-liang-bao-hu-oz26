from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def merchant_identity_distribution(records):
    snapshot = {}
    shop_samples = (item['shop'] for item in records)
    snapshot['shop'] = categories(shop_samples)
    merchant_samples = (item['merchant'] for item in records)
    snapshot['merchant'] = categories(merchant_samples)
    cohort_samples = (item['cohort'] for item in records)
    snapshot['cohort'] = categories(cohort_samples)
    enabled_samples = (item['enabled'] for item in records)
    snapshot['enabled'] = toggles(enabled_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=merchant_identity_distribution)
    impact["prior_warnings"] = merchant_identity_warnings(previous)
    impact["current_warnings"] = merchant_identity_warnings(proposed)
    return impact


def merchant_identity_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['shop'] == '*':
            signals.append('global_shop_binding')
        if entry['shop'] == entry['merchant']:
            signals.append('merchant_and_shop_are_indistinguishable')
        if entry['enabled'] and entry['cohort'] == 'unknown':
            signals.append('experiment_cohort_not_assigned')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def merchant_identity_filters(record, query):
    if 'shop' in query and record.get('shop') != query['shop']:
        return False
    if 'merchant' in query and record.get('merchant') != query['merchant']:
        return False
    if 'cohort' in query and record.get('cohort') != query['cohort']:
        return False
    if 'enabled' in query and record.get('enabled') != query['enabled']:
        return False
    return True


def normalize_merchant_identity_filters(options):
    filters = {}
    if 'shop' in options:
        filters['shop'] = Field('shop', 'text', True).parse(options['shop'])
    if 'merchant' in options:
        filters['merchant'] = Field('merchant', 'text', True).parse(options['merchant'])
    if 'cohort' in options:
        filters['cohort'] = Field('cohort', 'text', True).parse(options['cohort'])
    if 'enabled' in options:
        filters['enabled'] = Field('enabled', 'flag', True).parse(options['enabled'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'shop',
        'merchant',
        'cohort',
        'enabled',
    })
    query = normalize_merchant_identity_filters(options)
    matching = [record for record in rows if live(record, at) and merchant_identity_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
