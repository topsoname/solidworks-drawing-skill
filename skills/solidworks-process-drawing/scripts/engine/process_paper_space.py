"""Common paper geometry. Each operation specifies its own views and features."""
from math import dist, isfinite
from process_projection import orientation
from process_rough_scale import read_scale
from process_chain import fields, require
from process_slot_layout import _box, _clear


def _size(pair):
    require(isinstance(pair,(list,tuple)) and len(pair)==2 and all(
        type(x) in (int,float) and isfinite(x) and x>0 for x in pair),'缺少图纸实测占位')
    return pair


def _span(box):
    return [box[i+2]-box[i] for i in (0,1)]


def _move(b,x,y):
    return [b[0]+x,b[1]+y,b[2]+x,b[3]+y]


def _pad(b,p):
    return [b[0]-p,b[1]-p,b[2]+p,b[3]+p]


def _cover(boxes):
    return [fn(b[i] for b in boxes) for i,fn in enumerate((min,min,max,max))]


def _template(form):
    fields(form,('paper','frame','field','fixed','line_mm'),('note_space',))
    if 'note_space' in form:
        space=form['note_space']
        fields(space,('size','inset'))
        size=_size(space['size'])
        inset=space['inset']
        require(isinstance(inset,(tuple,list)) and len(inset)==2 and
                all(type(v) in (int,float) and isfinite(v) and 0<=v<size[i]/2
                    for i,v in enumerate(inset)),'原生技术要求的插入点和文字范围不符')
    require(form['paper'] in ('A4','A3','A2','A1','A0'),'未知图幅')
    frame=_box(form['frame'])
    field=_box(form['field'])
    require(_clear(field,frame,()),'视图可用区越过图框')
    for q in form['fixed']:
        require(_clear(_box(q),frame,()),'模板占用区越过图框')
    t=form['line_mm']
    require(type(t) in (int,float) and isfinite(t) and t>0,'请给出轮廓线纸面宽度')
    return form


def _notes(form,block,st):
    """Try the lowest usable right corner first, then the lower left."""
    x,y,u,v=form['frame']
    space=form.get('note_space',dict(size=block,inset=[0.,0.]))
    w,h=_size(space['size'])
    dx,dy=space['inset']
    pad=st['height']
    gap=pad*.35
    for label,left in [('right',u-pad-w),('left',x+pad)]:
        bottom=y+gap
        for a,b,c,d in sorted(form['fixed'],key=lambda q:q[1]):
            if min(c+gap,left+w)>max(a-gap,left) and b-gap<bottom+h and d+gap>bottom:
                bottom=d+gap
        box=[left,bottom,left+w,bottom+h]
        if bottom+h<=(v+form['field'][1])/2 and _clear(box,form['frame'],form['fixed']):
            yield dict(corner=label,box=box,anchor=[left+dx,bottom+h-dy])


def _legal_x(interval,boxes,y,obstacles):
    """Subtract open forbidden translations so that a shared margin is counted once."""
    spans=[interval] if interval[0]<=interval[1] else []
    for left,bottom,right,top in obstacles:
        for a,b,c,d in boxes:
            if b+y>=top or d+y<=bottom:
                continue
            low,high=left-c,right-a
            free=[]
            for u,v in spans:
                if v<=low or u>=high:
                    free.append((u,v))
                else:
                    if u<=low:free.append((u,low))
                    if v>=high:free.append((high,v))
            spans=free
            if not spans:
                return []
    return spans


def _clip(value,low,high):
    return min(max(low,value),high)


def _preference(plans):
    """Keep scale priority and the lower right. Compare equivalent pairs only.

    If reserving a right-hand column leaves more empty width there than
    beside and between both views together, try the other free corner. This
    is a drawing-space tie break, not a manufacturing constraint.
    """
    chosen=plans[0]
    area=chosen['spacing']['horizontal']
    result=dict(index=0,reason='first_fit')
    if chosen['notes']['corner']!='right' or len(area)!=3 or area[-1]<=sum(area[:-1]):
        return result
    for index,other in enumerate(plans[1:],1):
        if (chosen['paper'],chosen['title'])!=(other['paper'],other['title']):
            break
        space=other['spacing']['horizontal']
        if (other['notes']['corner']=='left' and len(space)==3 and
                max(space)<max(area) and min(space)>min(area) and
                other['balance']<chosen['balance']):
            return dict(index=index,reason='right_column_exceeds_other_gaps',
                        right=area,left=space)
    return result


