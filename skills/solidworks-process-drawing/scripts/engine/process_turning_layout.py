"""Place controlled turning dimensions on the measured longitudinal projection.

All outline, witness and arrow calculations use sheet millimetres. A mask of
reserved areas comes from the parent sheet (other views, notes, frame and title).
The chosen positions are proposals. Native display and ink checks remain required.
"""
from math import dist, isfinite
from process_chain import fields, require
from process_slot_layout import style, _pt, _xy, _box, _clear
from process_turning_targets import prepare
from process_turning_widths import printed,width_text
from process_turning_tips import crowded


def _snap(x):
    return round(x,7)


def _uv(frame,x):
    return _snap(frame['offset']+frame['scale']*x)


def _size(value):
    return format(value,'.7f').rstrip('0').rstrip('.')


def _span(source,frame):
    return sorted(_uv(frame,x) for x in source['ends'])


def _footprint(op,st):
    k=op['direction']
    a,b=[p[k] for p in op['tips']]
    height=op['level']
    margin=st['tail'] if op['outside'] else 0.
    pad=st['height']+1
    extra=width_text(op['text'])*st['advance']/2
    x=op['position_mm'][k]
    lo=min(x-extra,a-(margin if op['heads'][0]==1 else 0))
    hi=max(x+extra,b+(margin if op['heads'][1]==1 else 0))
    return list(map(_snap,[lo,height-2,hi,height+pad] if not k else [height-pad,lo,height+2,hi]))


def _record(row,k,pair,level,at,outside,targets,st):
    # Only the freely chosen annotation row is snapped to the resolution
    # of the native readback. Keep measured spans, tips along the
    # dimension and model coordinates unchanged.
    level=round(_snap(level),3)
    label=row.get('prefix','')+('Φ' if row['role']=='diameter' else '')+_size(row['value_mm'])
    op=dict(**row,direction=k,level=_snap(level),position_mm=_xy(_pt(k,at,level)),text=label,
            tips=[_xy(_pt(k,x,level)) for x in pair],heads=[1,1],outside=outside,
            targets=targets)
    op['envelope']=_footprint(op,st)
    return op


def _material(controls,frame):
    spans=[]
    for row in controls['walls']:
        a,b=_span(row,frame)
        lo,hi=sorted(_uv(frame,x) for x in row['straight'])
        spans.append(dict(a=a,b=b,left=lo,right=hi,r=abs(frame['scale'])*row['value_mm']/2,
                          side=row['side'],wall=row))
    return sorted(spans,key=lambda s:(s['a'],s['b']))


def _direction(row,others,ends):
    # Compare the actual length of relevant material a witness would
    # traverse. A through bore can be indicated from either exposed end.
    outer=row['side']=='outer'
    def score(sign):
        edge=row['left' if sign==-1 else 'right']
        distance=abs(edge-ends[sign==1])
        overlap=0.
        for q in others:
            if q is row or q['side']!=row['side']:
                continue
            if (q['r']-row['r'])*(1 if outer else -1)<=-.0001:
                continue
            if sign==-1:
                overlap+=max(0.,min(edge,q['b'])-q['a'])
            else:
                overlap+=max(0.,q['b']-max(edge,q['a']))
        return _snap(overlap),_snap(distance)
    low,high=score(-1),score(1)
    return (-1 if low<=high else 1),low[0]>0 and high[0]>0


def _crosses_slope(row,sign,frame,slants,marked,st):
    """Check if an outside witness would cross a nearby sloping extension."""
    for slope in slants:
        if slope['face'] not in marked:
            continue
        x,r=slope['large']
        d,_=slope['small']
        delta=r*abs(frame['scale'])
        forward=sign*(_uv(frame,x)-row['right' if sign>0 else 'left'])
        if (sign*(d-x)*frame['scale']>0 and 0<row['r']-delta<2*st['height']
                and forward>row['r']-delta):
            return True
    return False


