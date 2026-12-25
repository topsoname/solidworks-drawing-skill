"""Construct independent counterexamples for complete orthographic view sets.

Only supplied strokes are observations. A positive answer needs one solid
and two visibility calculations. Search failure cannot certify an impossible
object. A second witness must differ in material, not just edge subdivision.
"""
from html import escape
import re
from projection_frame import AXES
from projection_intervals import number
from projection_witnesses import search,_enabled
from view_envelope import prepare


def _distinct(found):
    from axial_verify import _common
    if not found:return []
    first=found[0]
    a=first['proof']['volume_mm3']
    for obj in found[1:]:
        b=obj['proof']['volume_mm3']
        bound=1.e-8*max(1.,a,b)
        if abs(a-b)<=bound:
            try:shared=_common(first['shape'],obj['shape'])
            except (RuntimeError,ValueError):continue
            if not 0<shared<min(a,b)-bound:continue
        return [first,obj]
    return [first]


def _try_envelope(given,eps,reading):
    """Try a slotted wedge implied by two intersecting outlines.

    Check *all* observed strokes, not just the outlines. Keep the closest
    failed projection to locate a possible discrepancy, never to eliminate
    an option. Candidate construction and error reporting use different
    sources when there is a raster.
    """
    from projection_shadow import independent
    from view_envelope import candidates,check
    if reading is None:
        source=given
    else:
        source=reading['observed']
        eps=reading['fit']['residual_tolerance_px']
    natural={v:dict(lines=data) for v,data in source.items()}
    guesses,_=candidates(given,eps,first=True)
    nearest=None
    for count,m in enumerate(guesses,1):
        discrepancy=check(m['body'],natural,eps)
        error=sum(ink['length'] for ink in discrepancy.values())
        if error>0:
            if nearest is None or error<nearest[0]:
                nearest=error,m['from_views'],discrepancy,m['body']
            continue
        if m['discrepancy_mm']!=0:continue
        try:m['proof']=independent(m['shape'],natural,eps)
        except (ValueError,RuntimeError,OverflowError):continue
        if reading is not None:
            totals=reading['raw_checks']
            totals.update(envelope_matched=True,checked=totals['checked']+count,
                          matched=totals['matched']+1)
        return [m]
    if reading is not None:
        from sketch_scan import _source_marks
        totals=reading['raw_checks']
        totals.update(envelope_matched=False,checked=totals['checked']+len(guesses))
        if nearest and all(item['discrepancy_mm'] for item in guesses):
            from view_envelope import projection
            error,views,checks,body=nearest
            marks=_source_marks(checks,reading['registration'])
            pictures={v:projection(body,v) for v in dict.fromkeys(q['view'] for q in marks)}
            reading['envelope_trial']=dict(from_views=views,error_length_px=error,
                          source_marks=marks,projected=pictures)
    return []


def _one(given,eps,reading=None):
    if (not isinstance(given,dict) or len(given)!=3 or 'F' not in given or
            any(k not in AXES for k in given) or len({abs(AXES[k][2]) for k in given})!=3):
        raise ValueError('每组给主视图、俯视或仰视图和一个侧视图')
    rows,box=prepare(given,eps)
    if not _enabled(rows):
        raise ValueError('每图至多 24 段直棱，省略虚线或曲边时不能据此判断')
    found=search(rows,eps)
    if reading is not None:
        from sketch_sets import recheck
        found=recheck(found,reading)
    if not found:
        try:found=_try_envelope(given,eps,reading)
        except (RuntimeError,ValueError,OverflowError) as exc:
            if reading is not None:reading['envelope_note']=str(exc)
    parts=_distinct(found)
    if not parts:
        out=dict(status='review',reason='未构造出相容实体')
        from projection_bands import inspect
        for key in rows:
            detail=inspect(rows,key,eps)
            if detail:out.setdefault('bands',{})[key]=detail
        return out,[],None
    out=dict(status='witnessed',proofs=[p['proof'] for p in parts])
    if 'from_views' in parts[0]:out['intersection_of']=parts[0]['from_views']
    if len(parts)>1:
        from projection_choices import locate
        try:
            # Never use an imagined view as another measurement.
            opts={v:dict(hidden=True) for v in AXES if v not in rows}
            more=locate({str(i):m['shape'] for i,m in enumerate(parts,1)},opts)
            out.update(inspect=more['inspect'],unseparated=more['unseparated'])
        except (ValueError,RuntimeError,OverflowError) as exc:
            out['additional_view_note']=str(exc)
    return out,[item['shape'] for item in parts],max(b-a for a,b in box)


