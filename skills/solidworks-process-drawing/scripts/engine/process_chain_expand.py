"""Expand linear dimensions back to independent physical sources, before taking limits."""
from graphlib import CycleError, TopologicalSorter

from process_chain import fmt, identifier, links, pair, require, spread


def _flatten(terms, resolved):
    out = {}
    for name, coefficient in terms.items():
        if name not in resolved:
            out[name] = out.get(name, 0)+coefficient
            continue
        for source, weight in resolved[name].items():
            out[source] = out.get(source, 0)+weight*coefficient
    # Keep cancelled sources. They still identify an input and can't be solved for.
    return out


def expand(top, definitions, ranges, unknown):
    require(isinstance(definitions, dict) and definitions, '需逐项给出中间尺寸的来源')
    recipes = {identifier(n): links(dict(terms=v, ranges={}))[0] for n, v in definitions.items()}
    require(not recipes.keys() & ranges.keys() and unknown not in recipes,
            '中间尺寸不能同时充当独立组成环或待求环')
    graph = TopologicalSorter()
    for name, terms in recipes.items():
        graph.add(name, *(n for n in terms if n in recipes))
    try:
        order = list(graph.static_order())
    except CycleError as error:
        raise ValueError('中间尺寸存在循环引用') from error
    used = set(top)
    for name in reversed(order):
        if name in used:
            used.update(recipes[name])
    require(recipes.keys() <= used, '存在未参与本链的中间尺寸')
    resolved, rows = {}, {}
    for name in order:
        terms = resolved[name] = _flatten(recipes[name], resolved)
        row = rows[name] = dict(coefficients={n: fmt(v) for n, v in terms.items()})
        if terms.keys() <= ranges.keys():
            row['closed'] = pair(spread(terms, ranges))
    coefficients = _flatten(top, resolved)
    report = dict(intermediates=rows, cancelled=[n for n, v in coefficients.items() if not v])
    if coefficients.keys() == ranges.keys():
        # Diagnostic only. Deliberately forget the shared inputs at every subchain.
        independent = dict(ranges)
        for name in order:
            independent[name] = spread(recipes[name], independent)
        loose, exact = spread(top, independent), spread(coefficients, ranges)
        report['if_separated'] = dict(closed=pair(loose), for_comparison_only=True,
                                      extra_width=fmt((loose[1]-loose[0])-(exact[1]-exact[0])))
    return coefficients, report
