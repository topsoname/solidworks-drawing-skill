"""Locate a small set of useful line or arc spans for competing solids.

All solids use one coordinate frame in mm. Proposals are not observations.
Only independent readings from the given views may reject a candidate.
"""
from collections import defaultdict
from itertools import combinations
from math import degrees, dist, isfinite, tau

from projection_intervals import compare, number
from step_sight import _encode_edges, _project
from projection_sources import check as validate_source


def _settings(views,minimum):
    if not isinstance(views,dict) or not views:
        raise ValueError('给出已配准的视图')
    if number(minimum)<.001:
        raise ValueError('最短辨识长度按纸面 mm 给出')
    for view,spec in views.items():
        if (not isinstance(spec,dict) or set(spec)-{'hidden','scale','checks','frame','placement','window'}
                or type(spec.get('hidden')) is not bool or number(spec.get('scale',1))<=0):
            raise ValueError('明确每个视图是否显示虚线，比例须大于零')
        checks=spec.get('checks',[])
        if not isinstance(checks,list) or any(not isinstance(r,dict) or 'expect' not in r for r in checks):
            raise ValueError('每个观察区间须明确实线、虚线或无此线')
        compare(checks,[])
        validate_source(view,spec)
        if not spec['hidden'] and any(r.get('expect')=='hidden' for r in checks):
            raise ValueError('省略了隐藏线的视图不能用虚线作为判据')


def _groups(data):
    """Propose carriers. A coarse key can only affect search priority.

    Before returning a probe we re-evaluate its interior against ALL
    edges, including coincident edges in adjacent rounding buckets.
    """
    runs=defaultdict(list)
    for name,(edges,_) in data.items():
        for s in edges:
            if 'center' in s:
                x,y=s['center']
                if 'semi_major' in s:
                    key=('ellipse',round(x,7),round(y,7),round(s['semi_major'],7),
                         round(s['semi_minor'],7),round(s['rotation_rad'],12))
                else:key=('arc',round(x,7),round(y,7),round(s['radius'],7))
                lo=s['start_rad']%tau
                hi=lo+s['sweep_rad']
                if hi>tau:
                    runs[key].append((0.,hi-tau,name,s['visible']))
                    hi=tau
            else:
                a,b=s['a'],s['b']
                length=dist(a,b)
                if length<1e-7:continue
                u,v=((q-p)/length for p,q in zip(a,b))
                if (u if abs(u)>1e-9 else v)<0:u,v=-u,-v
                d=a[1]*u-a[0]*v
                key=('line',round(u,12),round(v,12),round(d,7))
                lo,hi=sorted(x*u+y*v for x,y in (a,b))
            runs[key].append((lo,hi,name,s['visible']))
    return runs


def _intervals(names,pieces,circular):
    events=defaultdict(list)
    if circular:events.update({0.:[],tau:[]})
    for lo,hi,name,vis in pieces:
        events[lo].append((name,int(vis),1))
        events[hi].append((name,int(vis),-1))
    counts={n:[0,0] for n in names}
    spans=[]
    prev=None
    for p,deltas in sorted(events.items()):
        if prev is not None and p>prev:
            states=tuple('visible' if a else 'hidden' if b else 'absent'
                         for b,a in counts.values())
            if spans and spans[-1][2]==states:spans[-1][1]=p
            else:spans.append([prev,p,states])
        for name,vis,delta in deltas:counts[name][vis]+=delta
        prev=p
    if circular and len(spans)>1 and spans[0][2]==spans[-1][2]:
        spans[0][0]=spans.pop()[0]-tau
    return spans


def _probes(view,spec,data,minimum):
    scale=spec.get('scale',1)
    names=tuple(data)
    unhandled={k for k,(_,unknown) in data.items() if unknown}
    from projected_ellipse import span_length
    for (form,u,v,r,*extras),pieces in sorted(_groups(data).items()):
        arc=form!='line'
        unit=r if arc else 1.
        if extras:unit,phi=extras
        for lo,hi,states in _intervals(names,pieces,arc):
            if len(set(states))==1:continue
            length=span_length(r,unit,lo,hi-lo) if extras else (hi-lo)*unit
            if (not isfinite(length*scale) or length*scale<minimum or length<1.e-4):continue
            # Stay off projected vertices. The measurement is along the
            # circumference for an arc and along the actual line otherwise.
            margin=min(.12*(hi-lo),.5/(unit*scale))
            l,h=lo+margin,hi-margin
            if extras:
                if unit<=.00002 or r<=unit:continue
                probe=dict(center=[u,v],semi_major=r,semi_minor=unit,rotation_deg=degrees(phi),
                           start_deg=degrees(l%tau),sweep_deg=degrees(h-l))
            elif arc:
                probe=dict(center=[u,v],radius=r,start_deg=degrees(l%tau),sweep_deg=degrees(h-l))
            else:
                probe=dict(a=[l*u-v*r,l*v+u*r],b=[h*u-v*r,h*v+u*r])
            guess={k:(None if k in unhandled and s=='absent' else s) for k,s in zip(names,states)}
            yield view,probe,length*scale,guess


def _pairs(mapping):
    return {pair for pair in combinations(mapping,2)
            if all(mapping[n] for n in pair) and mapping[pair[0]]!=mapping[pair[1]]}


def _read(data,probe):
    result={}
    for k,(edges,other) in data.items():
        v,=compare([dict(probe,id='trace')],edges,other_curves=other)
        actual=v['actual']
        result[k]=('absent' if actual=='missing' else
                   actual if actual in ('visible','hidden') else None)
    return result


