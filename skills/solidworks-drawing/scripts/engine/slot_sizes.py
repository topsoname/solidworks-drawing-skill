"""Plan true slot widths, end-center distances, outside lengths and slot pitches.

Selections identify real end faces of closed slots or independent rounded ends. The
intermediate native objects are never accepted from a JSON action.
"""
from collections import defaultdict
from math import dist, isfinite

from association_guard import require
from bore_actions import Measurement
from feature_views import _camera, _ok, place_span, _rank
from size_limits import member_spec, specification
import slot_features as sf

_EPS=.00021


def _choices(data,scan,actions):
    from shop_rules import face_key
    wanted=[(ix,it) for ix,it in enumerate(actions) if it['kind']=='slot']
    if not wanted:return {}
    ff={f['j']:f for f in scan.faces}
    by=defaultdict(list)
    for i,f in ff.items():by[face_key(f)].append(i)
    slots={frozenset(t['ends']):t for t in sf.find(ff,scan.bores) if len(t['ends']) in (1,2)}
    index=list(sf._index(data))
    def resolve(ends,count):
        require(isinstance(ends,(list,tuple)) and len(ends)==count and
                all(isinstance(k,str) and len(by[k])==1 for k in ends),
                '按本件唯一的半圆端面指定槽或圆头')
        t=slots.get(frozenset(by[k][0] for k in ends))
        require(t and len(t['ends'])==count and all(_ok(ff[i],'location') for i in t['ends']+t['flanks']),
                '端面不属于指定的圆头或长圆槽，或不在已确认的加工范围内')
        return t
    wants={}
    for ix,op in wanted:
        measure=op.get('measure')
        require(measure in ('width','overall','arc_pitch','pitch','end_pitch'),'请选择槽宽、总长、端距、两槽中心距或两个独立圆头的中心距')
        fields={'kind','id','ends','view','measure','xy','value','spec'}
        count=2
        if measure=='end_pitch':
            keys=op.get('ends')
            require(isinstance(keys,(list,tuple)) and len(keys)==2,'两独立圆头各给一个端面')
            count=1
            group=[[k]for k in keys]
        elif measure=='pitch':
            fields.add('other')
            group=[op.get('ends'),op.get('other')]
        else:
            fields.add('same_operation')
            others=op.get('same_operation',[])
            require(isinstance(others,list),'同工序的其他槽须逐一指定成对端面')
            group=[op.get('ends'),*others]
            if measure=='width' and isinstance(group[0],(list,tuple)) and len(group[0])==1:
                count=1
        require(set(op)<=fields and ('xy' not in op or op.get('view')),'长圆槽选项无效或给定位置未指定视图')
        parts=[resolve(pair,count) for pair in group]
        require(len({tuple(r['ends']) for r in parts})==len(parts),'长圆槽重复选择')
        sid=parts[0]
        for t in parts[1:]:
            equal=('axis','interval','width','through')
            if measure!='end_pitch':equal+=('run',)
            signs=(1,-1) if count==1 else (1,)
            require(all(t[k]==sid[k] for k in equal) and
                    min(dist(t['direction'],[s*x for x in sid['direction']])for s in signs)<1.e-6,
                    '槽宽、端距、深度、方向或加工要求不同')
        wants[ix]=(op,parts)
    # A group must be dimensioned and marked in one real entry view.
    allowed=defaultdict(set)
    rows={}
    links=defaultdict(set)
    for op,parts in wants.values():
        keys={tuple(t['ends']) for t in parts}
        for t in parts:
            key=tuple(t['ends'])
            links[key].update(keys)
            if key not in rows:
                rows[key]={r['k']:r for r in sf.front_options(index,t,ff)}
                allowed[key]=set(rows[key])
            if 'view' in op:allowed[key].intersection_update({op['view']})
    chosen={}
    for key in links:
        if key in chosen:continue
        stack=[key]
        component=set()
        while stack:
            j=stack.pop()
            if j in component:continue
            component.add(j)
            stack.extend(links[j]-component)
        possible=set.intersection(*(allowed[j] for j in component))
        require(possible,'各槽缺少能同时看到真实端弧和切边的共同正视入口')
        k=min(possible,key=lambda a:(-data.views[a]['scale'],_rank(a)))
        chosen.update({j:rows[j][k] for j in component})
    return {ix:(op,parts,[chosen[tuple(t['ends'])] for t in parts]) for ix,(op,parts) in wants.items()}


def preferred(data,scan,actions):
    return {tuple(row['slot_ends']):(row['k'],row['lip'])
            for _,_,group in _choices(data,scan,actions).values() for row in group}


def _wall(data,ff,row,i):
    g=data.G[row['k']][i]
    wall,=[ff[j] for j in data.A[row['k']][i] if j!=row['lip']]
    entrance=ff[row['lip']]
    return dict(ends=g[8:10],sides=[(f['code'][2],f['props'],f['code'][1]) for f in (wall,entrance)])