def _ink(sample,st):
    if sample is None:
        return None
    fields(sample,('symbol_mm','leading_mm','trailing_mm'))
    width=sample['symbol_mm']
    lead=sample['leading_mm']
    tails=sample['trailing_mm']
    require(isinstance(tails,dict) and all(isinstance(k,str) and len(k)==1 and
            k in '0123456789' for k in tails) and
            all(type(q) in (int,float) and isfinite(q) for q in (width,lead,*tails.values()))
            and 0<width<=2*st['height'] and 0<=lead<width/2 and
            all(0<=t<st['advance']/2 for t in tails.values()),'直径符号实测字宽与笔画留白无效')
    return sample


def _diameters(projection,material,ends,st,preferred,marked=(),calibration=None,sets=()):
    from process_diameter_groups import placed
    from process_chamfer_groups import quantity_prefix
    frame=projection['frame']
    k=1-frame['k']
    mid=frame['baseline']
    groups={-1:[],1:[]}
    ordered=[]
    local_ink={}
    for row,fixed in placed(material,sets,ends,_direction):
        if fixed is not None:
            groups[fixed].append(row)
            continue
        sign,between=_direction(row,material,ends)
        # For a long, recessed journal the shortest path is often across
        # the part itself. Section hatching is excluded from this choice.
        local=(between and not projection['section'] and row['side']=='outer'
               and row['right']-row['left']>=2.5*st['first'])
        if local:
            width=(1+len(_size(row['wall']['value_mm'])))*st['advance']
            displacement=max(st['step']+.5,width/2+1.5)
            local=displacement+width/2+st['arrow']+.5<=row['r']
        # Where a diameter witness would run through a chamfer leader,
        # compare the real width of the land and the gap between an arrow
        # base and the axis. Centre the text in that gap, never on the axis.
        if (not local and marked and row['side']=='outer' and not projection['section'] and
                row['a']>ends[0]+.01 and row['b']<ends[1]-.01 and
                row['right']-row['left']>=2*(st['height']+st['advance']/2+.65) and
                _crosses_slope(row,sign,frame,projection.get('slants',()),marked,st)):
            digits=_size(row['wall']['value_mm'])
            lead=tail=0.
            symbol=max(2*st['advance'],st['height'])
            if calibration:
                lead=calibration['leading_mm']
                symbol=calibration['symbol_mm']
                tail=calibration['trailing_mm'].get(digits[-1],0.)
            width=len(digits)*st['advance']+symbol-lead-tail
            room=row['r']-st['arrow']
            if room-width>=.25*st['height']:
                u=(row['left']+row['right'])/2
                loc=mid+(room+tail-lead)/2
                if calibration:
                    local_ink[row['wall']['face']]=dict(symbol_mm=symbol,leading_mm=lead,
                        trailing_mm=tail,clearance_mm=_snap((room-width)/2),baseline=mid)
                ordered.append((row,sign,u,loc,True))
                continue
        if local:
            u=(row['a']+row['b'])/2
            rim=-1 if u-row['left'] <= row['right']-u else 1
            ordered.append((row,rim,u,mid+displacement,True))
        else:
            if len(material)==1:
                sign=preferred
            groups[sign].append(row)
    for sign,group in groups.items():
        first=st['first']
        # A short counterbore leaves its root almost at the end. Only
        # reserve leader space on that side, leaving the other stack tight.
        if any(r['wall'].get('function')=='end_recess' and
               r['b']-r['a']<2*st['height'] and
               abs(r['b' if sign>0 else 'a']-ends[sign==1])<.001 for r in group):
            first=max(first,st['arrow']+2*st['advance']+.4*st['height'])
        origin=ends[sign==1]+sign*first
        for j,row in enumerate(sorted(group,key=lambda q:q['r'])):
            u=origin+sign*j*st['step']
            ordered.append((row,sign,u,mid,False))
    for row,sign,u,loc,central in ordered:
        a=row['wall']
        diameter=a['value_mm']
        refs=a['choices']
        if not projection['section']:
            refs=[refs[int((sign>0)==(frame['scale']>0))]]
        r=row['r']
        group=row.get('diameter_group')
        prefix=quantity_prefix(group['quantity']) if group else ''
        width=(1+len(prefix)+len(_size(diameter)))*st['advance']
        if prefix:
            symbol=calibration['symbol_mm'] if calibration else max(st['height'],2*st['advance'])
            width+=symbol-st['advance']
        ext=crowded(2*r,width,st['arrow'],st['height'])
        # A neighbouring larger diameter sends its witness back through
        # this outer arrow. Keep the number above the dimension line and
        # use the inside pair when tips and letters each fit their band.
        hit=ext and not central and any(not local and s==sign and
                (pos-u)*sign>0 and .003<other['r']-r<st['arrow']+.15
                for other,s,pos,_,local in ordered)
        inward=hit and 2*r>=max(2*st['arrow']+.30,width+.8)
        if inward:
            ext=False
        if ext and 2*r<width+.8:
            loc=mid+r+st['tail']+width/2+st['advance']/2
        record={key:a[key] for key in ('face','value_mm','side','ends','straight')}
        record.update(role='diameter',zone='middle' if central else 'low' if sign==-1 else 'high')
        if inward:
            record['avoid_witness']=True
        if group:
            record.update(members=group['faces'],relation=group['kind'],prefix=prefix)
        if a['face'] in local_ink:
            record['diameter_ink']=local_ink[a['face']]
        yield _record(record,k,[mid-r,mid+r],u,loc,ext,refs,st)


