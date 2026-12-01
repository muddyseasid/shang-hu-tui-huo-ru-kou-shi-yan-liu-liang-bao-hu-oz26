from collections.abc import Mapping
from math import isfinite
from re import findall
from unicodedata import normalize


def words(text):
    return tuple(findall(r'[^\W_]+(?:[-./][^\W_]+)*', normalize('NFKC', text).casefold()))


def text(request, name, default=None):
    value = request.get(name, default)
    if not isinstance(value, str) or not value.strip() or len(value) > 600:
        raise ValueError(f'{name} must be nonempty text within 600 characters')
    return value.strip()


def number(request, name, default=None, *, lower=0, upper=1000000):
    value = request.get(name, default)
    if type(value) not in (int, float) or not isfinite(value) or not lower <= value <= upper:
        raise ValueError(f'{name} must be a finite number in [{lower},{upper}]')
    return value


def count(request, name, default=None, *, lower=0, upper=1000000):
    value = request.get(name, default)
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'{name} must be an integer in [{lower},{upper}]')
    return value


def strings(request, name, default=()):
    value = request.get(name, default)
    if not isinstance(value, (list, tuple)) or len(value) > 100 or any(
        not isinstance(item, str) or not item.strip() or len(item) > 200 for item in value
    ):
        raise ValueError(f'{name} must be a list of nonempty text values')
    return tuple(dict.fromkeys(item.strip() for item in value))


def outcome(items=(), *, reasons=None, **details):
    return {'items': list(items), 'reasons': reasons or {}, **details}


def present(rows, index):
    return {row['id']: row for row in rows if row['id'] in index}


def ranked(scores):
    return sorted(scores, key=lambda key: (-scores[key], key))


def union_ranks(*lanes, base=30):
    scores = {}
    for lane in lanes:
        for position, key in enumerate(dict.fromkeys(lane), 1):
            scores[key] = scores.get(key, 0.0) + 1 / (base + position)
    return ranked(scores), scores


def allowed_values(request, name, choices):
    value = text(request, name)
    if value not in choices:
        raise ValueError(f'{name} must be one of {sorted(choices)}')
    return value


def require_mapping(value, field):
    if not isinstance(value, Mapping):
        raise ValueError(f'{field} must be a JSON object')
    return value


def magnitudes(values):
    values = tuple(values)
    return {'min': min(values, default=None), 'max': max(values, default=None), 'samples': len(values)}


def categories(values):
    from collections import Counter

    counts = Counter(values)
    return {'distinct': len(counts), 'most_common': sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]}


def toggles(values):
    sample = tuple(values)
    return {'enabled': sum(sample), 'disabled': len(sample) - sum(sample)}


def update_impact(previous, proposed, *, metrics):
    old = {item['id']: item for item in previous}
    new = {item['id']: item for item in proposed}
    updates = {key: sorted(field for field in old[key].keys() | new[key].keys() if old[key].get(field) != new[key].get(field))
               for key in sorted(old.keys() & new.keys()) if old[key] != new[key]}
    return {'inserted': sorted(new.keys() - old.keys()), 'withdrawn': sorted(old.keys() - new.keys()),
            'updated': updates, 'untouched': len(old.keys() & new.keys()) - len(updates),
            'old_profile': metrics(previous), 'new_profile': metrics(proposed)}



def use_filters(options, allowed):
    keys = set(options) - allowed - {'at', 'offset', 'limit', 'after_id'}
    if keys:
        raise ValueError(f'unrecognized filters: {sorted(keys)}')
    offset = count(options, 'offset', 0)
    limit = count(options, 'limit', 30, lower=1, upper=100)
    after_id = text(options, 'after_id') if 'after_id' in options else None
    if offset and after_id:
        raise ValueError('offset and after_id cannot be combined')
    return offset, limit, after_id


def page_records(rows, offset, limit, after_id):
    ordered = sorted(rows, key=lambda item: item['id'])
    if after_id:
        ordered = [item for item in ordered if item['id'] > after_id]
    page = ordered[offset:offset + limit]
    has_more = offset + limit < len(ordered)
    return {'records': page, 'remaining': max(0, len(ordered) - offset - len(page)),
            'next_after_id': page[-1]['id'] if page and has_more else None}
