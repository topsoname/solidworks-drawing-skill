"""Real turned lands and their projected circular boundaries, in millimetres.

An axial drawing projects the *rim* of a cylinder to a line. In SOLIDWORKS
2021 a linear dimension across that one edge is the native diameter. Calling
AddDiameterDimension2 on the projected line can double the physical diameter.
"""
from collections import defaultdict
from math import dist, isfinite, tau

from association_guard import require
from feature_views import _matches, _views, _rank, _ok, place_span
from turret_patterns import _coaxial
from shaft_ports import land
from turret_reproject import dot
from size_limits import member_spec, specification

EPS=.001


def turned_axis(faces):
    """Recognise a plain turned blank without requiring a Z-oriented internal bore.

    No automatic functional datum: every circular wall must be complete,
    concentric and normal to the same end planes in the part coordinates.
    """
    axis=None
    outer=[]
    planes=[]
    for f in faces:
        kind=f['code'][0]
        if kind==4001:
            planes.append(f)
            continue
        if kind!=4002 or type(f.get('rev')) is not bool or len(f.get('props',()))<7:return
        q=land(dict(f,rev=False))
        if not q or q['interrupted']:return
        if axis is None:
            axis=q['axis'],q['origin']
        if q['axis']!=axis[0] or dist(q['origin'],axis[1])>EPS:return
        if not f['rev']:outer.append(q)
    if not outer or len(planes)<2:return
    k,o=axis
    if any(len(f.get('props',()))<3 or abs(f['props'][k])<.999999999
           or f['code'][2][k+3]-f['code'][2][k]>EPS for f in planes):return
    for side in (0,1):
        x=(min,max)[side](r['interval'][side] for r in outer)
        if not any(abs(f['code'][2][k]-x)<EPS for f in planes):return
    return dict(axis=k,origin=o,outer=[q['face'] for q in outer])


def list_lands(faces,key):
    result=[]
    for f in faces:
        t=land(f)
        if t:result.append(dict(t,key=key(f)))
    return sorted(result,key=lambda q:(q['axis'],q['origin'],q['interval'],q['diameter']))


def _index(data,faces):
    """Use a full diameter only if both extremal points are still present."""
    from axial_rim import station,both_tangents,model_ends
    surfaces={i:c for i,f in faces.items() if (c:=land(f))}
    by_wall=defaultdict(list)
    by_plane=defaultdict(list)
    for k,edges,m in _views(data,None):
        for j,g in edges.items():
            if len(g)<10 or g[1]!='c' or g[10:11]==['section_only']:continue
            adj=data.A[k].get(j,())
            terminal=station(g,m,[faces[u] for u in adj if u in faces])
            if terminal:by_plane[terminal['sid']].append(dict(terminal,k=k,j=j))
            walls=[i for i in adj if i in surfaces]
            if len(adj)!=2 or len(walls)!=1:continue
            i=walls[0]
            f,shape=faces[i],surfaces[i]
            axis=shape['axis']
            center=g[9]
            val=shape['diameter']
            if (not center or not _coaxial(f,center) or abs(val-g[4])>.00021
                    or min(abs(center[axis]-x) for x in shape['interval'])>EPS
                    or not _matches(m,center,(g[2],g[3],g[6]))):
                continue
            dims=[d for d in (0,1) if abs(m[axis*3+d])>.999999999]
            if len(dims)!=1:continue
            d=dims[0]
            if (not all(p and len(p)==3 and abs(p[d]-g[2+d])<EPS*m[12]+.00001
                    and abs(dist(p,(*g[2:4],g[6]))-val*m[12]/2.)<EPS*m[12]+.00001
                    for p in g[7:9])):continue
            peer=next((n for n in adj if n!=i),None)
            if peer not in faces:continue
            other=faces[peer]
            flat=other['code'][0]==4001
            if flat and (abs(other['props'][axis])<.999999999 or
                    any(abs(center[axis]-other['code'][2][z])>EPS for z in (axis,axis+3))):
                continue
            if not flat and other['code'][0] not in (4003,4005):continue
            z=m[axis*3+d]*m[12]
            span=sorted(m[9+d]*1000+x*z for x in shape['interval'])
            cx=g[3-d]
            item=dict(k=k,j=j,dim=d,scale=m[12],pos=g[2+d],cx=cx,center=center,axial=span,
                      sid=peer,wall=i,shape=shape,width=[cx-val*m[12]/2,cx+val*m[12]/2])
            if abs(g[5]-360.)>.0005:
                if not both_tangents(g,m,d):continue
                item.update(ends=model_ends(m,g),sweep=g[5])
            by_wall[i].append(item)
    return by_wall,by_plane


