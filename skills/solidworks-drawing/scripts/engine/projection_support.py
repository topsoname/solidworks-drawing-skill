"""Flag a proposed stroke that cannot be traced to a candidate spatial crease.

Start with *only* the complete original line views. A vertex of a
straight-edged polyhedron has at least three non-coplanar incident
directions. Its image must be a junction in each complete view. Crossings
are allowed, not mandatory, and no visibility assumptions are made when
collecting possible carriers. Support is necessary but never sufficient.
"""
from math import dist,fsum
from projection_frame import AXES
from projection_hulls import _bits,_graph,_junctions,_lift,_LIMIT,_project
from projection_intervals import _trace_line
from view_envelope import discrepancy,segments


def _ink(rows):
    return {v:[dict(a=a,b=b,visible=True) for ls in t['lines'].values() for a,b in ls]
            for v,t in rows.items()}


def carriers(rows,eps):
    """Do not infer absence from a missing hidden-line layer or a search limit."""
    if (len({abs(AXES[v][2])for v in rows})<2 or
            any('hidden' not in t['lines'] for t in rows.values())):return
    ink=_ink(rows)
    if any(len(v)>40 or not 3<=len(_junctions(v,eps))<=_LIMIT for v in ink.values()):return
    nodes=_lift(rows,ink,eps)
    if not 4<=len(nodes)<=96:return
    graph,_=_graph(nodes,rows,ink,eps)
    edges=[(nodes[i],nodes[j]) for i,links in enumerate(graph) for j in _bits(links) if i<j]
    if len(edges)<6:return
    return edges


def diagnose(edges,lines,view,eps):
    """Check intervals even when their endpoints are both plausible.

    The evidence is conditional on straight edges, true registration and
    complete original views. Never reject an observed solution on its own.
    """
    if not edges:return dict(state='unavailable')
    project=(lambda p:_project(p,view)) if isinstance(view,str) else view
    possible=segments([dict(a=project(a),b=project(b),visible=True) for a,b in edges])
    if not possible:return dict(state='unavailable')
    lost=[]
    for kind,strokes in lines.items():
        for index,(a,b) in enumerate(strokes):
            for part in _trace_line(dict(a=a,b=b),possible,eps):
                if part['state']=='missing':
                    lost.append(dict(kind=kind,index=index,a=part['a'],b=part['b']))
    return dict(state='review' if lost else 'covered',unsupported=lost,
                unsupported_mm=fsum(dist(r['a'],r['b'])for r in lost),
                possible_edges=len(edges))


def single_joint(lines,rendered,tol):
    """Suggest one common junction correction only after a full comparison.

    A shifted endpoint may create apparent gaps on a neighbouring outline.
    Preserve all original segments and their visibility, and never close an
    unrelated gap, weld two vertices, or move any other dimensioned point.
    """
    from view_envelope import _snap
    raw=[(a,b) for kind in lines for a,b in lines[kind]]
    actual=[(item['a'],item['b']) for item in rendered]
    if not raw or not actual or max(len(raw),len(actual))>300:return
    def isolated(pairs,others):
        pts=set(p for ab in pairs for p in ab)
        ref=set(p for ab in others for p in ab)
        moved=sorted(p for p in pts if not any(dist(p,q)<=tol for q in ref))
        if not moved or max(dist(p,moved[0])for p in moved)>2*tol:return
        snap=_snap(moved,tol)
        if len(set(snap.values()))!=1:return
        node=next(iter(snap.values()))
        if any(dist(p,node)<=2*tol for p in pts-set(moved)):return
        return node,set(moved)
    old=isolated(raw,actual)
    new=isolated(actual,raw)
    if not old or not new or dist(old[0],new[0])<=2*tol:return
    update={};affected=[]
    for kind,strokes in lines.items():
        revised=[]
        for index,ab in enumerate(strokes):
            row=tuple(new[0] if p in old[1] else p for p in ab)
            if dist(*row)<=2*tol:return
            if any(p in old[1] for p in ab):affected.append((kind,index))
            revised.append(row)
        update[kind]=revised
    if len(affected)<2:return
    if discrepancy(update,rendered,tol)['length']:return
    return dict(original=old[0],proposed=new[0],strokes=affected,
                offset_mm=dist(old[0],new[0]),corrected=update,remaining_mm=0.)


def inspect(rows,direction,eps):
    given={v:t for v,t in rows.items() if v!=direction}
    return diagnose(carriers(given,eps),rows[direction]['lines'],direction,eps)