def _embed(svg,x,y,index,width,height):
    body=svg.split('>',1)[1].rsplit('</svg>',1)[0]
    body=re.sub(r' id="([^"]+)"',lambda m:' id="plot'+str(index)+'_'+m[1]+'"',body)
    return (f'<svg x="{x:.4f}" y="{y:.4f}" width="{width:.5f}" height="{height:.5f}" '
            f'viewBox="0 0 {width:.5f} {height:.5f}">{body}</svg>')


def _pair(parts,scale):
    """Select ONE camera showing the most different visible creases.

    Register all by the same model origin and colour only intervals absent
    in at least one other view. Neither silhouettes nor occluded edges are
    inferred from the difference in volumes.
    """
    from math import dist,fsum
    from isometric_study import _project,_path,_svg
    from view_envelope import segments,_differences
    best=None
    for z in (1,-1):
        for x,y in ((1,-1),(-1,-1),(1,1),(-1,1)):
            eye=(x,y,z)
            lines=[segments(dict(a=a,b=b,visible=True) for a,b in _project(m,eye,scale))
                   for m in parts]
            if not all(lines):continue
            n=len(lines)
            delta={(i,j):list(_differences(a,b,.01))for i,a in enumerate(lines)
                   for j,b in enumerate(lines) if i!=j}
            marks=[segments(dict(a=t['a'],b=t['b'],visible=True)
                            for j in range(n) if i!=j for t in delta[i,j]) for i in range(n)]
            def length(ts):return fsum(dist(t['a'],t['b']) for t in ts)
            lengths=list(map(length,marks))
            # A conspicuous odd one out should not eclipse another pair
            # that is indistinguishable from this direction.
            pairwise=[length(delta[i,j])+length(delta[j,i])
                      for i in range(n)for j in range(i)]
            score=(sum(lengths)+.35*min(lengths) if n==2
                   else min(pairwise)+.15*fsum(pairwise)/len(pairwise))
            if best is None or score>best[0]+.05:best=score,eye,lines,marks,lengths
    if best is None:raise ValueError('未能绘制轴测轮廓')
    _,eye,lines,marks,lengths=best
    extents=[(min(co),max(co)) for co in zip(*(l[k] for ls in lines for l in ls for k in ('a','b')))]
    dx,dy=(10-a for a,b in extents)
    w,h=(b-a+20 for a,b in extents)
    images=[]
    for ls,mark in zip(lines,marks):
        paths=[[e['a'],e['b']] for e in ls]
        svg=_svg(paths,[],[],[],{},w,h,dx,dy,None)
        delta=''.join(f'<path class="difference" d="{_path([t["a"],t["b"]])}" stroke="#b44117" '
                      'stroke-width=".65"/>' for t in mark)
        images.append((svg.replace('</g></svg>',delta+'</g></svg>'),(w,h)))
    return images,dict(eye=eye,distinct_visible_mm=lengths)


def _sheet(rows,method,unresolved=None,*,heading='三视图复核'):
    from study_views import render
    from isometric_study import render as iso
    pieces=[]
    for key,given,parts,span,result in rows:
        # Same scale for every illustration of the same set.
        scale=min(1.e3,50/span)
        ink,meta=render(parts[0],dict(method=method,views=list(given),scale=scale,centers=False))
        images=[(ink,meta['size_mm'])]
        if len(parts)==2:
            sheets,result['contrast']=_pair(parts,scale)
            images.extend(sheets)
        elif 'registered_inset' in result:
            images.append(result['registered_inset'])
        elif 'axon_style' in result:
            from projection_axon import inset
            images.append(inset(parts[0],result['axon_style'],scale))
        else:
            ink,meta=iso(parts[0],dict(eye=[1,-1,1],scale=scale))
            images.append((ink,meta['paper']))
        pieces.append((key,images,result))
    lengths=[max((images[i][1][0] for _,images,_ in pieces if len(images)>i),default=0.)
             for i in range(max((len(images) for _,images,_ in pieces),default=0))]
    width=max(172.,sum(lengths)+20)
    y=16.
    content=[]
    def title(x,y,word,color='#183349',size=4):
        return f'<text x="{x:.4f}" y="{y:.4f}" font-size="{size}" fill="{color}">{escape(word)}</text>'
    content.append(title(10,10,heading+'   /   '+('第三角法' if method=='third' else '第一角法'),size=5))
    if len(lengths)>2 or any('registered_inset' in r for k,images,r in pieces):
        content.append(title(105,10,'棕色标出有差异的可见棱线','#b44117',4))
    n=0
    for key,images,row in pieces:
        content.append(f'<path d="M10 {y}h{width-20}" stroke="#bfd0db" stroke-width=".38"/>')
        trial='conditional' in row
        if trial:content.append(title(10,y+7,key+'   等分假设，须核对原图','#993517',4.8))
        else:content.append(title(10,y+7,key,'#00675e',5))
        y+=9
        h=max(a[1] for _,a in images)
        x=10.
        for i,(image,(w,d)) in enumerate(images):
            if i:
                eye=row.get('contrast',{}).get('eye',(1,-1,1))
                view=('右' if eye[0]>0 else '左')+('后' if eye[1]>0 else '前')+('上' if eye[2]>0 else '下')
                if 'axon_style' in row:
                    view='正等轴测' if row['axon_style']=='isometric' else '斜二轴测'
                content.append(title(x+5,y-2,('假设实体 ' if trial else '相容实体 ')+str(i)+'    '+view))
            n+=1
            content.append(_embed(image,x+(lengths[i]-w)/2,y+(h-d)/2,n,w,d))
            x+=lengths[i]
        y+=h+3
    if unresolved:
        from sketch_sets import review_rows
        snippets,y=review_rows(unresolved,width,y)
        if not snippets and not pieces:return None
        content.extend(snippets)
    return ('<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 {width:.5f} {y:.5f}" width="{width:.5f}mm" height="{y:.5f}mm" '
            'font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">'
            '<rect width="100%" height="100%" fill="white"/>\n'+'\n'.join(content)+'</svg>')