def _free(space,occupied,limits):
    for b in space:
        if any(b[i]<limits[i] or b[i+2]>limits[i+2] for i in (0,1)):return False
        for u,v in occupied:
            for q in (u,v):
                if all(b[i+2]+.6>q[i] and q[i+2]+.6>b[i] for i in (0,1)):return False
    return True


def _interior(row,xy,spec,data,occupied,limits):
    """Reserve the whole witness, not just the number. Avoid keyways and cross holes."""
    i=row['dim']
    y=row['cx']
    lo,hi=row['axial']
    a,b=row['width']
    ht=5. if 'limits' not in spec else 8.
    width=6.+2.1*len('%g'%row['shape']['diameter'])+(13. if 'limits' in spec else 0.)
    if spec.get('envelope'):
        from control_space import allowance
        width=max(width,2*allowance(row['shape']['diameter'],spec,'Ø',[])[0])
    if not xy and b-a<width+5.:return
    def rect(l,t,r,z):return (l,t,r,z) if i==0 else (t,l,z,r)
    avoid=[]
    for k,v in data.views.items():
        if k!=row['k'] and v.get('outline'):avoid.append(tuple(v['outline']))
    for j,g in data.G[row['k']].items():
        if g[1]=='c':
            if (abs(g[3-i]-y)<EPS and (g[2+i]<=lo+EPS or g[2+i]>=hi-EPS)):
                continue
            r=g[4]*row['scale']/2
            avoid.append((g[2]-r,g[3]-r,g[2]+r,g[3]+r))
        elif g[1]=='l':
            avoid.append((min(g[2],g[4]),min(g[3],g[5]),max(g[2],g[4]),max(g[3],g[5])))
    if xy:
        positions=[xy[i]]
        y=xy[1-i]
    else:
        positions=[lo+(hi-lo)*f for f in (.5,.35,.65,.2,.8,.1,.9)]
    for x in positions:
        if not xy and min(x-lo,hi-x)<ht*.5+1.2:continue
        space=(rect(x-ht/2,y-width/2,x+ht/2,y+width/2),rect(x-.3,a,x+.3,b))
        if not _free(space,occupied,limits):continue
        if not xy and not _free(space,[(p,p) for p in avoid],limits):continue
        return [x,y] if i==0 else [y,x],space


def _spec(item,value,role):
    require(type(item.get('value',value)) in (int,float) and
            abs(item.get('value',value)-value)<.00021,'目标值与实测轴径或长度不一致')
    sp=member_spec(item.get('spec',{}),value,role)
    require(set(sp)<={'fit','tol','limits','precision','reference','middle','arrow','envelope'},'轴尺寸字段无效')
    require('envelope' not in sp or role in ('shaft','hole'),'轴向长度不能用圆柱包容要求')
    specification(sp,2)
    sp.setdefault('precision',len(f'{value:.6f}'.rstrip('0').partition('.')[2]))
    require(type(sp['precision']) is int and 0<=sp['precision']<=8,'尺寸精度无效')
    return sp


def _position(item,data):
    view=item.get('view')
    require(view is None or view in data.views,'轴尺寸指定视图不存在')
    xy=item.get('xy')
    if xy is not None:
        require(view and len(xy)==2 and all(type(x) in (float,int) and isfinite(x) for x in xy),
                '指定位置须同时指定实际视图')
    return view,xy


