"""Direct finish and radial surface controls on *actual* turned silhouettes.

Model coordinates are millimetres. Keep the cylinder and the visible interval,
not a view-local ordinal, click position or the adjacent diameter dimension.
"""
from collections import defaultdict
from math import dist,cos,pi,atan2,tau
from association_guard import require
from sheet_layout import inside,overlap
from feature_views import _ok,_rank
from turret_surfaces import _project
import geometric_frames as frames
import surface_process as finish


class WallMark(dict):
    """Freshly computed pointer, never constructed from a user's edge indices."""


def request(op):
    return ('face' in op and (op['kind']=='finish' or
            (op['kind']=='gtol' and op.get('feature')=='surface')))


def _facts(f):
    return dict(bounds=list(f['code'][2]),area=f['code'][1],params=list(f['props']))


def _same_wall(target,ref):
    if len(target)!=6 or target[:2]!=['silhouette',3001]:return False
    f=target[-1]
    return bool(len(f)==5 and f[:2]==['face',4002] and len(f[4])==7 and
                abs(f[2]-ref['area'])<.002 and dist(f[3],ref['bounds'])<.002 and
                dist([x*1000 for x in f[4]],ref['params'])<.001)


def _same(target,ref):
    if not _same_wall(target,ref):return False
    a,b=ref['line']
    x,y=target[2:4]
    return min(max(dist(a,x),dist(b,y)),max(dist(a,y),dist(b,x)))<.002


def _segments_on_paper(data,position,scale=1.):
    """GetPolylines7 returns unscaled offsets, Position is already on paper."""
    from math import isfinite
    if not isfinite(scale) or scale<=0:return []
    if not data or not position or len(position)<2:return []
    out=[]
    i=0
    while i<len(data):
        if len(data)-i<9:return []
        kind,n=data[i:i+2]
        if n<0 or n>len(data)-i-9 or n!=int(n):return []
        base=i+2+int(n)
        count=data[base+6]
        start=base+7
        if count<0 or count>(len(data)-start)//3 or count!=int(count):return []
        i=start+3*int(count)
        if kind!=0 or n!=0 or count!=2 or data[base+1]!=0:continue
        out.append([[1000.*(scale*data[offset+a]+position[a]) for a in (0,1)]
                     for offset in (start,start+3)])
    return out


def _rendered(view):
    import pythoncom
    from win32com.client import VARIANT
    raw=VARIANT(pythoncom.VT_BYREF|pythoncom.VT_VARIANT,None)
    view.GetPolylines7(1,raw)
    return _segments_on_paper(raw.value,view.Position,view.ScaleDecimal)


def _unique_display(segments,rail):
    a,b=rail['paper']
    return sum(min(max(dist(a,u),dist(b,v)),max(dist(b,u),dist(a,v)))<.002
               for u,v in segments)==1


def _on_face(face,rail):
    a,b=rail['line']
    for t in (.01,.25,.5,.75,.99):
        p=[.001*(x+t*(y-x)) for x,y in zip(a,b)]
        q=face.GetClosestPointOn(*p)
        if not q or len(q)<3 or dist(q[:3],p)>1.e-6:return False
    return True