def _gap_positions(a,b,left,right,first,second,minimum):
    """Least squares for the three gaps with separate allowed x intervals.

    Positions of the two left envelope edges are bounded by a and b. We
    compare the unconstrained optimum and projections on all five sides.
    """
    l0,l1=a
    r0,r1=b
    step=first+minimum
    if l0>l1 or r0>r1 or l0+step>r1:
        return
    target=(right-left-first-second)/3.
    pairs={(left+target,right-target-second)}
    for p in (l0,l1):
        q=_clip((right-second+p+first)/2,max(r0,p+step),r1)
        pairs.add((p,q))
    for q in (r0,r1):
        p=_clip((left+q-first)/2,l0,min(l1,q-step))
        pairs.add((p,q))
    lo,hi=max(l0,r0-step),min(l1,r1-step)
    if lo<=hi:
        p=_clip((left+right-second-step)/2,lo,hi)
        pairs.add((p,p+step))
    for p,q in sorted(pairs):
        if l0<=p<=l1 and r0<=q<=r1 and q-p>=step-1.e-8:
            gap=[p-left,q-p-first,right-second-q]
            yield sum((v-target)**2 for v in gap),p,q,gap


def aligned_pair(groups,form,note,st):
    """Translate two sets of paper boxes without disturbing their common height.

    Each set uses the same horizontal reference centre y=0. Include all
    dimension and symbol boxes, even those beyond the model silhouettes.
    """
    l,b,r,t=form['field']
    w,h=r-l,t-b
    outer=[_cover(q)for q in groups]
    limits=_cover(outer)
    widths=[_span(q)[0]for q in outer]
    if sum(widths)+st['first']>w or _span(limits)[1]>h:
        return
    low,high=b-limits[1],t-limits[3]
    middle=(low+high)/2
    obstacles=[_pad(q,st['height']*.35)for q in form['fixed']+[note['box']]]
    normalized=[[_move(box,-ext[0],0.)for box in group]for group,ext in zip(groups,outer)]
    ys={low,high,middle}
    for _,a,_,z in obstacles:
        for group in groups:
            for rect in group:
                for v in (a-rect[3],z-rect[1]):
                    if low<=v<=high:ys.add(v)
    slack_y=high-low
    placed=set()
    for y in sorted(ys,key=lambda v:(abs(middle-v),v)):
        first,second=[_legal_x((l,r-size),group,y,obstacles)
                      for size,group in zip(widths,normalized)]
        for a in first:
            for c in second:
                for cost,x,u,gaps in _gap_positions(a,c,l,r,*widths,st['first']):
                    if (x,u) in placed:continue
                    placed.add((x,u))
                    offsets=[x-outer[0][0],u-outer[1][0]]
                    # Once both x positions are known, the true vertical
                    # free run can end at the notes below one thin view.
                    # Balance above and below in that run, not against the
                    # unused space hidden behind a local obstruction.
                    transpose=lambda q:[q[1],q[0],q[3],q[2]]
                    fixed=[transpose(q) for q in obstacles]
                    boxes=[transpose(_move(box,d,0.)) for d,group in zip(offsets,groups)for box in group]
                    runs=_legal_x((low,high),boxes,0.,fixed)
                    for bottom,top in runs:
                        center=(top+bottom)/2
                        # Compare all five margins in the same paper units.
                        # Moving above a note shortens both balanced margins
                        # by half the vertical travel lost to the obstruction.
                        blocked=slack_y-(top-bottom)
                        quality=(cost+2*(blocked/2)**2)/(w*w+h*h)
                        yield dict(balance=quality,
                                   shifts=[[v,center]for v in offsets],
                                   spacing=dict(horizontal=gaps,top=high-center,bottom=center-low,
                                                clear_above=top-center,clear_below=center-bottom),notes=note)