def _diameter(item,rows,fid,faces,resolve,data,limits,occupied):
    from bore_actions import Measurement
    require(set(item)<={'kind','face','id','view','value','spec','xy','carrier'},
            '外圆尺寸字段有误')
    view,xy=_position(item,data)
    carrier=resolve(item['carrier']) if 'carrier' in item else None
    candidates=[r for r in rows if (view is None or r['k']==view) and
                (carrier is None or carrier==r['sid'])]
    require(candidates and _ok(faces[fid],'location'),'外圆缺少真实轴向投影或不在加工范围内')
    val=candidates[0]['shape']['diameter']
    sp=_spec(item,val,'shaft')
    ordered=sorted(candidates,key=lambda q:('ends' in q,q['dim'],-q['scale'],_rank(q['k']),q['pos']))
    choices=[]
    for r in ordered:
        k=r['k']
        i=r['dim']
        t=dict(view=k,edges=[r['j']],axis='vh'[i],value=val,span=r['width'],scale=r['scale'],
               overlap=r['axial'][1]-r['axial'][0],endpoints=[r['axial']]*2)
        inside=_interior(r,xy,sp,data,occupied,limits)
        choices.append(t)
        if inside:
            pos,space=inside
            occupied.append(space)
            take=dict(t,xy=pos)
            break
    else:
        require(not xy,'指定轴径位置与已确认标注冲突')
        take=place_span(choices,data.views,limits,occupied,spec=sp)
    sel=next(x for x in ordered if x['k']==take['view'] and x['j']==take['edges'][0])
    proof=dict(role='journal',face=fid,value=val,center=sel['center'],axis=take['axis'],
               model_axis=sel['shape']['axis'],bounds=faces[fid]['code'][2])
    if 'ends' in sel:proof.update(ends=sel['ends'],sweep=sel['sweep'])
    return Measurement(kind='size',id=item.get('id'),spec=sp,view=take['view'],ids=take['edges'],
                       axis=take['axis'],value=val,xy=take['xy'],proof=proof)


class AxialLength(dict):
    """Carry the two extension lines through planning without changing the case schema."""

    def reserve(self,data):
        from turret_surfaces import _project
        view=data.views[self['view']]
        m=view.get('mat',view.get('ar'))
        d=int(self['axis']=='v')
        track=self['xy'][1-d]
        def xy(x,y):return (y,x) if d else (x,y)
        strokes=[]
        ends=[]
        for tag in self['edges']:
            point=_project(m,tag['center'])
            x,y=point[d],point[1-d]
            sign=1. if track>=y else -1.
            tip=y+sign*tag['diameter']*m[12]/2
            strokes.append(xy(x,tip)+xy(x,track+2.*sign))
            ends.append(x)
        self.paper_lines=tuple(strokes)+(xy(ends[0],track)+xy(ends[1],track),)


def _axis_span(item,index,faces,resolve,data,limits,occupied,keys):
    from shop_actions import _selectors
    parallel=item.get('parallel_planes',False)
    require(set(item)<={'kind','faces','id','view','value','spec','xy','parallel_planes'} and
            type(parallel) is bool and len(item['faces'])==2,'轴向定位应指定两个端面')
    view,xy=_position(item,data)
    a,b=[resolve(key) for key in item['faces']]
    require(a!=b and all(_ok(faces[n],'location') for n in (a,b)),
            '轴向端面重复或不在加工范围内')
    choices=[]
    for p in index[a]:
        for q in index[b]:
            if p['k']!=q['k'] or (view is not None and p['k']!=view):continue
            i=p['shape']['axis']
            if (i!=q['shape']['axis'] or (not parallel and dist(p['shape']['origin'],q['shape']['origin'])>EPS)
                    or p['dim']!=q['dim']):continue
            val=abs(p['center'][i]-q['center'][i])
            if val<=EPS:continue
            overlap=min(y['width'][1]-y['width'][0] for y in (p,q))
            choices.append(dict(view=p['k'],edges=[p['j'],q['j']],axis='hv'[p['dim']],
                      value=round(val,6),span=sorted((p['pos'],q['pos'])),scale=p['scale'],
                      overlap=overlap,endpoints=[p['width'],q['width']]))
    require(choices,'不能将错轴或不可见端面作为同一轴的定位基准')
    unique={tuple(round(z,5) for z in next(r['shape']['origin'] for r in index[a]
              if r['k']==c['view'] and r['j']==c['edges'][0])) for c in choices}
    require(parallel or len(unique)==1,'端面上有多条回转轴线，请指定实际圆边')
    choices.sort(key=lambda c:(-sum(y-x for x,y in c['endpoints']),_rank(c['view'])))
    hit=place_span(choices,data.views,limits,occupied,xy=xy,spec=item.get('spec'))
    sp=_spec(item,hit['value'],None)
    k=hit['view']
    tags=_selectors(data,k,hit['edges'],keys)
    from axial_rim import model_ends
    for j,tag in zip(hit['edges'],tags):
        g=data.G[k][j]
        if g[5]<359.9995:
            tag['arc_ends']=model_ends(data.views[k]['mat'],g)
    return AxialLength(kind='size',id=item.get('id'),spec=sp,view=k,
                edges=tags,axis=hit['axis'],
                value=hit['value'],xy=hit['xy'])


