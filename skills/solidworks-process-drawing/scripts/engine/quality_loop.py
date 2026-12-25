"""Read -> find current defects -> try a bounded change -> read the real result.

The same driver runs on an in-memory drawing and on the live CAD session.
It does not infer success from API return values, a fixed number of rounds or
the absence of a Python exception. A failed restore aborts the working copy.
"""
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Review:
    identity: Any             # facts which a repair must not change
    state: Any                # hashable representation of observed layout
    protected: frozenset      # do not introduce a new hard failure
    rank: tuple               # lower is better, ordered by importance
    remaining: tuple = ()


@dataclass
class Change:
    name: str
    key: Any
    apply: Callable
    restore: Callable
    accept: Callable = lambda: None


def better(before, after):
    return (before.identity == after.identity and after.protected <= before.protected
            and after.rank < before.rank)


def converge(read, inspect, proposals, *, limit=6):
    """Re-plan after an accepted change. Failed strategies are not repeated.

    Each proposal is a reversible transaction, not a command string. The read
    adapter must return a detached snapshot of the exact state being edited.
    """
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("循环次数上限应为 1 到 50")
    actual = read()
    check = inspect(actual)
    start = check.rank
    visited = {check.state}
    attempted = set()
    log = []
    accepted = 0
    while len(log) < limit:
        pick = None
        for step in proposals(actual, check):
            token = check.state, step.key
            if token not in attempted:
                attempted.add(token)
                pick = step
                break
        if pick is None:
            reason = 'needs_review' if check.remaining else 'stable'
            break
        entry = dict(strategy=pick.name, before=check.rank, accepted=False)
        log.append(entry)
        try:
            pick.apply()
            observed = read()
            result = inspect(observed)
            entry['after'] = result.rank
            if result.state not in visited and better(check,result):
                pick.accept()
                visited.add(result.state)
                actual, check = observed, result
                entry['accepted'] = True
                accepted += 1
                continue
            entry['reason'] = ('identity_changed' if check.identity != result.identity else
                'new_defect' if not result.protected <= check.protected else
                'cycle' if result.state in visited else 'no_improvement')
        except Exception as exc:
            entry['reason'] = 'write_or_read_failed'
            entry['error'] = str(exc)[:200]
        pick.restore()
        actual = read()
        restored = inspect(actual)
        if restored != check:
            raise ValueError('回退后实测值、关联或版面仍有差异，拒绝保存工作副本')
    else:
        reason = 'limit'
    return actual, dict(start=start, final=check.rank, attempts=len(log),
                        accepted=accepted, stop=reason, remaining=list(check.remaining),
                        steps=log)