def _location(data,part,row):
    m=_camera(data.views[row['k']])
    if len(row['members'])==1:
        step=[sum(x*y for x,y in zip(part['direction'],m[d:9:3])) for d in (0,1)]
        j=int(abs(step[0])<abs(step[1]))
        require(abs(step[1-j])<1.e-7 and abs(abs(step[j])-1)<1.e-7,
                '独立圆头需在正视图沿槽向或宽度量取')
        return j,list(row['members'][0]['p']),m[12]
    a,b=row['members']
    d=[q-p for p,q in zip(a['p'],b['p'])]
    j=int(abs(d[0])<abs(d[1]))
    require(abs(d[1-j])<=.00001 and abs(abs(d[j])-m[12]*part['run'])<_EPS*m[12]+.000002,
            '长圆槽斜置，须选正投影后量取实长')
    return j,[(u+v)*.5 for u,v in zip(a['p'],b['p'])],m[12]


def _resolve(data,ff,op,parts,rows,limits,occupied,views):
    from shop_actions import point
    measure=op['measure']
    t,row=parts[0],rows[0]
    k=row['k']
    g=data.G[k]
    j,c,q=_location(data,t,row)
    d=t['width']
    L=t['run']
    marks=row['members']
    n=j if measure!='width' else 1-j
    ends=[]
    refs=[]
    pnts=[]
    if measure=='width':
        value=d
        ids=row['flank_edges']
        for i in ids:
            refs.append(_wall(data,ff,row,i))
            ends.append(sorted((g[i][2+j],g[i][4+j])))
            pnts.append(g[i][2+n])
    elif measure=='end_pitch':
        j2,c2,q2=_location(data,parts[1],rows[1])
        b=rows[1]['members'][0]
        require(j==j2 and abs(c2[1-j]-c[1-j])<=.00001 and abs(marks[0]['z']-b['z'])<.00001,
                '独立圆头须在同一深度沿槽向排列')
        value=dist(marks[0]['xyz'],b['xyz'])
        require(value>d+_EPS and abs(value*q-abs(c2[j]-c[j]))<_EPS,
                '独立圆头相交或该图无法量取真实端距')
        ids=[p['ix'][0] for p in rows]
        refs=[marks[0],b]
        pnts=[c[j],c2[j]]
        ends=[[p[1-j]]*2 for p in (c,c2)]
    elif measure in ('overall','arc_pitch'):
        extra=d if measure=='overall' else 0.
        value=L+extra
        ids=row['ix']
        refs=marks
        pnts=[c[n]+sign*value*q/2 for sign in (-1,1)]
        ends=[[m['p'][1-n]]*2 for m in marks]
    else:
        m2=rows[1]['members']
        j2,c2,q2=_location(data,parts[1],rows[1])
        require(j==j2 and abs(c2[1-j]-c[1-j])<=.00001 and abs(marks[0]['z']-m2[0]['z'])<.00001,
                '两槽须等高共轴且同向，不能把错位投影当成实距')
        value=abs(c2[j]-c[j])/q
        require(value>L+d+_EPS,'两槽实距不足或轮廓相交')
        pnts=[c[j],c2[j]]
        ends=[[v[1-j]-d*q/2,v[1-j]+d*q/2] for v in (c,c2)]
        ids=[]
    value=round(value,6)
    requested=op.get('value',value)
    require(type(requested) in (float,int) and isfinite(requested) and abs(value-requested)<_EPS,
            '槽测量值与指定值不同，请区分槽总长、端圆心距和两槽中心距')
    axis='hv'[n]
    spec=member_spec(op.get('spec',{}),value,'hole' if measure=='width' else None)
    spec.setdefault('precision',len(f'{value:.6f}'.rstrip('0').partition('.')[2]))
    spec.setdefault('middle',True)
    specification(spec,11+n)
    span=dict(view=k,edges=ids,value=value,axis=axis,scale=q,endpoints=ends,
              span=sorted(pnts),overlap=0.)
    xy=point(op['xy'],2) if 'xy' in op else None
    hit=place_span([span],views,limits,occupied,xy=xy,spec=spec)
    if measure=='pitch':
        high=hit['xy'][1-j]>c[1-j]
        for r in rows:
            i=(max if high else min)(r['flank_edges'],key=lambda z:g[z][3-j])
            ids.append(i)
            refs.append(_wall(data,ff,r,i))
    count=1 if measure in ('pitch','end_pitch') else len(rows)
    proof=dict(role='obround',measure=measure,refs=refs,axis=axis,value=value,count=count,
               ends=[r['slot_ends'] for r in rows])
    return Measurement(kind='size',id=op.get('id'),spec=spec,axis=axis,view=k,ids=ids,
                       value=value,xy=hit['xy'],proof=proof)