def _align_lengths(rows,actions,data,limits,occupied):
    """Nest short runs inside the overall span. Leave explicit positions unchanged."""
    from turret_chains import _place
    groups=defaultdict(list)
    for i,hit in rows.items():
        if actions[i]['kind']!='shaft_length':continue
        if 'xy' in actions[i]:return False
        k,axis=hit['view'],hit['axis']
        d='hv'.index(axis)
        span=sorted(g['center'] for g in hit['edges'])
        m=data.views[k].get('mat',data.views[k].get('ar'))
        u=sorted(m[9+d]*1000+m[12]*dot(x,m[d:9:3]) for x in span)
        groups[k,axis].append(dict(view=k,axis=axis,value=hit['value'],index=i,span=u,
                                   precision=hit['spec']['precision']))
    blocked=[v['outline'] for v in data.views.values() if v.get('outline')]
    taken=list(occupied)
    updates={}
    for (k,axis),tasks in groups.items():
        options=[]
        ranks=sorted(tasks,key=lambda t:(t['value'],t['span']))
        for side in (-1,1):
            levels=[]
            proposals={}
            busy=taken[:]
            for task in ranks:
                lo,hi=task['span']
                # Place each outer link beyond every inner one it contains.
                layer=max((lev+1 for l,h,lev in levels if lo<=l+.001 and h<=hi+.001),default=0)
                r=_place(dict(task,side=side),dict(box=data.views[k]['outline']),
                         limits,blocked,busy,{},first=layer)
                if not r:break
                lev,space,final=r
                busy.append(space)
                levels.append((lo,hi,lev))
                proposals[task['index']]=final['xy']
            if len(proposals)==len(tasks):
                cost=(max(t[2] for t in levels),sum(t[2] for t in levels),side)
                options.append((cost,proposals,busy))
        if not options:return False
        _,changes,taken=min(options,key=lambda v:v[0])
        updates.update(changes)
    for i,position in updates.items():rows[i]['xy']=position
    occupied[:]=taken
    return True


def plan(data,faces,actions,resolve,keys,limits,occupied):
    by_wall,by_plane=_index(data,faces)
    result={}
    pending={}
    for ix,item in enumerate(actions):
        if item['kind']=='journal':
            wall=resolve(item['face'])
            require(wall not in pending,'同一段外圆只能标注一次')
            pending[wall]=(ix,item)
    # A longer witness must be able to pass outside the texts already
    # allocated on that side. Do not use the order the features were read.
    def rank(j):
        f=faces[j]
        return (pending[j][1].get('xy') is None,
                f['props'][6] if f['code'][0]==4002 else 0.,tuple(f['code'][2]))
    for wall in sorted(pending,key=rank):
        i,item=pending[wall]
        result[i]=_diameter(item,by_wall[wall],wall,faces,resolve,data,limits,occupied)
    independent=list(occupied)
    for i,item in enumerate(actions):
        if item['kind']=='shaft_length':
            result[i]=_axis_span(item,by_plane,faces,resolve,data,limits,independent,keys)
    if not _align_lengths(result,actions,data,limits,occupied):
        occupied[:]=independent
    for aim in result.values():
        if isinstance(aim,AxialLength):aim.reserve(data)
    return result