def _chains(plan,frame):
    groups=[]
    for d in plan['axial']:
        if d['role']=='overall':
            continue
        for g in groups:
            if (d['role']=='shoulder' and g[-1]['group']==d['group']
                    and g[-1]['target']==d['origin']):
                g.append(d)
                break
        else:
            groups.append([d])
    groups.sort(key=lambda g:(g[0]['role'] in ('depth','bore_station'),max(d['value_mm'] for d in g) if len(g)==1 else 0.))
    return groups+[[plan['axial'][0]]]


def _station(controls):
    return {s['face']:s for s in controls['stations']}


def _inner_span(d,stations,material,f,st):
    """Free radial band along the entire measured bore, including its mouth.

    Only actual inner walls may establish the free span. A station on the
    opposite end of a blind floor cannot use paper occupied by material.
    """
    if d['role'] not in ('depth','bore_station'):
        return 0.
    a,b=_span(d,f)
    x=a
    radii=[]
    for row in material:
        if row['side']!='inner' or row['b']<=a+.0001 or row['a']>=b-.0001:
            continue
        if row['a']>x+.0001:
            return 0.
        radii.append(row['r'])
        x=max(x,row['b'])
    if not radii or x<b-.0001:
        return 0.
    target=stations[d['target']]
    if target['outside']>0:
        radii.append(target['outside']*abs(f['scale']))
    return min(radii)


def _inside(group,stations,material,f,st,free,blocked,rings,occupied):
    if len(group)!=1:
        return
    d=group[0]
    radius=_inner_span(d,stations,material,f,st)
    if radius<=0:
        return
    k=f['k']
    mid=f['baseline']
    h=st['height']
    # The normal reading band of an externalised number is still adjacent
    # to the dimension line. Its actual printed ink must clear the centreline.
    a,b=_span(d,f)
    start=_uv(f,stations[d['origin']]['coordinate'])
    left=start==a
    width=width_text(_size(d['value_mm']))*st['advance']
    # Keep a small internal recess directly aligned with its end and floor.
    # The arrow tails go outside. The number sits above the tail at the mouth.
    external_text=b-a < width+h
    sign0=-1 if external_text else 1
    gap=max(.45,st.get('arrow_width',st['arrow']/4)*.6)
    for sign in (sign0,-sign0):
        lo,hi=(h+gap,radius-gap) if sign<0 else (gap,radius-h-gap)
        if lo>hi:
            continue
        for dist_mm in ((lo+hi)/2,lo+.25*(hi-lo),lo+.75*(hi-lo),lo,hi):
            level=mid+sign*dist_mm
            side=-1 if left else 1
            op=_line(d,stations,f,sign,level,st,side)
            if crowded(b-a,width,st['arrow'],st['height']):
                op['outside']=True
            if external_text:
                at=start+side*(width/2+max(.48*h,.45*st['arrow']))
                op['position_mm'][k]=_snap(at)
                op['outside']=True
            op['zone']='cavity'
            op['radius_mm']=_snap(radius)
            op['envelope']=_footprint(op,st)
            if not _clear(op['envelope'],free,blocked+occupied):
                continue
            if external_text:
                low=at-width/2
                high=at+width/2
                if any(low-gap<r['level']<high+gap and
                       r['tips'][0][1-k]-gap<level+h and
                       r['tips'][1][1-k]+gap>level for r in rings):
                    continue
            return op


