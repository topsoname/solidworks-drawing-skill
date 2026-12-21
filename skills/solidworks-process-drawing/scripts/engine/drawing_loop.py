"""Self-correcting layout. Every pass reads native dimensions in the same document."""
from collections import defaultdict
from math import dist
from quality_loop import Change, Review, converge, better
from sheet_layout import Layout, crosses
from turret_alignment import legibility, finish_dimensions, slide, center_chains
from turret_clearance import project_moves, canonical_leader
from turret_compact import blocked_leader
from turret_continuous import _segments, _profile, joints, stabilize
from turret_proximity import leader_report, _leader
from turret_readability import anchors, review
from turret_short import _need, dot_plan, plan as fit_short


def rows_by_key(sheet):
    return {(k,r['n']):r for k,rows in sheet.items() for r in rows}


def _crossings(sheet):
    layout=Layout(sheet,{}, {})
    count=0
    for key,kind,line in layout.lines:
        x,y,u,v=line
        for other,_,seg in layout.near((min(x,u),min(y,v),max(x,u),max(y,v))):
            if key < other and crosses(line,seg):count+=1
    return count


def _semantic(row):
    value=row.get('value')
    return (row['t'],row.get('type'),row.get('hole'),row.get('tol'),row.get('par'),
            row.get('over'),row.get('ref'),round(value,5) if value is not None else None,
            tuple((t[0].strip(),round(t[4],3)) for t in row.get('text',()) if t[0].strip()))


def _state(row):
    def r(x):return round(x,2)
    # Endpoints and text can drift even if the annotation origin is unchanged.
    lines=sorted(tuple(map(r,s)) for s in row.get('line',()))
    text=tuple((r(t[1]),r(t[2]),r(t[5])) for t in row.get('text',()))
    return tuple(map(r,row['p'][:2])),row.get('side'),tuple(lines),text


def evaluate(sheet,geometry,views,supports,*,limits,exclusions=(),details=None,
             strokes=(),openings=None,completed=()):
    """Order defects by reading cost. One harmless crossing can shorten a leader."""
    by=rows_by_key(sheet)
    locked=tuple(sorted((key,_semantic(row)) for key,row in by.items()))
    state=tuple(sorted((key,_state(row)) for key,row in by.items()))
    hard=set()
    for key,hits in legibility(sheet,geometry,views,exclusions=exclusions,details=details).items():
        for kind,obstacle in hits:
            hard.add((kind,key,str(obstacle)))
    origins={(c['view'],c['binding'][1]):c['center'] for c in completed if c.get('binding')}
    for key,row in by.items():
        k,n=key
        if row.get('ref') or row.get('over'):hard.add(('引用',key,''))
        if row['t']==4:
            x,y=row['p'][:2]
            if not (limits[0]<=x<=limits[2] and limits[1]<=y<=limits[3]):
                hard.add(('图幅',key,''))
        if key in origins and row.get('line'):
            ln=_leader(row['line'],row['p']) or canonical_leader(row)[0]
            if blocked_leader(ln,(openings or {}).get(k,()),origins[key]):
                hard.add(('穿孔',key,''))
    links=anchors(sheet,geometry,views,supports,completed)
    traces=review(sheet,views,links)
    difficult=[(z['view'],n) for z in traces for n in z['difficult']]
    narrow=[]
    for k,rows in sheet.items():
        symbols=[l for r in rows if r['t'] in (2,5) for l in r.get('line',())]
        for n,s in _segments(rows,views[k]['scale']).items():
            s['profile']=_profile(s,symbols)
            if _need(s):narrow.append((k,n))
    joined=joints(sheet,views)
    lengths=leader_report(sheet,geometry,views)
    travel=sum(z['length']+2*z['outside'] for z in lengths.values())
    crosses_count=_crossings(sheet)
    cost=round(travel+3*crosses_count,1)
    pending=sorted(hard)+[('定位',k,'') for k in sorted(difficult)]+[('窄段',k,'') for k in sorted(narrow)]
    rank=(len(hard),len(difficult),len(narrow),-len(joined),cost)
    return Review(locked,state,frozenset(hard),rank,tuple(pending))


def _changes(moves,current):
    old=rows_by_key(current)
    return [m for m in moves if
            dist(old[m['view'],m['name']]['p'][:2],m['xy'])>.01 or
            ('side' in m and m['side']!=old[m['view'],m['name']].get('side'))]