def verify_paper(plan,*,paper,sheet,title,views,notes,caption=None):
    """Require actual alignment, ancestry, direction, scale and paper anchors.

    Expects a list in the same parent / section order as the plan. The caller
    independently tests the live attachment, content, witness paths and ink.
    """
    require(isinstance(views,list) and len(views)==len(plan['views']),'可见原生视图数改变')
    current={v['name']:v for v in views}
    require(len(current)==len(views),'原生视图名称重复')
    result=read_scale(plan['ratio'],sheet=sheet,title=title,views=current)
    issues=result['checkpoints']
    if plan['paper']!=paper:
        issues.append(dict(kind='paper',required=plan['paper'],observed=paper))
    def point(label,a,b,name=''):
        if not (isinstance(a,(list,tuple)) and len(a)==2 and
                all(type(w) in (int,float) and isfinite(w) for w in a) and dist(a,b)<.003):
            issues.append(dict(kind=label,observed=a,required=b,view=name))
    for expected,actual in zip(plan['views'],views):
        name=actual['name']
        matrix=actual['matrix']
        k=expected['kind']
        typ,alignment={'section':(2,2),'end':(7,1),'main':(7,int(len(views)>1)),
                       'projected':(4,2)}[k]
        parent=views[0]['name'] if k in ('section','projected') else None
        if actual['visible'] is not True:
            issues.append(dict(kind='hidden_view',view=name,observed=actual['visible']))
        if actual['type']!=typ or actual['alignment']!=alignment or actual['parent']!=parent:
            issues.append(dict(kind='projection_relation',view=name,required_type=typ,
                               parent=parent,alignment=alignment,observed={
                                   k:actual[k] for k in ('type','parent','alignment')}))
        try:
            orientation(k,matrix,expected['basis'])
        except ValueError as exc:
            issues.append(dict(kind='view_direction',view=name,detail=str(exc)))
        point('origin',[1000*v for v in matrix[9:11]],expected['origin_mm'],name)
        if 'center_mm' in expected:
            point('projection_center',actual.get('position'),expected['center_mm'],name)
    point('technical_notes',notes,plan['notes']['anchor'])
    if plan['caption'] is not None:
        point('section_caption',caption,plan['caption']['anchor'],views[-1]['name'])
    elif caption is not None:
        issues.append(dict(kind='unneeded_section_caption'))
    return dict(result,complete=not issues,approved=False,released=False)


def review_request(data,planner):
    """Plan from a current profile. Optional readings check one exact candidate."""
    failure=dict(status='hold',complete=False,released=False,approved=False,checkpoints=[])
    try:
        require(isinstance(data,dict),'需要工艺图幅请求')
        request=dict(data)
        compare='observed' in request or 'index' in request
        if compare:
            require('observed' in request and 'index' in request,'复核必须同时指定所选方案序号和原生读数')
            readings=request.pop('observed')
            index=request.pop('index')
        trial=planner(request)
        if not compare or not trial['complete']:
            return trial
        require(type(index)is int and 0<=index<len(trial['plans']),'未找到已选方案')
        fields(readings,('paper','sheet','title','views','notes'),('caption',))
        require(isinstance(readings['views'],list),'缺少视图实测数据')
        for row in readings['views']:
            fields(row,('name','type','alignment','parent','scale','visible','matrix'),
                   ('position','box','ratio'))
            require(type(row['type'])is int and type(row['alignment'])is int,'原生视图类型或对齐方式无效')
        plan=trial['plans'][index]
        check=verify_paper(plan,**readings)
        return dict(check,index=index,plan=plan,status='review_only' if check['complete'] else 'hold')
    except (TypeError,ValueError,KeyError,IndexError,OverflowError,ZeroDivisionError) as exc:
        failure['checkpoints'].append(dict(kind='paper_input',detail=str(exc)))
        return failure