def _joined(g,st):
    from process_turning_tips import conflicts,heads,digits
    for a,b in zip(g,g[1:]):
        require(dist(a['tips'][1],b['tips'][0])<.003 and len(set(a['faces'])&set(b['faces']))==1,
                '并非同一轴肩上的连续尺寸')
    rows=[heads(p['tips'],p['outside'],[st['arrow']]*2,[st['tail']]*2) for p in g]
    for p,row in zip(g,rows):
        k=p['direction']
        row['digits']=digits(p['tips'],k,p['text'],p['position_mm'][k],st['advance'])
    for j in conflicts(rows):
        for row,i in ((g[j],1),(g[j+1],0)):
            row['heads'][i]=3
            row['envelope']=_footprint(row,st)

def _line(d,stations,f,direction,level,st,location):
    k=f['k']
    sides=sorted(d['faces'],key=lambda face:_uv(f,stations[face]['coordinate']))
    targets=[]
    for i in sides:
        options=stations[i]['choices']
        targets.append(options[0 if direction==-1 else -1])
    a,b=_span(d,f)
    width=st['advance']*width_text(d.get('prefix','')+_size(d['value_mm']))
    outside=b-a < 2*st['arrow']+width
    at=(a+b)/2
    if b-a<width+.8:
        require(location!=0,'相邻窄段数字需向链端移出，或放大比例')
        at=(a if location<0 else b)+location*(st['tail']+width/2+st['advance']/2)
        outside=True
    return _record(dict(d,shift=0.),k,[a,b],level,at,outside,targets,st)


def _group(g,stations,f,st,sign,level):
    sorted_rows=sorted(g,key=lambda r:_span(r,f)[0])
    result=[]
    for i,d in enumerate(sorted_rows):
        if len(g)==1:
            x=_uv(f,stations[d['origin']]['coordinate'])
            y=_uv(f,stations[d['target']]['coordinate'])
            location=-1 if x<y else 1
        else:
            location=-1 if i==0 else 1 if i==len(g)-1 else 0
        result.append(_line(d,stations,f,sign,level,st,location))
    # Resolve native joints first. A shared dot may already have freed
    # enough space for the other arrow. Flipping a pair can affect both
    # neighbours, so re-evaluate all joints until no inside pair is crowded.
    for attempt in range(len(result)+1):
        for p in result:
            p['heads']=[1,1]
            p['envelope']=_footprint(p,st)
        _joined(result,st)
        cramped=[p for p in result if not p['outside'] and
                 crowded(dist(*p['tips']),width_text(p['text'])*st['advance'],
                         st['arrow'],st['height'],p['heads'],st.get('arrow_width'))]
        if not cramped:
            return result
        for p in cramped:
            p['outside']=True
    raise ValueError('箭头方向未能稳定')


def _limits(objs,k):
    return (min(q['envelope'][k] for q in objs),max(q['envelope'][k+2] for q in objs))


def _distance(a,b):
    return max(b[0]-a[1],a[0]-b[1])


def _reach(group,stations,f,material,st,section,interval):
    scale=abs(f['scale'])
    local=max(stations[i]['outside']*scale for d in group for i in d['faces'])
    walls=[r for r in material if r['side']=='outer']
    full=max(r['r'] for r in walls)
    for r in walls:
        if _distance((r['a'],r['b']),interval)<.001:
            local=max(local,r['r'])
    lower=local+st['height']+.75
    if not section:
        return max(full-st['height']-1.5,local+st['step']),lower
    if group[0]['role'] in ('depth','bore_station'):
        return max(full-st['height'],local+st['step']),lower
    # A short step alongside a large flange can use the recess in the outline.
    lane=(full-local)/2
    if group[0]['role']=='shoulder' and lane>=st['height']+.75:
        # In a deep step, leave the line just below the flange top. An
        # isolated half-depth row can leave a large break in a single stack.
        below_flange=full-.55*st['height']
        return min(local+st['first'],below_flange),lower
    return local+st['step'],lower


