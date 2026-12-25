"""Resolve overlapping arrows at a shared physical shoulder on a rough turning view."""
from math import dist, isfinite

from process_chain import require
from process_rough_stations import _basis, readback


def _ends(data, rows):
    view=data['view']
    k,_,s=_basis(data['proof']['views'][view]['transform'],data.get('axis',0))
    from process_turning_tips import heads as dimensions, strokes, observed_digits
    entries={}
    for row in rows:
        if row.get('view',view)!=view or row['reference'] or 'representative' in row:
            continue
        item,=[d for d in data['display'].values() if d.get('t')==4 and
               d.get('view',view)==view and d['name']==row['name']]
        side=item['arrow']
        heads=sorted(item['dd']['arrows'],key=lambda a:a[k])
        require(side in (0,1,3) and len(heads)==2 and all(len(h)>=9 and
                all(isfinite(x) for x in h[:9]) for h in heads),'轴向尺寸缺少原生端点信息')
        # Normalise only sub-nanometre round-off in sheet coordinates.
        points=[[round(x*1000,9) for x in h[:2]] for h in heads]
        styles=[int(h[8]) for h in heads]
        outside=side
        if side==3:
            observed={int(h[3+k]*(1-2*i)<0) for i,h in enumerate(heads) if styles[i]==1}
            # Both dots already express the joint at either end. For a single
            # dot the other head still reveals the native automatic mode.
            require(len(observed)<=1,'自动箭头两端方向不一致')
            outside=next(iter(observed),None)
        for i,h in enumerate(heads):
            sign=(1-2*i)*(1-2*(outside or 0))
            require(styles[i]!=1 or (abs(h[k+3]-sign)<.0001 and abs(h[4-k])<.0001),
                    '箭头显示方向与尺寸属性不符')
        tails=strokes(points,k,heads,item['dd']['segs'])
        sizes=dimensions(points,outside,[h[6]*1000 for h in heads],tails)
        sizes['digits']=observed_digits(points,k,item)
        entries[row['name']]=dict(sizes,faces=row['faces'][::1 if s>0 else -1],
                                  side=side,styles=styles,value=row['span'])
    return entries


def joints(data, key):
    """Detect only joined, opposing segments, never a shared coordinate alone.

    For a flipped short dimension next to an inside one, both heads occupy
    exactly the same space at the common station, even on a long neighbour.
    """
    proof=readback(data)
    require(proof['complete'],'需先核实各轴向测量面及其尺寸线')
    entries=_ends(data,proof['measurements'])
    requested={}
    matches=[]
    from process_turning_tips import conflicts
    successor={}
    incoming=set()
    for a,p in entries.items():
        for b,q in entries.items():
            if a==b or p['faces'][1]!=q['faces'][0] or dist(p['points'][1],q['points'][0])>.003:
                continue
            require(a not in successor and b not in incoming,'轴向尺寸接点有分支')
            successor[a]=b
            incoming.add(b)
    for name in entries:
        if name in incoming or name not in successor:
            continue
        chain=[name]
        while chain[-1] in successor:
            chain.append(successor[chain[-1]])
        for i,kind in sorted(conflicts([entries[n] for n in chain]).items()):
            a,b=chain[i:i+2]
            p,q=entries[a],entries[b]
            matches.append(dict(left=a,right=b,face=p['faces'][1],point_mm=p['points'][1],reason=kind))
            for n,row,end in ((a,p,1),(b,q,0)):
                styles=requested.setdefault(n,row['styles'][:])
                require(styles[end] in (1,3),'共端已指定其他端点样式')
                styles[end]=3
    jobs=[]
    for name,styles in sorted(requested.items()):
        d=entries[name]
        jobs.append(dict(view=key,name=name,ends=d['points'],styles=styles,
                         arrow_side=d['side'],value=d['value']))
    changes=[j['name'] for j in jobs if entries[j['name']]['styles']!=j['styles']]
    return dict(pairs=matches,jobs=jobs,change=changes,complete=not changes)


def apply_joints(batch, data, key):
    """Use the existing native endpoint writer on a registered working copy."""
    from turret_short import apply_dots
    from turret_proof import take
    from process_rough_radii import fingerprint
    from process_slot_native import _appearance
    batch.api['require_copy'](batch.m)
    batch.read()
    view=batch.b.V[key]
    profile=data['profile']
    model=view.ReferencedDocument
    require(view.GetName2==data['view'] and model is not None and not batch.m.IsOpenedReadOnly
            and view.ReferencedConfiguration==model.ConfigurationManager.ActiveConfiguration.Name==profile['config']
            and fingerprint(model.GetPathName)==profile['model_digest'],'轴向尺寸所属视图、配置或模型不符')
    call=batch.api['call']
    shown={}
    for obj in view.GetAnnotations or ():
        if obj.GetType!=4:
            continue
        row=_appearance(obj,view.GetName2,call)
        row['arrow']=obj.GetSpecificAnnotation.ArrowSide
        shown[str(len(shown))]=row
    from pathlib import Path
    proof=take(batch.m,Path(model.GetPathName),call)
    work=joints(dict(data,display=shown,proof=proof),key)
    count=apply_dots(batch,work['jobs'])
    require(count==len(work['change']),'原生端点状态已变化，需重新读回')
    return dict(written=count,schedule=work)