def visible(batch,scan):
    """Lazy, shared among all marks on a view. No changes to the drawing."""
    from turret_proof import _point
    cache={}
    def load(k):
        if k not in cache:
            table=defaultdict(list)
            v=batch.b.V[k]
            parts=v.GetVisibleComponents
            require(parts and len(parts)==1,'外圆投影须源于已确认的单个零件视图')
            name=v.GetName2
            for e in v.GetVisibleEntities2(parts[0],4) or ():
                if not e or not e.GetCurve or e.GetCurve.Identity!=3001:continue
                f=e.GetFace
                if not f or not e.GetView or e.GetView.GetName2!=name:continue
                j=scan.matchf(f)
                if j is None:continue
                a,b=(_point(p,batch.b.call) for p in (e.GetStartPoint,e.GetEndPoint))
                if len(a)==len(b)==3 and dist(a,b)>.001:table[j].append((a,b))
            cache[k]=table
        return cache[k]
    # Some 2021 views omit the second coaxial cylinder in the enumeration.
    # Ask the native picker for its trimmed segment, never infer visibility
    # from the complete stock diameter. Use at most one probe per missing side.
    probes={}
    outlines={}
    def supplement(k,j,rail):
        key=k,j,rail['normal']
        if key not in probes:
            ref=rail['paper']
            p=tuple((a+b)/2 for a,b in zip(*ref))
            b=batch.b
            m=b.m
            v=b.V[k]
            label=v.GetName2
            screen=m.ActiveView
            hidden=not screen.EnableGraphicsUpdate
            try:
                if hidden:screen.EnableGraphicsUpdate=True
                require(m.ActivateView(label),'无法定位外圆投影视图')
                e=_hit(b,scan,label,j,*p)
                if e is not None:
                    a,c=(_point(q,b.call) for q in (e.GetStartPoint,e.GetEndPoint))
                    if len(a)==len(c)==3 and dist(a,c)>.001:
                        probes[key]=(a,c)
                    # A 2021 selector may pair the correct cylinder with
                    # endpoints from its adjacent chamfer. Only a complete
                    # unique rendered line can authorize the other endpoints.
                    if k not in outlines:outlines[k]=_rendered(v)
                    if _unique_display(outlines[k],rail) and _on_face(e.GetFace,rail):
                        probes[key]=rail['line']
                probes.setdefault(key,None)
            finally:
                m.ClearSelection2(True)
                m.ActivateView('')
                if hidden:screen.EnableGraphicsUpdate=False
        return probes[key]
    load.supplement=supplement
    return load


def _rails(data,row,source):
    rails=list(_segments(data,row,source))
    yield from rails
    if hasattr(source,'supplement'):
        sides={r['normal'] for r in rails}
        j=row['wall']
        for full in _segments(data,row,None):
            if full['normal'] in sides:continue
            line=source.supplement(row['k'],j,full)
            if not line:continue
            for part in _segments(data,row,lambda k:{j:[line]}):
                if part['normal']==full['normal']:yield part


def _segments(data,row,source):
    k=row['k']
    t=row['shape']
    mat=data.views[k]['mat']
    d=row['dim']
    j=t['axis']
    if source:
        spans=source(k).get(row['wall'],())
    else:
        # Analytical previews do not authorize a CAD selection.
        spans=[]
        for sign in (1,-1):
            p=[x+.5*sign*t['diameter']*y for x,y in zip(t['origin'],mat[1-d:9:3])]
            a,b=list(p),list(p)
            a[j],b[j]=t['interval']
            spans.append((a,b))
    seen=set()
    low,high=t['interval']
    for a,b in spans:
        if min(a[j],b[j])<low-.001 or max(a[j],b[j])>high+.001:continue
        p,q=[_project(mat,x) for x in (a,b)]
        if (abs(p[1-d]-q[1-d])>.002 or abs(p[2]-q[2])>.002 or
                abs(dist(p[:2],q[:2])-abs(a[j]-b[j])*mat[12])>.002 or
                abs(p[d]-q[d])<4.2):continue
        normal=1 if p[1-d]>row['cx'] else -1
        if abs(p[1-d]-row['width'][int(normal>0)])>.002:continue
        axis=_project(mat,t['origin'])
        if abs(axis[2]-p[2])>.002:continue
        identity=tuple(sorted((tuple(a),tuple(b))))
        if identity in seen:continue
        seen.add(identity)
        yield dict(line=[list(a),list(b)],direction=d,normal=normal,station=p[1-d],
                   limits=sorted((p[d],q[d])),paper=[list(p[:2]),list(q[:2])])


def _rect(d,a,b,c,e):
    if d:return min(b,e),min(a,c),max(b,e),max(a,c)
    return min(a,c),min(b,e),max(a,c),max(b,e)


def _bounds(r,pad=.6):
    return r[0]-pad,r[1]-pad,r[2]+pad,r[3]+pad