def readback(r,item):
    """Check the physical wall, its station, drawing axis and native diameter symbol."""
    dim=r['dimension']
    require(r['kind']==4 and dim['type']==2 and dim['axis']==item['axis'] and not dim['hole']
            and dim['fields'][0].strip()=='<MOD-DIAM>' and abs(dim['value']*1000-item['value'])<.001
            and len(r['targets'])==1,'轴径丢失直径符号、方向、关联或与实测值不符')
    t=r['targets'][0]
    require(t[0]=='edge' and t[1][0]=='circle','轴径没有引用实际端部圆边')
    g=t[1]
    extent=tau
    if 'ends' in item:
        extent=tau*item['sweep']/360.
        require(len(g)>=7 and all(any(dist(p,x)<.001 for x in g[5:7]) for p in item['ends']),
                '轴径转挂至截短弧的其他端点')
    require(abs(g[4]-extent)<1.e-5 and abs(g[2][item['model_axis']])>.999999999
            and abs(g[3]*2-item['value'])<.001 and dist(g[1],item['center'])<.001
            and sum(f[0]=='face' and f[1]==4002 and dist(f[3],item['bounds'])<.002
                    for f in t[2])==1,'轴径转挂到另一轴段或不在原支承面')


def axis_members(data,scan,request):
    """Check the 3D axes even when several members overlap in projection."""
    from shop_rules import face_key
    k=request['view']
    require(set(request)=={'kind','view','faces'} and k in data.views and request['faces'],
            '轴中心线须指定视图和参与的外圆')
    wanted=set(request['faces'])
    require(len(wanted)==len(request['faces']),'轴中心线有重复面')
    ff={f['j']:f for f in scan.faces}
    found=[]
    for i,group in _index(data,ff)[0].items():
        if face_key(ff[i]) not in wanted:continue
        opt=next((row for row in group if row['k']==k),None)
        require(opt,'所选轴颈缺少侧向实圆投影')
        shape=opt['shape']
        if found:
            first=found[0]['shaft']
            require(shape['axis']==first['axis'] and dist(shape['origin'],first['origin'])<.001,
                    '不能连接投影重合但真实轴线不同的外圆')
        axis=[[z,opt['cx']] if not opt['dim'] else [opt['cx'],z] for z in opt['axial']]
        found.append(dict(kind=15,k=k,shaft=shape,axis=axis,bounds=ff[i]['code'][2]))
    require(len(found)==len(wanted) and {face_key(ff[q['shaft']['face']]) for q in found}==wanted,
            '外圆或轴线投影不唯一，重新核实外圆范围')
    return sorted(found,key=lambda x:x['axis'])


