from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from unicodedata import normalize

from ..runtime import instant


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    kind: str
    required: bool

    def parse(self, value):
        if self.kind == 'text':
            if not isinstance(value, str) or not value.strip() or len(value) > 1200:
                raise ValueError(f'{self.name}:text')
            return normalize('NFC', value.strip())
        if self.kind == 'integer':
            if type(value) is not int or abs(value) > 10**9:
                raise ValueError(f'{self.name}:integer')
            return value
        if self.kind == 'decimal':
            if type(value) not in (int, float) or abs(value) > 10**9 or not isfinite(value):
                raise ValueError(f'{self.name}:finite_decimal')
            return value
        if self.kind == 'flag':
            if type(value) is not bool:
                raise ValueError(f'{self.name}:boolean')
            return value
        if self.kind == 'instant':
            try:
                return instant(value)
            except ValueError:
                raise ValueError(f'{self.name}:timestamp') from None
        if self.kind == 'terms':
            if not isinstance(value, list) or len(value) > 100:
                raise ValueError(f'{self.name}:text_list')
            scalar = Field(self.name, 'text', True)
            return list(dict.fromkeys(scalar.parse(item) for item in value))
        raise RuntimeError(f'unsupported field type {self.kind}')


FIELDS = (
    Field('surface', 'text', True),
    Field('cohort', 'text', True),
    Field('layer', 'text', True),
    Field('priority', 'integer', True),
    Field('weight', 'integer', True),
    Field('salt', 'text', True),
    Field('enabled', 'flag', True),
)


def key_of(record):
    if not isinstance(record, dict):
        raise ValueError('expected_object')
    key = record.get('id')
    if not isinstance(key, str) or len(key) > 96 or not key.strip():
        raise ValueError('missing_identifier')
    if any(ord(character) < 32 for character in key):
        raise ValueError('invalid_identifier')
    return normalize('NFC', key.strip())


def normalize_record(record):
    result = {'id': key_of(record)}
    for field in FIELDS:
        if field.name in record:
            result[field.name] = field.parse(record[field.name])
        elif field.required:
            raise ValueError(f'{field.name}:required')
    for field in ('starts', 'ends'):
        if field in record:
            result[field] = instant(record[field])
    if 'starts' in result and 'ends' in result and result['starts'] >= result['ends']:
        raise ValueError('empty_effective_window')
    return result


def live(record, at):
    return ('starts' not in record or record['starts'] <= at) and ('ends' not in record or at < record['ends'])


def seconds_until(value, at):
    return (datetime.fromisoformat(value) - datetime.fromisoformat(at)).total_seconds()