def solve(job,*,sheet=False,folder=None):
    photos=None
    if isinstance(job,dict) and 'image' in job:
        from sketch_sets import scan,pixel_units
        photos=scan(job,folder)
        groups={name:r.get('given') for name,r in photos.items()}
    else:
        if not isinstance(job,dict) or set(job)-{'sets','expect','method','epsilon'}:
            raise ValueError('只传各组三视图、题型、投影法和读图误差')
        groups=job.get('sets')
    if not isinstance(groups,dict) or not 1<=len(groups)<=8:
        raise ValueError('一次处理一至八组独立视图')
    mode=job.get('expect','audit')
    if mode not in ('one_valid','one_invalid','audit') or (mode!='audit' and len(groups)<2):
        raise ValueError('确认是找一项正确、找一项错误还是只核对各组')
    method=job.get('method')
    if (sheet or 'method' in job) and method not in ('first','third'):
        raise ValueError('绘制复核图需要明确第一角法或第三角法')
    eps=number(job.get('epsilon',.001))
    if eps<1.e-6:raise ValueError('读图精度超出适用范围')
    details={}
    illustrations=[]
    for name,given in groups.items():
        if (not isinstance(name,str) or not 1<=len(name)<=14 or name.strip()!=name
                or not name.isprintable()):raise ValueError('每组指定简短可见的名称')
        reading=photos[name] if photos else None
        try:
            if reading and 'pitch_trial' in reading:
                from sketch_sets import mark_trial
                given=reading['pitch_trial']['proposed']
                trial,parts,span=_one(given,eps)
                result=dict(status='review',reason=reading['reason'])
                if parts:
                    trial.pop('status')
                    result.update(conditional=dict(trial,raw=mark_trial(parts,reading)),
                                  reason='仅在假定等距后找到实体，须核对实际等位关系')
            else:
                if reading and 'reason' in reading:raise ValueError(reading['reason'])
                result,parts,span=_one(given,eps,reading)
        except (ValueError,RuntimeError,OverflowError) as exc:
            result,parts=dict(status='review',reason=str(exc)),[]
        if reading:
            result=pixel_units(result)
            result['reading']=reading
        details[name]=result
        if parts:illustrations.append((name,given,parts,span,result))
    yes=[k for k,r in details.items() if r['status']=='witnessed']
    unread=[k for k,r in details.items() if r['status']=='review']
    ambiguous=[k for k,r in details.items() if len(r.get('proofs',()))>1]
    state='review' if unread else 'witnessed'
    report=dict(sets=details,witnessed=yes,review=unread,ambiguous=ambiguous,complete=False)
    if (mode=='one_valid' and len(yes)>1) or (mode=='one_invalid' and not unread):
        state='question_conflict'
        report['hold']=('多组都存在相容实体，不能单选' if mode=='one_valid' else
                        '各组均有相容实体，不能按找错题选一项')
    elif mode!='audit':
        report['note']='未找到相容实体不等于证伪，保留待核项'
    report.update(state=state,expect=mode)
    if photos:
        report.update(units='registered_image_px',method=method)
        tentative=[name for name in details if 'conditional' in details[name]]
        if tentative:report['conditional']=tentative
    marks=details if photos and unread else None
    drawing=_sheet(illustrations,method,marks) if sheet and (illustrations or marks) else None
    if drawing:report['illustrated']=yes+report.get('conditional',[])
    return report,drawing