def _options(rail,op):
    from control_space import frame_mm
    d,side,y=rail['direction'],rail['normal'],rail['station']
    low,high=rail['limits']
    L=high-low
    middle=(low+high)/2
    def at(x,z=y):return [x,z] if not d else [z,x]
    if op['kind']=='finish':
        typ,lay,fields=finish.parameters(op.get('ra'),op.get('process',{}),modern=True)
        require(all(not fields[j] for j in range(7)) and not lay,
                '含纹理、余量或加工方法的外圆请单独确认原生落点和净空')
        require(fields[7] and not fields[8],'外圆轮廓自动直标需要一个明确的粗糙度参数')
        r=max(18.,11.1+1.95*len(fields[7]))
        step=side if not d else -side
        angle=atan2(step,0.)%tau if d else (pi if step<0 else 0.)
        desired=max(low+1.8,min(high-1.8,middle-step*(r-3.6)/2))
        xs={desired,middle,low+1.8,high-1.8}
        xs.update(low+L*u/20 for u in range(1,20))
        for x in sorted(xs):
            if min(x-low,high-x)<1.65:continue
            box=_rect(d,x-step*3.7,y+side*.32,x+step*r,y+side*11.)
            tip=at(x)
            yield abs(x-desired)*.16,tip,tip,box,[],angle
    else:
        w,h=frame_mm(op['frames'])
        for u in (.5,.33,.67,.22,.78,.1,.9):
            x=low+L*u
            if min(x-low,high-x)<1.8:continue
            tip=at(x)
            for gap in (10.,14.,20.,26.,32.):
                cost=gap+6.*abs(u-.5)
                if not d:
                    for slide in (-1,1):
                        xx=x+slide*6.-(w if slide<0 else 0.)
                        yy=y+gap*side
                        rect=(xx,yy-h/2,xx+w,yy+h/2)
                        lines=[(x,y+side*.2,x,yy),(x,yy,x+slide*6.,yy)]
                        yield cost,tip,[xx,yy+h/2],rect,lines,0.
                else:
                    xx=y+side*gap-(w if side<0 else 0.)
                    rect=(xx,x-h/2,xx+w,x+h/2)
                    yield cost,tip,[xx,x+h/2],rect,[(y+side*.2,x,y+side*gap,x)],0.


def _clearance(rail,op,tip,r):
    """Only the toe touches the generator. Keep free space below the Ra field."""
    if op['kind']!='finish':return (_bounds(r),)
    d,sign=rail['direction'],rail['normal']
    y=rail['station']
    x=tip[d]
    l,h=r[d],r[d+2]
    # The short leg ends ~5 mm above the tip for a 3.5 mm font.
    # The baseline and the entire process field remain inside the top band.
    toe=_rect(d,x-3.7,y,x+3.7,y+sign*5.4)
    body=_rect(d,l,y+sign*3.6,h,y+sign*11.)
    return (_bounds(toe),_bounds(body))


def _reservations(items,blocked):
    boxes=list(blocked)
    for item in items:
        if 'xy' not in item:continue
        x,y=item['xy']
        if hasattr(item,'control_box'):boxes.append(item.control_box)
        elif hasattr(item,'keepout'):boxes.append(item.keepout)
        elif item['kind']=='gtol' and not item.get('dimension'):
            from control_space import frame_mm
            w,h=frame_mm(item['frames'])
            boxes.append((x,y-h,x+w,y))
            if 'pick' in item:
                u,v=item['pick']
                boxes.append(_rect(0,u,v,max(x,min(u,x+w)),y-h/2))
        elif item['kind']=='datum':
            boxes.append((x-6.,y-5.,x+6.,y+5.))
            if hasattr(item,'location') and item.location['axis']!='d':
                ref=item.location
                boxes.append(_rect(int(ref['axis']=='v'),ref['end'],ref['lane']-.5,
                              item['xy'][int(ref['axis']=='v')],ref['lane']+.5))
        else:
            boxes.append((x-8,y-5,x+8,y+5))
        for line in getattr(item,'paper_lines',()):boxes.append(_rect(0,*line))
    return boxes