def _view_boxes(data,ff):
    """The native view outline contains a sheet-dependent display margin."""
    from turret_chains import _extent,_projection
    model=_extent(ff)
    result={}
    for k,meta in data.views.items():
        outline=meta.get('outline')
        projection=None if meta.get('type') in (2,3,5) else _projection(meta,model)
        if projection and outline and all(outline[i]-.01<=projection['box'][i] and
                projection['box'][i+2]<=outline[i+2]+.01 for i in (0,1)):
            meta=dict(meta,outline=projection['box'])
        result[k]=meta
    return result


def prepare_native(data,scan,actions,work,limits,blocked):
    """Make room inside the exterior dimension before the first annotation.

    Move only the automatically generated overall, never a user-sized line.
    If a neighbour blocks it, reserve its existing lane instead.
    """
    from feature_views import _rect
    from turret_chains import _overlap
    options=_choices(data,scan,actions)
    preferred={tuple(r['slot_ends']):(r['k'],r['lip'])
               for _,_,rows in options.values() for r in rows}
    directions=set()
    for op,parts,rows in options.values():
        if 'xy' in op:continue
        i=_location(data,parts[0],rows[0])[0]
        directions.add((rows[0]['k'],'hv'[1-i if op['measure']=='width' else i]))
    views=_view_boxes(data,{f['j']:f for f in scan.faces})
    fixed=list(blocked)
    for item in [*actions,*work.get('holes',())]:
        if item.get('xy'):
            x,y=item['xy']
            fixed.append((x-9,y-4,x+9,y+4))
    def strip(box,i,lane):
        return _rect(i,box[i]-3,lane-3.6,box[i+2]+3,lane+3.6)
    outers=[]
    for task in work['chains']:
        k=task['view']
        box=views[k].get('outline')
        if not box or task['axis'] not in ('h','v'):continue
        i='hv'.index(task['axis'])
        old=task['xy'][1-i]
        band=strip(box,i,old)
        if task['role']=='overall' and (k,task['axis']) in directions:
            outers.append((task,box,i,old,band))
        else:fixed.append(band)
    boxes=[v['outline'] for v in views.values() if v.get('outline')]
    moved=[]
    # At most two sides per direction. Retry only when a boundary is occupied.
    for _ in range(len(outers)+1):
        rows=plan(data,scan,actions,limits,fixed,_options=options,_views=views)
        moved.clear()
        for task,box,i,old,band in outers:
            if band in fixed:continue
            j=1-i
            side=-1 if old<box[j] else 1
            start=box[j if side<0 else j+2]
            levels=[row['xy'][j] for row in rows if isinstance(row,Measurement)
                    and row['view']==task['view'] and row['axis']==task['axis']
                    and side*(row['xy'][j]-start)>0]
            if not levels:continue
            outer=(min(levels) if side<0 else max(levels))+side*9.
            if (outer-old)*side<.01:continue
            area=strip(box,i,outer)
            obstacles=boxes+fixed+[x[2] for x in moved]+[b for t,_,_,_,b in outers if t is not task]
            if (any(area[a]<limits[a] or area[a+2]>limits[a+2] for a in (0,1)) or
                    any(_overlap(area,r,.5) for r in obstacles)):
                fixed.append(band)
                break
            moved.append((task,j,area,outer))
        else:
            for task,j,_,lane in moved:
                xy=list(task['xy'])
                xy[j]=round(lane,5)
                task['xy']=xy
            return rows,preferred
    require(False,'长圆槽尺寸与外形尺寸无法清楚分层')

def plan(data,scan,actions,limits=None,blocked=(),*,_options=None,_views=None):
    from turret_engine import CANVAS
    plans=_options or _choices(data,scan,actions)
    if not plans:return actions
    occupied=[(rect,rect) for rect in blocked]
    for item in actions:
        if 'xy' not in item:continue
        x,y=item['xy']
        r=(x-8,y-4,x+8,y+4)
        occupied.append((r,r))
    ff={f['j']:f for f in scan.faces}
    result=list(actions)
    views=_views or _view_boxes(data,ff)
    assigned=set()
    used=defaultdict(set)
    pitches=set()
    for ix,(op,parts,group) in plans.items():
        mode=op['measure']
        if mode!='pitch' and op.get('same_operation') and 'xy' not in op:
            # Different dimensions can be led from different representatives
            # of an explicitly confirmed equal group, avoiding a witness cross.
            order=sorted(range(len(parts)),key=lambda j:tuple(parts[j]['ends']) in assigned)
            parts=[parts[i] for i in order]
            group=[group[i] for i in order]
        row=_resolve(data,ff,op,parts,group,limits or CANVAS,occupied,views)
        if mode!='pitch':assigned.add(tuple(parts[0]['ends']))
        keys=[tuple(t['ends']) for t in parts]
        if mode in ('pitch','end_pitch'):
            key=frozenset(keys)
            require(key not in pitches,'两槽中心距重复')
            pitches.add(key)
        elif not row['spec'].get('reference'):
            for key in keys:
                require(mode not in used[key],'长圆槽尺寸重复')
                used[key].add(mode)
                require(len(used[key])<3,'槽总长等于端圆心距加槽宽，不得同时标三项受控尺寸')
        result[ix]=row
    return result


