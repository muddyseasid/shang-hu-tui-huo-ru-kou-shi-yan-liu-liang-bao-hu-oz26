from math import sqrt

from ..semantics import outcome

# 非健康结论的严重度，用于在从严模式下确定首要触发规则（确定性排序）。
SEVERITY = {
    'administratively_paused': 5,
    'duplicate_scope_rule': 5,
    'policy_conflict': 5,
    'rule_missing': 5,
    'polluted_exposures': 4,
    'traffic_imbalance': 3,
    'insufficient_exposures': 2,
    'healthy': 0,
}
SCOPE_ORDER = {'headquarters': 0, 'store': 1}


def rule_verdict(rule, assignment, counts, polluted):
    if rule is None:
        return 'rule_missing', None
    if rule['kill'] or rule['threshold'] <= 0:
        return 'administratively_paused', None
    n = sum(counts.values())
    if n < max(1, rule['minimum']):
        return 'insufficient_exposures', None
    p = assignment['weight'] / 10000
    z = abs(counts.get('treatment', 0) - n * p) / sqrt(n * p * (1 - p))
    signal = round(z, 3)
    if polluted:
        return 'polluted_exposures', signal
    return ('traffic_imbalance' if z > rule['threshold'] else 'healthy'), signal


def latest_pick(rules):
    # 最新规则：updated 更晚优先；并列时总部先于门店，再按记录 id 兜底，保证可重复。
    newest = max(item['updated'] for item in rules)
    pool = [item for item in rules if item['updated'] == newest]
    return min(pool, key=lambda item: (SCOPE_ORDER[item['scope']], item['id']))


def evaluate(rows, request, upstream, at):
    exposure = upstream['entry_exposures']
    grouped = {}
    for rule in rows:
        grouped.setdefault(rule['experiment'], []).append(rule)

    ready, state, evidence, adopted = [], {}, {}, {}
    reasons = dict(exposure['reasons'])
    for key, context in exposure['groups'].items():
        experiment = context['experiment']
        rules = grouped.get(experiment, [])
        counts = exposure['counts'].get(experiment, {})
        basis = []
        for rank, rule in enumerate(sorted(rules, key=lambda item: item['updated'], reverse=True)):
            verdict, signal = rule_verdict(rule, context, counts, exposure['polluted'])
            basis.append({
                'id': rule['id'], 'scope': rule['scope'], 'policy': rule['policy'],
                'updated': rule['updated'], 'verdict': verdict, 'signal': signal,
                'minimum': rule['minimum'], 'threshold': rule['threshold'], 'kill': rule['kill'],
                'updated_rank': rank,
            })

        if not basis:
            verdict, chosen = 'rule_missing', None
        elif len({rule['scope'] for rule in rules}) != len(rules):
            verdict, chosen = 'duplicate_scope_rule', None
        else:
            policies = {rule['policy'] for rule in rules}
            if len(policies) > 1:
                verdict, chosen = 'policy_conflict', None
            elif 'strict' in policies:
                triggered = [item for item in basis if item['verdict'] != 'healthy']
                if triggered:
                    primary = min(triggered, key=lambda item: (-SEVERITY[item['verdict']],
                                                               SCOPE_ORDER[item['scope']], item['id']))
                    verdict, chosen = primary['verdict'], primary['id']
                else:
                    verdict, chosen = 'healthy', None
            else:
                pick = latest_pick(basis)
                verdict, chosen = pick['verdict'], pick['id']

        for item in basis:
            item['adopted'] = item['id'] == chosen
        state[experiment] = verdict
        evidence[experiment] = basis
        if chosen is not None:
            adopted[experiment] = chosen
        if verdict == 'healthy':
            ready.append(experiment)
        else:
            reasons[experiment] = verdict

    return outcome(ready, reasons=reasons, health=state, evidence=evidence, adopted=adopted,
                   groups=exposure['groups'], surface=exposure['surface'])