def _group(jobs,faces,used):
    from shop_rules import face_key
    by_key=defaultdict(list)
    for j,f in faces.items():by_key[face_key(f)].append(j)
    done=set()
    for op in jobs:
        ids=by_key.get(op['face'],())
        require(len(ids)==1,'外圆面身份不唯一')
        j=ids[0]
        basic={'kind','id','view','face'}
        rough=op['kind']=='finish'
        allowed={'ra','process'} if rough else {'feature','frames'}
        require(set(op)<=basic|allowed,'按外圆自动取投影时不要提供固定边号或坐标')
        require(faces[j]['code'][0]==4002 and not faces[j].get('rev')
                and _ok(faces[j],'finish' if rough else 'location'),
                '该标注需要已确认、非毛坯的外圆柱面')
        if rough:
            require(j not in used and str(j) not in used,'同一外圆不能同时自动分配和指定粗糙度')
            tokens=['finish']
        else:
            tokens=[code for code,_,_ in frames.normalize(op['frames'],'surface')]
            require(set(tokens)<={'SRUN','TRUN','CIRC','CYL','STRAIGHT'},
                    '外圆轮廓直标限于已确认的径向跳动或表面形状要求')
        for t in tokens:
            require((j,t) not in done,'同一外圆重复指定同类要求')
            done.add((j,t))
        yield j,op


def prepare(data,scan,ops,limits,blocked,source=None,auto_ra=()):
    """Reserve actual process fields and complete leaders before choosing a point."""
    from turning import _index
    from turret_engine import CANVAS
    keep=[t for t in ops if not request(t)]
    work=[t for t in ops if request(t)]
    if not work:return ops
    limits=limits or CANVAS
    ff={f['j']:f for f in scan.faces}
    index=_index(data,ff)[0]
    jobs=list(_group(work,ff,auto_ra))
    boxes=_reservations(keep,blocked)
    walls=defaultdict(list)
    preferred={}
    for t in keep:
        if t.get('proof',{}).get('role')=='journal':
            j=t['proof']['face']
            preferred[j]=t['view']
            for g in index[j]:
                if g['k']!=t['view']:continue
                d=g['dim']
                p=t['xy'][d]
                a,b=g['width']
                boxes.append(_rect(d,p-.6,a-1.4,p+.6,b+1.4))
                break
    for rows in index.values():
        for g in rows:
            a,b=g['axial']
            c,e=g['width']
            walls[g['k']].append(_rect(g['dim'],a,c,b,e))
    marks=[]
    for j,op in sorted(jobs,key=lambda q:(q[1]['kind']!='finish',q[0])):
        views={}
        for g in index[j]:
            k=g['k']
            if op.get('view') in (None,k):views[k]=g
        best=None
        order=sorted(views,key=lambda k:(preferred.get(j,k)!=k,-views[k]['scale'],_rank(k)))
        for k in order:
            g=views[k]
            other=[m['outline'] for key,m in data.views.items() if key!=k and m.get('outline')]
            for rail in _rails(data,g,source):
                for cost,tip,xy,r,lines,angle in _options(rail,op):
                    key=(cost+(.45 if rail['normal']<0 else 0.),tip,xy)
                    if best and key>=best[0]:continue
                    bb=_bounds(r)
                    if not all(limits[i]<bb[i] and bb[i+2]<limits[i+2] for i in (0,1)):continue
                    protected=_clearance(rail,op,tip,r)
                    if any(any(overlap(a,b) for a in protected) or any(inside(l,b) for l in lines)
                           for b in boxes+other):continue
                    if any(overlap(r,b) or any(inside(l,b) for l in lines) for b in walls[k]):continue
                    best=key,k,rail,tip,xy,bb,lines,angle
            if best:break
        require(best,'外圆缺已核实的母线或无可读空白，请换视图确认落点')
        _,k,rail,tip,xy,bb,lines,angle=best
        boxes.append(bb)
        boxes.extend(_bounds(_rect(0,*line)) for line in lines)
        t=WallMark(op,view=k,xy=xy,edge={'faces':[op['face']]},pick=tip)
        t.ref=dict(rail,**_facts(ff[j]),face=j,tip=tip,box=bb,angle=angle)
        marks.append(t)
    return keep+marks

