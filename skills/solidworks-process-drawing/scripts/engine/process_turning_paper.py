"""Place one longitudinal rough-turning view or an aligned end/section pair.

Only a preliminary paper study. All controls come from the meridian. No estimated
edge or dimension is sent to CAD. Run the native measurement pass after projection.
"""
from math import isfinite
from process_chain import fields, require
from process_projection import frames, vector
from process_rough_contour import trace
from process_rough_scale import choices, fit_rectangles
from process_paper_space import (_clip, _cover, _legal_x, _move, _notes, _pad,
                                 _preference, _size, _span, _template, review_request,
                                 verify_paper)
from process_slot_layout import _clear, style
from process_turning_controls import scheme
from process_turning_layout import arrange


def _estimate(control,scale,sign,st,extent):
    """Use the same chains, arrow sizes and steps as the native projection.

    This pass only needs the side count for each dimension. No fabricated
    model edges, references or measurement targets leave this function.
    """
    ends=control['axial'][0]['ends']
    offset=-scale*sign*ends[int(sign<0)]
    frame=dict(k=0,offset=offset,scale=sign*scale,baseline=0.)
    data=dict(view='',section=control['section'],frame=frame,
              stations=[dict(p,choices=[None,None])for p in control['planes']],
              walls=[dict(w,choices=[None,None])for w in control['diameters']])
    room=[-extent,-extent,extent,extent]
    p=arrange(control,data,dict(frame=room,reserved=[],style=st))
    items=[dict(role=d['role'],text=d['text'],position=d['position_mm'],box=d['envelope'])
           for d in p['dimensions']]
    return dict(body=p['body'],items=items,offset=offset,
                envelope=_cover([p['body']]+[a['box']for a in items]))


def _pack(shape,st,form,note,section):
    """Solve translations at obstacle boundaries and at balanced positions."""
    field=form['field']
    l,b,r,t=field
    w,h=_span(field)
    pad=st['height']*.35
    fixed=form['fixed']+[note['box']]
    obstacles=[_pad(q,pad)for q in fixed]
    body=shape['body']
    span=shape['envelope']
    boxes=[body]+[row['box'] for row in shape['items']]
    width=span[2]-span[0]
    low,high=span[1],span[3]
    cap=None
    parent_width=0.
    if section:
        rad=body[3]
        end_x=rad+st['height']*1.2
        end_y=rad+2*st['height']
        parent_width=2*end_x
        low,high=min(low,-end_y),max(high,end_y)
        cx=(body[0]+body[2])/2
        half=1.5*st['advance']
        tag_y=span[1]-st['height']-pad
        cap=[cx-half,tag_y,cx+half,tag_y+st['height']]
        boxes.append(cap)
    bottom=max(b-low,form['frame'][1]-min(q[1]for q in boxes))
    top=t-high
    left=l-span[0]+(parent_width+st['first'] if section else 0)
    right=r-span[2]
    if top<bottom or right<left:
        return
    desired_y=(top+bottom)/2
    ys={bottom,top,desired_y}
    for _,y,_,v in obstacles:
        for sub in boxes+([[0,-end_y,0,end_y]] if section else []):
            for a in (v-sub[1],y-sub[3]):
                if bottom<=a<=top:
                    ys.add(a)
    target_space=(w-width-parent_width)/(3 if section else 2)
    desired_x=right-target_space
    for y in sorted(ys,key=lambda v:(abs(desired_y-v),v)):
        for lo,hi in _legal_x((left,right),boxes,y,obstacles):
            for x in sorted({_clip(desired_x,lo,hi),lo,hi}):
                ink=[_move(rect,x,y) for rect in boxes]
                if not all(_clear(q,form['frame'],fixed) for q in ink):
                    continue
                outer=_move(span,x,y)
                end=None
                if section:
                    stop=outer[0]-st['first']-end_x
                    centers=_legal_x((l+end_x,stop),[[-end_x,-end_y,end_x,end_y]],y,obstacles)
                    if not centers:
                        continue
                    ex=(l+outer[0])/2
                    pos=min((_clip(ex,u,v)for u,v in centers),key=lambda q:abs(q-ex))
                    end=dict(center=[pos,y],box=[pos-end_x,y-end_y,pos+end_x,y+end_y])
                    blank=[end['box'][0]-l,outer[0]-end['box'][2],r-outer[2]]
                else:
                    blank=[outer[0]-l,r-outer[2]]
                across=sum((s-target_space)**2 for s in blank)/w**2
                vertical=((desired_y-y)/h)**2
                total=across+2*vertical
                caption=None
                if cap:
                    box=_move(cap,x,y)
                    caption=dict(box=box,anchor=[x+cx,box[1]+2*st['advance']])
                yield dict(balance=total,spaces=blank,top=t-high-y,bottom=y+low-b,
                           shift=[x,y],parent=end,caption=caption,envelope=outer,
                           body=_move(body,x,y),notes=note)


def _angles(data,profile):
    ref=data['reference']
    fields(ref,('front','up'),('parent_from',))
    basis=frames(dict(front=ref['front'],up=ref['up']))
    along=basis['F'][0]
    require(along[1]=='XYZ'[profile['axis']],'同类样图的轴向与实际回转轴不对应')
    if profile['has_internal']:
        eye=ref.get('parent_from')
        require(eye in (basis['R'][2],basis['L'][2]),'须指定显示剖切位置的同轴端视方向')
        return basis['F'],basis['R' if eye==along else 'L']
    return basis['F'],None