def _combine(verified,moved):
    out={(r['view'],r['name']):r for r in verified}
    for row in moved:
        key=row['view'],row['name']
        if key in out and out[key]['locked']!=row['locked']:
            raise ValueError(f'{key} 循环中尺寸身份发生变化')
        out.setdefault(key,{}).update(row)
    return list(out.values())


def _restore(batch,prior):
    """Undo all moved neighbors, including ones that native auto-alignment touched."""
    batch.read()
    live=rows_by_key(batch.data())
    pending=[]
    for key,row in rows_by_key(prior).items():
        if key not in live:raise ValueError('原标注已丢失')
        if row['t']!=4:continue
        dst=live[key]
        m=dict(view=key[0],name=key[1],xy=row['p'][:2])
        if row.get('side') is not None and dst.get('side')!=row['side']:
            m['side']=row['side']
        if 'side' in m or dist(m['xy'],dst['p'][:2])>.01:pending.append(m)
    batch.drag(pending)


def close_layout(batch,initial,geometry,views,supports,*,limit=6,**options):
    """Generate candidates in memory. Commit only after native read-back improves the drawing."""
    from turret_detail import candidates,arrange
    shared={k:options[k] for k in ('details','exclusions','limits','strokes') if k in options}
    verified=[]
    candidates_by_state={}
    snapshot=[initial]
    def read():
        if snapshot:return snapshot.pop()
        batch.read()
        return batch.data()

    def inspect(sheet):
        return evaluate(sheet,geometry,views,supports,**options)

    def proposals(sheet,check):
        plan=candidates_by_state.get(check.state)
        if plan is None:
            plan=finish_dimensions(sheet,geometry,views,supports,**options)
            candidates_by_state[check.state]=plan

        def choices():
            yield '整图重排',plan['moves']
            if check.rank[0]:
                targets={key for _,key,_ in check.protected}
                local=slide(sheet,geometry,views,targets=targets,step=.25,
                            exclusions=options.get('exclusions',()),details=options.get('details'))
                yield '沿线避让',local['moves']
            if check.rank[2]:
                yield '窄段和箭头',fit_short(sheet,geometry,views,**shared)
            if plan['moves']:
                yield '尺寸链',center_chains(sheet,geometry,views,**shared)
                # A blocked sector must not prevent a different view from improving.
                grouped=defaultdict(list)
                for m in plan['moves']:grouped[m['view']].append(m)
                if len(grouped)>1:
                    for view in sorted(grouped):yield '单视图 '+view,grouped[view]

        tried=set()
        for label,proposed in choices():
            moves=_changes(proposed,sheet)
            if not moves:continue
            key=tuple(sorted((z['view'],z['name'],tuple(round(x,3) for x in z['xy']),
                              z.get('side')) for z in moves))
            if key in tried:continue
            tried.add(key)
            predicted=project_moves(sheet,moves)
            if not better(check,inspect(predicted)):continue
            trial=dict(moves=moves,joints=sorted(joints(predicted,views)))
            written=[]
            def apply():
                native=batch.drag(moves)
                changed,_=stabilize(batch,sheet,geometry,views,trial,native,**shared)
                written.extend(changed)
            def accept():
                verified[:]=_combine(verified,written)
            yield Change(label,key,apply,lambda:_restore(batch,sheet),accept)

    final,trace=converge(read,inspect,proposals,limit=limit)
    links=anchors(final,geometry,views,supports,options.get('completed',()))
    zones=candidates(final,geometry,views,supports,options.get('openings',{}),
                     options.get('completed',()),links) if links else []
    detail=arrange(zones,final,geometry,views,**shared)
    latest=candidates_by_state.get(inspect(final).state,{})
    outstanding=[dict(view=k,name=n,reason=kind) for kind,(k,n),_ in trace['remaining']]
    known={(t['view'],t['name']) for t in outstanding}
    outstanding.extend(t for t in latest.get('unresolved',()) if (t['view'],t['name']) not in known)
    layout=dict(joints=sorted(joints(final,views)),location_links=links,detail_plans=detail,
                endpoints=dot_plan(final,geometry,views,details=options.get('details')),
                unresolved=outstanding,stats=dict(latest.get('stats',{}),loops=trace['attempts']),
                loop=trace)
    return layout,verified