def _hit(b,scan,name,j,x,y):
    doc=b.m
    sm=doc.SelectionManager
    doc.ClearSelection2(True)
    ok=doc.Extension.SelectByRay(x*.001,y*.001,.01,0.,0.,-1.,.000012,46,False,0,0)
    if not ok and not sm.GetSelectedObjectCount2(-1):
        b.call(doc.GraphicsRedraw2)
        ok=doc.Extension.SelectByRay(x*.001,y*.001,.01,0.,0.,-1.,.000012,46,False,0,0)
    if not ok or sm.GetSelectedObjectCount2(-1)!=1 or sm.GetSelectedObjectType3(1,-1)!=46:
        return None
    o=sm.GetSelectedObject6(1,-1)
    p=sm.GetSelectionPoint2(1,-1)
    if (p and len(p)>=2 and dist([x,y],[p[0]*1000,p[1]*1000])<.002 and o and
        o.GetView and o.GetView.GetName2==name and o.GetCurve and o.GetCurve.Identity==3001 and
        o.GetFace and scan.matchf(o.GetFace)==j):
        return o
    return None


def pickable(target,ref,face,rendered):
    """A temporary SW2021 silhouette may report endpoints of its chamfer.

    Accept the selection only on its actual cylinder and one full display
    generator. This is never an attachment receipt. Each created object and
    its saved instance must independently satisfy the strict _same check.
    """
    return (_same(target,ref) or (_same_wall(target,ref) and
            _unique_display(rendered(),ref) and _on_face(face,ref)))


def _pick(b,scan,v,mark,geo):
    name=v.GetName2
    require(b.m.ActivateView(name),'无法激活外圆所在视图')
    o=_hit(b,scan,name,mark.ref['face'],*mark['pick'])
    require(o is not None,'外圆所属视图、实面或选点不一致')
    target=geo.target(o)
    require(pickable(target,mark.ref,o.GetFace,lambda:_rendered(v)),
            '外圆母线和实际显示的起止点不一致')


def _existing(v,geo,mark,kind,expect,call):
    hits=[]
    for a in v.GetAnnotations or ():
        if a.GetType!=kind:continue
        refs=a.GetAttachedEntities3 or ()
        if len(refs)!=1 or not hasattr(refs[0],'GetFace'):continue
        t=geo.target(refs[0])
        if not _same_wall(t,mark.ref):continue
        spec=call(a.GetSpecificAnnotation)
        if kind==5:
            values=frames.capture(spec,call)
            if not set(x['symbol'] for x in values)&set(x['symbol'] for x in expect):continue
            require(values==expect,'外圆已有同类但内容不同的公差，请核对后替换')
        else:finish.verify(spec,expect)
        require(not a.IsDangling and _same(t,mark.ref),'外圆原有标注挂接到了另一条轮廓')
        hits.append(a)
    require(len(hits)<=1,'同一外圆已有重复标注')
    return hits[0] if hits else None