def _bands(groups,projection,material,st,free,blocked,reverse,extra=0.,rings=()):
    f=projection['frame']
    k=f['k']
    baseline=f['baseline']
    section=projection['section']
    stations=_station(projection)
    first=(1 if section else -1)*reverse
    levels=[]
    denied=[]
    occupied=[]
    for rows in groups:
        kind=rows[0]['role']
        cavity=_inside(rows,stations,material,f,st,free,blocked,rings,occupied)
        if cavity is not None:
            occupied.append(cavity['envelope'])
            yield cavity
            continue
        for sign in (first,-first):
            sample=_group(rows,stations,f,st,sign,baseline)
            span=_limits(sample,k)
            reach,lower=_reach(rows,stations,f,material,st,section,span)
            aligned=[]
            for side,amount,near in levels:
                if sign!=side:
                    continue
                if _distance(span,near)<.65 or kind=='overall':
                    lower=max(lower,amount+st['step'])
                else:
                    aligned.append(amount)
            reach=max(reach+extra,lower)
            options=[a for a in aligned if lower<=a<=reach+st['step']/2]
            for distance in options+[reach,reach-.3*st['height'],reach+.3*st['height'],lower,
                                     reach+st['step']]:
                if distance<lower-.0001:
                    continue
                op=_group(rows,stations,f,st,sign,baseline+sign*distance)
                if all(_clear(o['envelope'],free,blocked) for o in op):
                    levels.append((sign,distance,span))
                    yield from op
                    break
            else:
                denied.append(dict(role=kind,side=sign,position=op[0]['position_mm']))
                continue
            break
        else:
            raise ValueError('轴向尺寸已到图框或留用区，需重新排布视图或调整比例。'+str(denied[-2:]))


def _envelope(rows):
    boxes=[r['envelope'] for r in rows]
    return [min(b[0] for b in boxes),min(b[1] for b in boxes),
            max(b[2] for b in boxes),max(b[3] for b in boxes)]


def _slope_room(source,rows,style,free,blocked,groups):
    """Choose the chain side using the full legend and real axial witnesses."""
    from process_chamfer_groups import quantity_prefix
    frame=source['frame']
    k=frame['k']
    scale=frame['scale']
    h=style['height']
    slants={q['face']:q for q in source['slants']}
    if groups is None:
        groups=[[f]for f in slants]
    witnesses=[(o['level'],tip[k]) for o in rows if o['direction']==k for tip in o['tips']]
    solids=[_pt(k,s['left'],frame['baseline']-s['r'])+_pt(k,s['right'],frame['baseline']+s['r'])
            for s in _material(source,frame)]
    def cost(step,prefix):
        u,r=step['large']
        v,s=step['small']
        side=1 if (v-u)*scale>0 else -1
        anchor=_pt(k,_uv(frame,u),frame['baseline']+side*r*abs(scale))
        dx,dy=_pt(k,-side,side)
        w=len(prefix+'C'+_size(r-s))*style['advance']
        for rise in (1.5,1.,2.):
            tip=[a+b*rise*h for a,b in zip(anchor,(dx,dy))]
            x=tip[0]+dx*(w/2+.2*h)
            box=[x-w/2,tip[1]-.32,x+w/2,tip[1]+h+.6]
            if not _clear(box,free,blocked+solids):
                continue
            margin=min((max(box[0]-b[2],b[0]-box[2],box[1]-b[3],b[1]-box[3])
                        for b in (o['envelope'] for o in rows)),default=h)
            # At this stage the true witness will run between the material
            # and the axial measure. Reserve its path beside the shelf.
            paths=set(x for level,x in witnesses if side*(level-anchor[1-k])>0 and
                      side*(level-box[1-k])>0)
            gap=min((max(box[k]-x,x-box[k+2]) for x in paths),default=h)
            corridor=sum(min(anchor[k],box[k])-.1<=x<=max(anchor[k],box[k+2])+.1 for x in paths)
            clearance=min(margin,gap)
            yield int(clearance<.25*h),max(.6*h-clearance,0.)+.5*h*corridor+h*abs(rise-1.5)
    bad=0
    near=0.
    for faces in groups:
        prefix=quantity_prefix(len(faces))
        fail,penalty=min((q for f in faces for q in cost(slants[f],prefix)),default=(1,4*h))
        bad+=fail
        near+=penalty
    return bad,round(near,4)


