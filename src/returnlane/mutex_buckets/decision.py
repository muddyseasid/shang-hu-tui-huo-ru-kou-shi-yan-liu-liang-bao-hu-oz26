from collections import defaultdict
from hashlib import blake2b

from ..semantics import outcome


def assignment(identity, layer, experiment):
    tokens = (identity, layer['salt_prefix'], experiment['salt'])
    encoded = b''.join(len(token.encode()).to_bytes(4, 'big') + token.encode() for token in tokens)
    value = int.from_bytes(blake2b(encoded, digest_size=8).digest(), 'big') % 10000
    return value, 'treatment' if value < experiment['weight'] else 'control'


def evaluate(rows, request, upstream, at):
    source = upstream['launch_enrollment']
    layers = defaultdict(list)
    for configuration in rows:
        layers[configuration['layer']].append(configuration)
    groups, conflicts = {}, []
    for candidate in sorted(source['candidates'], key=lambda row: (-row['priority'], row['id'])):
        layer = candidate['layer']
        configured = layers[layer]
        if len(configured) != 1 or not configured[0]['active']:
            continue
        if layer in groups:
            conflicts.append(candidate['id'])
            continue
        bucket, arm = assignment(source['merchant'], configured[0], candidate)
        groups[layer] = {'experiment': candidate['id'], 'bucket': bucket, 'arm': arm, 'weight': candidate['weight']}
    return outcome([context['experiment'] for context in groups.values()], reasons=source['reasons'],
                   groups=groups, layer_conflicts=conflicts, surface=source['surface'])
