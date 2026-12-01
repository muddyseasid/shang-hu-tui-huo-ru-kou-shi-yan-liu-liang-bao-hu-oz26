import argparse
import json
from pathlib import Path
import sys

from .workflow import CHANNELS, TITLE, demonstration, fixture, open_store


def object_file(path):
    if path == '-':
        value = json.load(sys.stdin)
    else:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('expected a JSON object')
    return value


def parser():
    root = argparse.ArgumentParser(description=TITLE)
    root.add_argument('--db', help='SQLite database path')
    root.add_argument('--brief', action='store_true', help='write JSON on one line')
    commands = root.add_subparsers(dest='command', required=True)
    decide = commands.add_parser('route-entry', help='run the current business decision and persist its receipt')
    decide.add_argument('--input', help='request JSON file or - for stdin; bundled request by default')
    commands.add_parser('demo', help='execute baseline, update, rollback and degraded request in an isolated database')
    for name in ('browse', 'review', 'publish', 'rollback'):
        operation = commands.add_parser(name, help=f'{name} a source revision')
        operation.add_argument('channel', choices=CHANNELS)
        operation.add_argument('input', help='revision envelope JSON file or - for stdin')
    history = commands.add_parser('history', help='inspect publication history and quarantined rows')
    history.add_argument('channel', choices=CHANNELS)
    receipt = commands.add_parser('receipt', help='read an existing decision receipt')
    receipt.add_argument('identifier')
    return root


def execute(options):
    if options.command == 'demo':
        return demonstration()
    store = open_store(options.db)
    if options.command == 'route-entry':
        request = object_file(options.input) if options.input else fixture()['request']
        return store.decide(request)
    if options.command == 'history':
        return {'channel': options.channel, 'publications': store.history(options.channel)}
    if options.command == 'receipt':
        return store.receipt(options.identifier)
    return getattr(store, options.command)(options.channel, object_file(options.input))


def main():
    options = parser().parse_args()
    try:
        data = execute(options)
    except (ValueError, LookupError, OSError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(data, ensure_ascii=False, indent=None if options.brief else 2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
