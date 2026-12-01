from ..semantics import outcome, text


def find_owner(rows, shop):
    bindings = {(line['merchant'], line['cohort']) for line in rows if line['shop'] == shop and line['enabled']}
    if any(line['shop'] == shop and not line['enabled'] for line in rows):
        return None, 'shop_disabled'
    if len(bindings) != 1:
        return None, 'shop_unbound_or_ambiguous'
    return bindings.pop(), None


def evaluate(rows, request, upstream, at):
    shop = text(request, 'shop')
    surface = text(request, 'surface')
    request_id = text(request, 'request_id')
    owner, problem = find_owner(rows, shop)
    if problem:
        return outcome(reasons={'identity': problem}, cohort=None, shop=shop, surface=surface, request_id=request_id)
    merchant, cohort = owner
    return outcome([merchant], merchant=merchant, cohort=cohort, shop=shop, surface=surface, request_id=request_id)