def arrange(plan,projection,paper):
    """Try a shorter reading path without changing a single control edge."""
    groups=plan.get('width_groups',())
    if groups:
        labels=list(printed(plan['axial'],groups))
        try:
            preview=_arrange(dict(plan,axial=labels),projection,paper)
        except ValueError as exc:
            # In particular, two narrow intervals may fit separately
            # where the quantity and the width cannot fit in one row.
            full=_arrange(plan,projection,paper)
            return dict(full,width_layout='individual',width_reason=str(exc))
        return dict(preview,width_layout='grouped',width_groups=groups)
    return _arrange(plan,projection,paper)


def _arrange(plan,projection,paper):
    """All placements use the actual model edges obtained in this projection."""
    fields(paper,('frame','reserved','style'),('bevel_shelves','diameter_ink'))
    st=style(paper['style'])
    calibration=_ink(paper.get('diameter_ink'),st)
    free=_box(paper['frame'])
    blocked=[_box(q) for q in paper['reserved']]
    frame=projection['frame']
    k=frame['k']
    mid=frame['baseline']
    material=_material(projection,frame)
    radius=max(q['r'] for q in material)
    ends=[min(q['a'] for q in material),max(q['b'] for q in material)]
    body=_pt(k,ends[0],mid-radius)+_pt(k,ends[1],mid+radius)
    require(_clear(body,free,blocked),'当前工序投影未避开边界或留用区')
    groups=_chains(plan,frame)
    denied=[]
    compare=bool(projection.get('slants')) and paper.get('bevel_shelves')!=[]
    alternatives=[]
    gaps=(0.,.5*st['step']) if compare else (0.,)
    trials=((s,e) for e in gaps for s in (1,-1))
    for switch,extra in trials:
        try:
            marked={i for row in paper.get('bevel_shelves',())for i in row}
            rings=list(_diameters(projection,material,ends,st,-switch,marked,calibration,
                                    plan.get('diameter_groups',())))
            require(all(_clear(o['envelope'],free,blocked) for o in rings),
                    '直径标注与可用范围冲突')
            lengths=list(_bands(groups,projection,material,st,free,blocked,switch,extra,rings))
            rows=rings+lengths
            placed=sorted(f for op in rings for f in op.get('members',[op['face']]))
            require(len(lengths)==len(plan['axial']) and placed==sorted(d['face'] for d in
                    plan['diameters']),'未布置全部本序控制量')
            candidate=dict(view=projection['view'],section=projection['section'],axis=k,scale=abs(frame['scale']),
                           body=list(map(_snap,body)),envelope=_envelope(rows),dimensions=rows,
                           frame=free,style=st)
            if 'selection' in plan:
                candidate['selection']=plan['selection']
            counts=[sum(d.get('zone')!='cavity' and (d['level']-mid)*sign>0 for d in lengths)
                    for sign in (-1,1)]
            candidate['axial_sides']=dict(low=counts[0],high=counts[1],
                internal=len(lengths)-sum(counts),split=bool(min(counts)))
            if not compare and not min(counts):
                return candidate
            bad,near=(_slope_room(projection,rows,st,free,blocked,paper.get('bevel_shelves'))
                      if compare else (0,0.))
            alternatives.append(((bad,min(counts),near+.35*extra),candidate))
        except ValueError as exc:
            denied.append(str(exc))
    if alternatives:
        return min(alternatives,key=lambda item:item[0])[1]
    raise ValueError(denied[0])


def proposed(data):
    fields(data,('stage','units','profile','station_rule','view','scene','paper'))
    plan,targets=prepare({key:v for key,v in data.items() if key!='paper'})
    return arrange(plan,targets,data['paper'])