def insert(batch,scan,items,links):
    from turret_proof import _Geometry
    b=batch.b
    doc=b.m
    screen=doc.ActiveView
    hidden=not screen.EnableGraphicsUpdate
    by_view={}
    try:
        if hidden:screen.EnableGraphicsUpdate=True
        b.call(doc.GraphicsRedraw2)
        for mark in items:
            k=mark['view']
            v=b.V[k]
            if k not in by_view:
                obj=_Geometry(v.GetName2,b.call)
                obj.owner=v
                by_view[k]=obj
            geo=by_view[k]
            kind=7 if mark['kind']=='finish' else 5
            x,y=mark['xy']
            ref=mark.ref
            if kind==5:
                prepared=frames.normalize(mark['frames'],'surface')
                expect=frames.expected(prepared)
                row=dict(frames=expect)
            else:
                expect=finish.prepare(doc.Extension,mark.get('ra'),mark.get('process',{}))
                row={}
            a=_existing(v,geo,mark,kind,expect,b.call)
            if a is None:
                _pick(b,scan,v,mark,geo)
                if kind==5:
                    g=b.call(doc.InsertGtol)
                    doc.ClearSelection2(True)
                    require(g is not None,'外圆公差框创建失败')
                    frames.write(g,prepared,b.call)
                    a=g.GetAnnotation
                    vertical=bool(ref['direction'])
                    a.SetLeader3(1 if vertical else 2,0,True,not vertical,False,False)
                    b.move(a,x,y)
                    if vertical:
                        b.call(doc.GraphicsRedraw2)
                        p=a.GetLeaderPointsAtIndex(0)
                        require(p and len(p)>=6,'外圆公差框缺少引线')
                        b.move(a,x,1000*(a.GetPosition[1]+p[-2]-p[1]))
                else:
                    symbol=finish.insert(doc.Extension,0,x,y,expect)
                    doc.ClearSelection2(True)
                    a=symbol.GetAnnotation
                    if 1.-cos(symbol.GetAngle-ref['angle'])>.000001:symbol.SetAngle(ref['angle'])
                    b.move(a,x,y)
            require(a and not a.IsDangling and a.GetAttachedEntityCount3==1 and
                    _same(geo.target(a.GetAttachedEntities3[0]),ref),'原生外圆标注未保留预定的母线')
            if kind==7:row['surface']=finish.verify(b.call(a.GetSpecificAnnotation),expect)
            row.update(binding=[v.GetName2,a.GetName],wall=ref,kind=kind)
            if links is not None and row not in links:links.append(row)
    finally:
        doc.ClearSelection2(True)
        doc.ActivateView('')
        if hidden:screen.EnableGraphicsUpdate=False


def verify(row,link):
    ref=link['wall']
    d=ref['direction']
    tip=ref['tip']
    require(len(row['targets'])==1 and _same(row['targets'][0],ref),
            '外圆标注转挂到另一投影、端部圆边或相邻轴段')
    if link['kind']==7:
        require(not row.get('leaders') and dist(row['position'],tip)<.055 and
                1.-cos(row['angle']-ref['angle'])<.000001 and
                dict(row['process'],symbol=row['symbol'])==link['surface'],
                '外圆表面结构符号的起点、方向或工艺字段有变')
        finish.verify_display(link['surface'],[t[0] for t in row['text']])
    else:
        leaders=row.get('leaders',())
        require(row.get('frames')==link['frames'] and len(leaders)==1 and len(leaders[0])>=6 and
                dist(tip,[v*1000 for v in leaders[0][-3:-1]])<.03,
                '径向公差框或引线落点与本次指定的外圆不符')
        x,y=[v*1000 for v in leaders[0][-6:-4]]
        require(abs((x,y)[d]-tip[d])<.025 and
                ((x,y)[1-d]-ref['station'])*ref['normal']>3.4,
                '外圆公差引线没有从外侧垂直指向母线')
    lines=row.get('lines')
    require(lines,'原生外圆标注缺少显示线')
    if link['kind']==7:
        points=[p for pair in lines for p in pair]
    else:
        from turret_witness import _frame
        l,b,r,t=_frame(row)
        points=[(l,b),(r,t)]
        require(r-l>=13.9 and t-b>=6.9 and dist([l,t],row['position'])<.05 and
                all(any(abs(x-a[0])<.03 and abs(x-c[0])<.03 and abs(max(a[1],c[1])-t)<.03
                        and abs(a[1]-c[1])>=6.9 for a,c in lines) for x in (l,r)),
                '径向公差框的左右边界与实际显示位置不符')
    require(all(ref['box'][i]-.05<=p[i]<=ref['box'][i+2]+.05 for p in points for i in (0,1)),
            '表面符号或公差框被移动到预留位置以外')