def stations(data,lookup,item):
    """Check controlled spans against ordinary planar/axis measurements too."""
    from shop_actions import _projection_station
    k,axis=item['view'],item['axis']
    proof=item['proof']
    mode=proof['measure']
    if mode in ('width','arc_pitch','end_pitch'):
        return tuple(_projection_station(data,lookup,k,i,axis) for i in item['ids'])
    ix='hv'.index(axis)
    m=_camera(data.views[k])
    dim=max(range(3),key=lambda p:abs(m[ix+3*p]))
    if abs(m[ix+3*dim])<.99999999:return None,None
    if mode=='pitch':
        return tuple((dim,sum(p[dim] for p in wall['ends'])/2,('slot',tuple(ids)))
                     for wall,ids in zip(proof['refs'],proof['ends']))
    a,b=proof['refs']
    sign=1 if b['xyz'][dim]>a['xyz'][dim] else -1
    return tuple((dim,arc['xyz'][dim]+side*arc['d']/2,('apex',j))
                 for arc,j,side in zip((a,b),proof['ends'][0],(-sign,sign)))


def _same_wall(ref,wall):
    if not (len(ref)==3 and ref[0]=='edge' and ref[1][0]=='line' and
            sf._pair(ref[1][1:3],wall['ends'],.002) and len(ref[2])==2):return False
    def matches(face,s):
        return (len(face)==5 and face[:2]==['face',4001] and abs(face[2]-s[2])<.002 and
                dist(face[3],s[0])<.002 and dist(face[4],s[1])<.00001)
    return all(sum(matches(f,s) for f in ref[2])==1 for s in wall['sides'])


def readback(record,proof):
    d=record['dimension']
    mode=proof['measure']
    prefix=str(proof['count'])+'-' if proof['count']>1 else ''
    require(record['kind']==4 and not d['hole'] and d['axis']==proof['axis']
            and d['type'] in (2,11+'hv'.index(proof['axis']))
            and abs(1000*d['value']-proof['value'])<_EPS and
            [x.strip() for x in d['fields']]==[prefix,'','',''],'槽尺寸失去方向、实值或数量')
    require(list(d['arc'])=={'overall':[3,3],'arc_pitch':[1,1],'end_pitch':[1,1]}.get(mode,[0,0]),
            '槽两端弧的相切或圆心条件已改变')
    targets=record['targets']
    if mode=='pitch':
        require(all(len(t)==3 and t[0]=='sketch_point' for t in targets),
                '两槽中心距缺少原生中点约束')
        targets=[t[2] for t in targets]
    match=sf.same_arc if mode in ('arc_pitch','overall','end_pitch') else _same_wall
    a,b=proof['refs']
    require(len(targets)==2 and any(match(x,a) and match(y,b) for x,y in
            (targets,targets[::-1])),'槽入口、侧边、端弧或中点约束已改变')

def select_midpoints(doc,view,edges,call):
    """SelectMidpoint replaces a selection. Preserve each result on the native stack."""
    from association_guard import match_entities,midpoint_edge,select
    require(len(edges)==2,'需要两条真实槽边')
    manager=doc.SelectionManager
    points=[]
    for j,edge in enumerate(edges):
        if j:call(manager.SuspendSelectionList)
        done=False
        try:
            select(doc,view,edge,False)
            call(doc.SelectMidpoint)
            require(manager.GetSelectedObjectCount2(-1)==1 and
                    manager.GetSelectedObjectType3(1,-1)==11 and
                    manager.GetSelectedObjectsDrawingView2(1,-1).GetName2==view.GetName2,
                    '槽边未生成本视图的原生中点')
            point=manager.GetSelectedObject6(1,-1)
            require(point.GetSketch==view.GetSketch and midpoint_edge(point)==edge,
                    '槽定位点失去真实侧边的中点关系')
            points.append(point)
            done=True
        finally:
            if j:manager.ResumeSelectionList2(done)
    require(manager.GetSelectedObjectCount2(-1)==2 and
            match_entities(points,[manager.GetSelectedObject6(i,-1) for i in (1,2)]) is not None,
            '两槽中点未能联合选取')
    return points