def _focus(available,options):
    """Greedy pair coverage, preferring readable, visible spans on ties."""
    unresolved=set(combinations(next(iter(available.values())),2))
    out=[]
    pool=[]
    for seq,(view,probe,size,guess) in enumerate(options):
        gaps=_pairs(guess)
        if gaps:
            pool.append((gaps,'visible' in guess.values(),size,-seq,view,probe))
    while pool and unresolved:
        pos=max(range(len(pool)),key=lambda j:(len(pool[j][0]&unresolved),*pool[j][1:4]))
        gaps,_,size,_,view,probe=pool.pop(pos)
        if not gaps&unresolved:break
        states=_read(available[view],probe)
        gains=unresolved&_pairs(states)
        if not gains:continue
        out.append(dict(view=view,trace=probe,
                        span_on_sheet_mm=round(size,6),predictions=states))
        unresolved-=gains
    return out,[list(p) for p in sorted(unresolved)]

def _conflict(exceptions):
    """Find an irredundant set of contradictory observations for manual rereading.

    Re-reading a single observation can only re-admit a candidate if that
    observation is its sole definite disagreement. Never flip the evidence.
    """
    by_trace=defaultdict(set)
    single=defaultdict(list)
    for k,rows in exceptions.items():
        differences={(r['view'],r['id']) for r in rows if r['status']=='disagrees'}
        for item in sorted(differences):by_trace[item].add(k)
        if len(differences)==1:single[next(iter(differences))].append(k)
    left=set(exceptions)
    keep=[]
    while left:
        tag=max(by_trace,key=lambda p:len(left & by_trace[p]))
        if not left & by_trace[tag]:raise ValueError('缺少能排除候选的证据')
        keep.append(tag)
        left-=by_trace[tag]
    for tag in list(reversed(keep)):
        if set().union(*(by_trace[q] for q in keep if q!=tag))==set(exceptions):
            keep.remove(tag)
    return [dict(view=v,id=i,contradicts=sorted(by_trace[v,i]),sole_mismatch=single[v,i])
            for v,i in keep]


def _resolve(readings,views,minimum):
    names=list(next(iter(readings.values())))
    statuses={}
    exceptions={}
    used=set()
    pending={v:{} for v in views}
    for k in names:
        problems=[]
        for v,spec in views.items():
            checks=spec.get('checks',[])
            edges,other=readings[v][k]
            for r in compare(checks,edges,other_curves=other):
                used.add(r['id'])
                if r['status']=='agrees':continue
                problems.append(dict(view=v,**r))
        states={p['status'] for p in problems}
        statuses[k]='disagrees' if 'disagrees' in states else 'unresolved' if problems else 'agrees' if used else 'unexamined'
        if problems:exceptions[k]=problems
        if statuses[k]!='disagrees':
            for v in views:pending[v][k]=readings[v][k]
    left=list(next(iter(pending.values())))
    selected=left[0] if len(left)==1 and statuses[left[0]]=='agrees' else None
    focus=[];unresolved=[]
    if len(left)>1:
        options=(item for v,spec in views.items() for item in _probes(v,spec,pending[v],minimum))
        focus,unresolved=_focus(pending,options)
        n=0
        for row in focus:
            n+=1
            while f'inspect_{n}' in used:n+=1
            row['trace']['id']=f'inspect_{n}'
    if selected:state='selected'
    elif not left:state='conflict'
    elif focus:state='inspect'
    else:state='review'
    out=dict(state=state,selected=selected,status=statuses,exceptions=exceptions,
                inspect=focus,unseparated=unresolved,remaining=left,
                unsupported={v:{k:n for k,(_,n) in group.items() if n} for v,group in readings.items()})
    if state=='conflict':out['recheck']=_conflict(exceptions)
    return out


def locate(candidates,views,minimum_mm=2.,*,method=None,sources=None):
    """Prune only by supplied linework, testing unknown principal directions together.

    Reuse each camera once per solid. Never choose a different projection
    convention per view or treat the region to be completed as empty.
    """
    from projection_sources import plans,crop
    _settings(views,minimum_mm)
    variants,frames=plans(views,method)
    if (not isinstance(candidates,dict) or len(candidates)*len(variants)<2 or
            any(not isinstance(k,str) or not k.strip() for k in candidates)):
        raise ValueError('至少给出两个同坐标系的结构方案或两种可能的投影方向')
    readings={v:{} for v in views}
    hypotheses={}
    for name,body in candidates.items():
        clean=_encode_edges(body)
        cache={}
        for convention,cameras in variants.items():
            key=name if len(variants)==1 else name+'@'+convention
            if convention:
                hypotheses[key]=dict(model=name,method=convention,
                    directions={v:cameras[v] for v in views if 'placement' in views[v]})
            for view,spec in views.items():
                camera=cameras[view]
                if camera not in cache:
                    cache[camera]=_project(clean,camera,prepared=True)
                edges,other=cache[camera]
                if not spec['hidden']:edges=[s for s in edges if s['visible']]
                readings[view][key]=crop(edges,spec.get('window')),other
    result=_resolve(readings,views,minimum_mm)
    if sources is not None:
        from projection_ink import decide
        result=decide(readings,views,minimum_mm,result,sources)
    if hypotheses:
        result['hypotheses']=hypotheses
        if result['selected']:result['solution']=hypotheses[result['selected']]
    if frames:result['frames']=frames
    return result