def insert_axes(batch,scan,rows,plans):
    import turret_sw_centers as native
    doc=batch.b.m
    k=rows[0]['k']
    view=batch.b.V[k]
    components=view.GetVisibleComponents
    require(components and len(components)==1,'中心线只支持目标单件视图')
    ids={r['shaft']['face'] for r in rows}
    entries={}
    for f in view.GetVisibleEntities2(components[0],3) or ():
        if int(f.GetSurface.Identity)!=4002:continue
        i=scan.matchf(f)
        if i not in ids:continue
        require(i not in entries,'同一个轴面有多条可见引用')
        entries[i]=f
    require(set(entries)==ids,'有轴面不可见，请给出适合横向表达的轴段')
    # One InsertCenterLine2 can create a set of independent segments on
    # disjoint faces of the same feature. Its return value may be a sibling.
    # Bind all native segments to the individual model cylinders directly.
    table={r['shaft']['face']:r for r in rows}
    ff={f['j']:f for f in scan.faces}
    related={ff[i].get('ft') for i in ids}-{None,'?'}
    m=list(view.ModelToViewTransform.ArrayData)
    first=rows[0]['shaft']
    lo=min(r['shaft']['interval'][0] for r in rows)
    hi=max(r['shaft']['interval'][1] for r in rows)
    for i,f in ff.items():
        if i in ids or f.get('ft') not in related:continue
        L=land(f)
        if not L or L['axis']!=first['axis'] or dist(L['origin'],first['origin'])>.001:continue
        if L['interval'][0]<lo-.001 or L['interval'][1]>hi+.001:continue
        axis=[]
        for z in L['interval']:
            p=list(L['origin'])
            p[L['axis']]=z
            axis.append([m[j+9]*1000+m[12]*dot(p,m[j:9:3]) for j in (0,1)])
        table[i]=dict(kind=15,k=k,shaft=L,axis=axis,bounds=f['code'][2])
    from shaft_centers import Axes
    picks=Axes(batch,scan,view,table,ff)
    def collect():
        seen={}
        for a in view.GetAnnotations or ():
            if a.GetType!=15 or a.IsDangling:continue
            refs=a.GetAttachedEntities3 or ()
            if len(refs)==2:
                i=picks.member(a)
                if i is None:continue
                require(i not in seen,'同一轴颈存在多条中心线')
                seen[i]=a
                continue
            if len(refs)!=1 or not hasattr(refs[0],'GetSurface'):continue
            f=refs[0]
            i=scan.matchf(f)
            if i not in table:continue
            require(i not in seen,'同一轴颈已有多条中心线')
            require(not bool(f.FaceInSurfaceSense) and int(f.GetSurface.Identity)==4002
                    and abs(f.GetSurface.CylinderParams[6]*2000-table[i]['shaft']['diameter'])<.00021,
                    '原生轴线附着对象与轴颈不符')
            seen[i]=a
        return seen
    # Creating the next segment can trim or join the previous one. Refresh
    # attachments after each insertion so one feature never gets inserted twice.
    existing=collect()
    screen=doc.ActiveView
    hidden=not screen.EnableGraphicsUpdate
    try:
        if hidden:screen.EnableGraphicsUpdate=True
        batch.b.call(doc.GraphicsRedraw2)
        for r in rows:
            i=r['shaft']['face']
            geometry=[native.line_display(a.GetSpecificAnnotation) for a in existing.values()]
            if any(native.axis_covers(r['axis'],(q[:2],q[2:])) for q in geometry):continue
            try:
                if not picks.select(i):native.select_edges(doc,view,[entries[i]])
                native.value(doc.InsertCenterLine2)
            finally:doc.ClearSelection2(True)
            existing=collect()
    finally:
        if hidden:screen.EnableGraphicsUpdate=False
    actual=[]
    for i,a in existing.items():
        r=table[i]
        line=native.line_display(a.GetSpecificAnnotation)
        require(native.axis_covers(r['axis'],(line[:2],line[2:])),'中心线未覆盖所附着的外圆')
        tag=dict(r,name=a.GetName,line=line)
        if len(a.GetAttachedEntities3 or ())==2:tag['generators']=picks.rails[i]
        actual.append(tag)
    verify_range(rows,actual)
    for spec in actual:
        found=[p for p in plans if p['k']==k and p['name']==spec['name']]
        if found:
            require(len(found)==1 and found[0].get('shaft')==spec['shaft'],'轴线记录与实测不符')
            found[0].update(spec)
        else:
            plans.append(spec)


def verify_range(rows,actual):
    require(rows and actual,'缺少轴颈中心线')
    p,q=rows[0]['axis']
    d=0 if abs(p[0]-q[0])>.01 else 1
    lo=min(v[d] for r in rows for v in r['axis'])
    hi=max(v[d] for r in rows for v in r['axis'])
    intervals=[]
    for r in actual:
        line=r['line']
        require(max(abs(x-p[1-d]) for x in line[1-d::2])<=.004,'轴线偏离真实轴心')
        intervals.append(sorted(line[d::2]))
    at=lo
    for x,y in sorted(intervals):
        require(x<=at+.006,'同组轴颈中心线未连通，请包含缺失的中间轴段或分组表达')
        at=max(at,y)
    require(at>=hi-.006,'中心线未覆盖全部目标轴段')