def _bounds(profile,plan,form):
    """Limit the search using real step widths, the pen and the usable template."""
    d=profile['max_diameter']
    length=plan['maximum_mm']['length']
    size=(length+(d if plan['section'] else 0),d)
    available=_span(form['field'])
    upper=fit_rectangles(size,available)
    # A pair of distinct parallel outlines with a projected separation smaller
    # than their printed stroke cannot have a visible gap between them.
    runs=[r['length'] for r in profile['profile'] if r['kind'] in (4001,4002)]
    lower=form['line_mm']/min(runs)
    for r in profile['profile']:
        if r['kind']==4005:
            lower=max(lower,.2/r['length'])
    return lower,upper


def _present(layout,profile,shape,ratio,form,bases):
    x,y=layout['shift']
    end=layout['parent']
    size=ratio['factor']
    label='section' if end else 'main'
    views=[]
    if end:
        views.append(dict(kind='end',basis=list(bases[1]),axis_point=end['center'],
                          box=end['box'],purpose='section_location'))
    views.append(dict(kind=label,basis=list(bases[0]),axis_point=[shape['offset']+x,y],
                      box=layout['envelope'],purpose='operation_dimensions'))
    if end:
        views[-1].update(parent=0,alignment='horizontal_center')
    origin=list(profile['origin'])
    origin[profile['axis']]=0.
    for view in views:
        view['origin_mm']=[value-size*sum(v*x for v,x in zip(vector(direction),origin))
                           for direction,value in zip(view['basis'][:2],view['axis_point'])]
    return dict(paper=form['paper'],ratio=ratio['ratio'],title=ratio['title'],
                series=ratio['table'],scale=size,views=views,body=layout['body'],
                overhang_mm=5. if end else None,
                notes=layout['notes'],caption=layout['caption'],
                balance=layout['balance'],spacing=dict(horizontal=layout['spaces'],
                    top=layout['top'],bottom=layout['bottom']),
                controls=[dict(role=q['role'],text=q['text'],box=_move(q['box'],x,y),
                     position=[x+q['position'][0],y+q['position'][1]])for q in shape['items']])


def _axis_fit(profile,control,size,sign):
    """Test both ends and all real cylinder spans before a scale becomes a candidate."""
    from process_turning_axis import coverage
    from process_turning_layout import _snap
    def scaled(ends):
        return sorted(_snap(sign*size*v) for v in ends)
    outside=scaled(control['axial'][0]['ends'])
    rows=sorted([dict(face=d['face'],ends=scaled(d['straight'])) for d in control['diameters']],
                key=lambda d:(d['ends'],d['face']))
    joined=not control['section'] and any(v['kind']==4003 for v in profile['profile'])
    extension,nodes=coverage(rows,outside,2.,5.,single=joined)
    start=rows[nodes[0]]['ends'][0]-extension
    end=rows[nodes[-1]]['ends'][1]+extension
    return dict(extension_mm=extension,overhang_mm=[_snap(outside[0]-start),_snap(end-outside[1])],
                faces=[rows[i]['face'] for i in nodes])


def _trial(control,size,st,form,notes,sign):
    shape=_estimate(control,size,sign,st,4*max(_span(form['frame'])))
    candidates=[]
    for note in notes:
        options=_pack(shape,st,form,note,control['section'])
        best=min(options,key=lambda q:q['balance'],default=None)
        if best:
            candidates.append(best)
    return shape,candidates


def paper_plan(data):
    fields(data,('stage','units','profile','station_rule','reference','style','templates'),
           ('use_second_table','notes_mm'))
    require(data['stage']=='rough_turning' and data['units']=='mm','本入口仅处理毫米制粗车工序图')
    profile=trace(data['profile'])
    control=scheme(profile,data['station_rule'])
    basis=_angles(data,profile)
    sign=1 if basis[0][0][0]=='+' else -1
    st=style(data['style'])
    block=_size(data['notes_mm']) if 'notes_mm'in data else None
    forms=data['templates']
    require(isinstance(forms,list) and forms,'缺少工艺图纸模板的可用区')
    require(type(data.get('use_second_table',True))is bool,'需明确是否使用补充比例')
    forms=sorted((_template(f)for f in forms),key=lambda q:-int(q['paper'][1]))
    require(len({q['paper']for q in forms})==len(forms),'同一图幅的模板设置重复')
    log=[]
    result=dict(status='hold',complete=False,released=False,approved=False,
                plans=[],comparison=log,checkpoints=[])
    if 'selection' in control:
        result['selection']=control['selection']
    for form in forms:
        notes=list(_notes(form,block,st))
        if not notes:
            log.append(dict(paper=form['paper'],reason='notes'))
            continue
        low,high=_bounds(profile,control,form)
        scales=choices(low,high,extra=data.get('use_second_table',True))
        if not scales:
            log.append(dict(paper=form['paper'],reason='outline_or_spacing',
                            min_scale=low,max_scale=float(high)))
        for size in scales:
            row=dict(paper=form['paper'],title=size['title'])
            log.append(row)
            try:
                axis=_axis_fit(profile,control,size['factor'],sign)
            except ValueError as exc:
                row.update(reason='axis',detail=str(exc))
                continue
            try:
                shape,layouts=_trial(control,size['factor'],st,form,notes,sign)
            except ValueError as exc:
                row.update(reason='dimension',detail=str(exc))
                continue
            row.update(natural_mm=_span(shape['envelope']))
            if not layouts:
                row['reason']='view_caption_or_dimension_space'
                continue
            row['locations']=[q['notes']['corner'] for q in layouts]
            for place in layouts:
                result['plans'].append(dict(_present(place,profile,shape,size,form,basis),axis=axis))
    if not result['plans']:
        result['checkpoints'].append(dict(kind='paper_fit',detail='所给图幅未能容纳轮廓、标注和技术要求'))
    else:
        result.update(status='plan_only',complete=True,preference=_preference(result['plans']))
    return result


def review_paper(data):
    return review_request(data,paper_plan)
