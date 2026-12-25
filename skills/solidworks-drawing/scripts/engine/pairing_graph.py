"""One-to-one associations without choosing an arbitrary maximum matching.

No geometric costs here. Only put a proven admissible pair in a candidate list.
Return edges present in every maximum matching, the possible alternatives,
and the vertices which can be left without a partner.
"""
from collections import deque


def _match(adj):
    left={}
    right={}
    for start in range(len(adj)):
        # Short augmentations dominate sparse geometric problems.
        path={}
        queue=deque([start])
        while queue:
            i=queue.popleft()
            for j in adj[i]:
                if j in path:continue
                path[j]=i
                if j in right:
                    queue.append(right[j])
                    continue
                # Reassign the entire alternating path.
                while True:
                    i=path[j]
                    old=left.get(i)
                    left[i]=j
                    right[j]=i
                    if old is None:break
                    j=old
                queue.clear()
                break
    return left,right


def _reachable(graph,starts):
    seen=set(starts)
    stack=list(seen)
    while stack:
        for j in graph[stack.pop()]:
            if j not in seen:
                seen.add(j)
                stack.append(j)
    return seen


def _components(graph,reverse):
    """Iterative Kosaraju pass so long rows of ports cannot overflow recursion."""
    order=[]
    seen=set()
    for i in range(len(graph)):
        if i in seen:continue
        seen.add(i)
        stack=[(i,iter(graph[i]))]
        while stack:
            k,remaining=stack[-1]
            j=next(remaining,None)
            if j is None:
                order.append(k)
                stack.pop()
            elif j not in seen:
                seen.add(j)
                stack.append((j,iter(graph[j])))
    owner={}
    for i in reversed(order):
        if i in owner:continue
        stack=[i]
        owner[i]=i
        while stack:
            for j in reverse[stack.pop()]:
                if j not in owner:
                    owner[j]=i
                    stack.append(j)
    return owner


def solve(candidates,targets):
    """Labels must be unique on each side. All candidates have equal weight."""
    keys=list(candidates)
    values=list(targets)
    index={tag:i for i,tag in enumerate(values)}
    if len(index)!=len(values):raise ValueError('重复的参照对象')
    try:adj=[list(dict.fromkeys(index[j] for j in candidates[k])) for k in keys]
    except KeyError as exc:raise ValueError('候选对象未登记') from exc
    left,right=_match(adj)
    n=len(keys)
    graph=[[] for _ in range(n+len(values))]
    back=[[] for _ in graph]
    for i,options in enumerate(adj):
        for j in options:
            a,b=(n+j,i) if left.get(i)==j else (i,n+j)
            graph[a].append(b)
            back[b].append(a)
    group=_components(graph,back)
    lo=_reachable(graph,[i for i in range(n) if i not in left])
    hi=_reachable(back,[n+j for j in range(len(values)) if j not in right])
    # Move the free endpoint on either side, or rotate an alternating cycle.
    def movable(i,j):
        return group[i]==group[n+j] or i in lo or n+j in hi
    fixed={keys[i]:values[j] for i,j in left.items() if not movable(i,j)}
    possible={k:[values[j] for j in adj[i] if left.get(i)==j or movable(i,j)]
              for i,k in enumerate(keys)}
    return dict(cardinality=len(left),fixed=fixed,possible=possible,
                may_omit=[k for i,k in enumerate(keys) if i in lo],
                may_remain=[k for j,k in enumerate(values) if n+j in hi])
