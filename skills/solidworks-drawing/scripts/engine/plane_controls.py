"""Select already approved support planes and measure frame clearances in paper mm."""
from math import dist,isfinite
from association_guard import require
from control_space import frame_mm
from sheet_layout import Layout,overlap,inside,crosses
from turret_surfaces import _belongs,_rotate,_project


class PlaneMark(dict):
    """Only this process can bind an approved face to a generated section edge."""


def _model_edge(g,mat,minimum=4.):
    if len(g)<10 or g[1]!='l' or len(mat)<13:return False
    if not all(len(p)==3 and all(map(isfinite,p)) for p in g[8:10]):return False
    if dist(g[2:4],g[4:6])<minimum:return False
    return (abs(g[6]-g[7])<.001 and
            all(dist(_project(mat,p),x)<.001 for p,x in
                zip(g[8:10],((g[2],g[3],g[6]),(g[4],g[5],g[7])))))


def _trimmed(scan,fid,g):
    """Prove membership on the original trimmed face, not just its bounding box."""
    fn=getattr(scan,'face_at',None)
    if fn is None:return False
    surf=fn(fid)
    a,b=g[8:10]
    for u in (.5,.1,.9,.25,.75,0.,1.):
        p=[(.001*((1-u)*x+u*y)) for x,y in zip(a,b)]
        q=surf.GetClosestPointOn(*p)
        if not q or len(q)<3 or not (dist(p,q[:3])<3.e-7):return False
    return True


def candidates(data,scan,face,view=None,*,minimum=4.):
    """Normal and depth first. For cut-only edges additionally check their physical owner."""
    ff={f['j']:f for f in scan.faces}
    f=ff[face]
    require(f['code'][0]==4001 and not f.get('shop_stock'),
            '投影面标注要求本件已确认的实际平面，不能指定毛坯面')
    for k,v in data.views.items():
        if view is not None and k!=view:continue
        mat=v.get('mat',())
        if len(mat)<13:continue
        normal=_rotate(mat,f['props'])
        if abs(normal[2])>.000001 or max(map(abs,normal[:2]))<.999999:continue
        for i,g in data.G[k].items():
            if not _model_edge(g,mat,minimum):continue
            adj=data.A[k].get(i,())
            direct=face in adj
            if not direct and not (v.get('type')==2 and -2 in adj and max(adj)<0):continue
            if not _belongs(g,f,mat,not direct):continue
            if not direct:
                if not _trimmed(scan,face,g):continue
                if any(o!=face and s['code'][0]==4001 and _belongs(g,s,mat,True)
                       and _trimmed(scan,o,g) for o,s in ff.items()):continue
            yield k,i,g,tuple(round(x)for x in normal[:2]),not direct


def _positions(g,normal,item,pinned=None):
    a,b=g[2:4],g[4:6]
    axis=int(bool(normal[1]))
    sign=normal[axis]
    length=dist(a,b)
    if item['kind']=='gtol':
        width,height=frame_mm(item['frames'])
        datum=False
    else:
        width,height=10.,9.
        datum=True
    for move in ((0.,) if pinned else (0.,.2,-.2,.33,-.33)):
        if not pinned and length*(.5-abs(move))<1.65:continue
        x,y=tip=pinned or tuple(round(p+(.5+move)*(q-p),5)for p,q in zip(a,b))
        for gap in (9.,13.,18.,24.,32.):
            d=gap*sign
            if axis==0:
                left=x+d-(width if sign<0 else 0.)
                right=left+width
                xy=(left,y if datum else y+height/2)
                box=(left,y-height/2,right,y+height/2)
                yield gap+3.*abs(move),tip,xy,box,tip+(x+d,y)
            elif datum:
                xy=(x,y+d)
                box=(x-6.,y+d-height/2,x+6.,y+d+height/2)
                yield gap+3.*abs(move),tip,xy,box,tip+xy
            else:
                for slide in (-1.,1.):
                    left=x-3.-width if slide<0 else x+3.
                    box=(left,y+d-height/2,left+width,y+d+height/2)
                    yield gap+3.*abs(move),tip,(left,y+d+height/2),box,tip+(x,y+d)


def _margin(rect,pad=1.):
    x,y,u,v=rect
    return (x-pad,y-pad,u+pad,v+pad)


def _exposed(layout,view,start,normal):
    """At a concave corner the next face extends toward the frame, into stock."""
    seen=False
    for (k,_),kind,segment in layout.near((*start,*start)):
        if k!=view or kind!='e':continue
        a,b=segment[:2],segment[2:]
        if dist(start,b)<dist(start,a):a,b=b,a
        if dist(start,a)>.005:continue
        towards=sum((x-y)*z for x,y,z in zip(b,a,normal))
        if towards>.005:return False
        if towards<-.005:seen=True
    return seen


def _extended(view,g,normal,item,layout,limits,occupied,drawn):
    """A short ledge is not an arrow seat. Extend straight out of a true end."""
    a,b=g[2:4],g[4:6]
    d=dist(a,b)
    for start,other in ((a,b),(b,a)):
        if not _exposed(layout,view,start,normal):continue
        u=tuple((x-y)/d for x,y in zip(start,other))
        def at(r):return tuple(p+t*r for p,t in zip(start,u))
        for reach in (5.,8.,12.,17.,24.,32.):
            run=tuple(start)+at(reach+2.)
            stroke=at(.35)+run[2:]
            box=_margin((min(stroke[::2]),min(stroke[1::2]),max(stroke[::2]),max(stroke[1::2])),.12)
            if not all(limits[j]<box[j] and box[j+2]<limits[j+2] for j in range(2)):break
            # Do not traverse another contour or extend into the stock.
            if any(inside(segment,box) for _,_,segment in layout.near(box)):break
            if any(inside(run,b) for b in occupied):break
            if any(inside(l,_margin((*at(reach),*at(reach)),1.1))for l in drawn):continue
            cost=5.+.6*reach+4.*sum(crosses(run,l) for l in drawn)
            for penalty,tip,xy,r,lead in _positions(g,normal,item,at(reach)):
                yield penalty+cost,tip,xy,r,lead,run


def _options(data,scan,item,fid,layout,limits,occupied,drawn):
    sites=list(candidates(data,scan,fid,item.get('view')))
    if not sites:
        from rim_planes import segments
        sites=segments(data,scan,fid,item.get('view'))
    for site in sites:
        k,i,g,n,cut=site
        for placement in _positions(g,n,item):
            yield site,(*placement,None)
    if item['kind']!='gtol':return
    for site in candidates(data,scan,fid,item.get('view'),minimum=.4):
        k,i,g,n,cut=site
        for placement in _extended(k,g,n,item,layout,limits,occupied,drawn):
            yield site,placement


def _site(data,scan,item,fid,layout,limits,occupied,drawn,preferred):
    best=None
    for (k,i,g,n,cut),option in _options(data,scan,item,fid,layout,limits,occupied,drawn):
        penalty,tip,xy,box,lead,run=option
        base=(5. if preferred and k not in preferred else 0.)+10./max(3.,dist(g[2:4],g[4:6]))
        penalty+=6.*sum(crosses(lead,seg) for seg in drawn)
        key=(base+penalty,k,tip,xy,tuple(g[8]),tuple(g[9]))
        if best and key>=best[0]:continue
        r=_margin(box,.8)
        if not all(limits[j]<r[j] and r[j+2]<limits[j+2] for j in range(2)):continue
        if any(overlap(r,b) or inside(lead,b) for b in occupied):continue
        if any(inside(l,r)for l in drawn):continue
        if any(inside(l,r) for _,_,l in layout.near(r)):continue
        # A real plane must be exposed on the indicated side of its contour.
        stroke=tuple(t+.25*u for t,u in zip(tip,n))+lead[2:]
        if any(who!=(k,i) and crosses(stroke,l) for who,_,l in layout.near(stroke)):continue
        best=(key,k,i,tip,xy,box,lead,cut,g,run)
    require(best,'无法唯一核实面的朝向、剖切边或框体净空，请复核目标面和视图')
    _,k,i,tip,xy,box,lead,cut,g,run=best
    occupied.append(_margin(box))
    drawn.append(lead)
    mark=PlaneMark(item,view=k,pick=tip,xy=xy,edge=dict(faces=[item['face']]),
                   index=i,owner=fid,section=cut)
    if run:
        mark.witness=run
        mark.paper_lines=(lead,run)
        drawn.append(run)
    if data.G[k][i][1]=='c':
        from rim_planes import reference
        f=next(f for f in scan.faces if f['j']==fid)
        mark.end_plane=reference(f,data.G[k][i],g[2:6])
    return mark


def prepare(data,scan,items,limits,blocked=()):
    """Resolve axis controls in the view of their actual size, then place independent marks."""
    if not any(i['kind'] in ('datum','gtol')for i in items):return items
    from shop_rules import face_key
    from bore_actions import Measurement
    from turret_engine import CANVAS
    from geometric_frames import normalize,label
    controls={}
    used=list(blocked)
    links={}
    seen=set()
    for z in items:
        if z['kind']=='size' and z.get('id'):links[z['id']]=z
        if z['kind']=='size':seen.add(z['view'])
        if 'xy' in z and z['kind']!='shaft_axis':
            x,y=z['xy']
            used.append(getattr(z,'control_box',None) or getattr(z,'keepout',None) or
                        (x-8,y-5,x+8,y+5))
    result=[]
    layout=None
    drawn=[line for item in items for line in getattr(item,'paper_lines',())]
    for t in items:
        if t['kind'] not in ('datum','gtol'):
            result.append(t)
            continue
        ref=t.get('dimension')
        if ref:
            parent=links.get(ref)
            require(parent is not None and t.get('view',parent['view'])==parent['view'],
                    '被测尺寸缺失或不在指定视图')
            require('face' not in t and 'edge' not in t,'尺寸和实面不能同时指定')
            t=dict(t,view=parent['view'])
            if t['kind']=='gtol':
                proof=parent.get('proof',{}) if isinstance(parent,Measurement) else {}
                if t.get('feature')=='median':
                    from geometric_frames import slot_width
                    require(slot_width(proof),'对称度应关联同一断面两侧壁的受控槽宽')
                else:
                    require(parent.get('axis')=='d' or proof.get('role') in ('journal','diameter','through','to_channel','section_diameter'),
                            '轴线公差须挂在对应的原生直径尺寸')
                t.setdefault('xy',parent['xy'])
            elif 'xy' not in t:
                from axis_datum import plan as place_datum
                t=place_datum(data,parent,t,limits or CANVAS,used)
        elif 'face' in t:
            require(not set(t)&{'index','edge','xy','pick','section','owner'},
                    '按实面自动选边时不能另给固定边或落点')
            if t['kind']=='gtol':normalize(t.get('frames'),'plane')
            else:label(t.get('label'))
            if layout is None:
                layout=Layout({},data.G,{k:v['scale'] for k,v in data.views.items()})
                for f in scan.faces:controls.setdefault(face_key(f),[]).append(f['j'])
            ids=controls.get(t['face'],[])
            require(len(ids)==1,'指定支承或被测面的身份不唯一')
            t=_site(data,scan,t,ids[0],layout,limits or CANVAS,used,drawn,seen)
        result.append(t)
    return result


def align_frames(batch,requests):
    """One display refresh for all surface controls, never one rebuild per item."""
    if not requests:return
    from association_guard import perpendicular_frame
    b=batch.b
    view=b.m.ActiveView
    disabled=view is not None and not view.EnableGraphicsUpdate
    try:
        if disabled:view.EnableGraphicsUpdate=True
        b.call(b.m.GraphicsRedraw2)
        for ann,target,v,xy in requests:
            require(perpendicular_frame(ann,target,v,b.move,*xy),
                    '面公差指引线未垂直于指定轮廓')
    finally:
        if disabled:view.EnableGraphicsUpdate=False


def _shape(g):
    if g[1]=='l':return ('line',list(g[8]),list(g[9]))
    require(g[1]=='c','无法核对标注轮廓')
    return ('circle',list(g[9]),g[4]/2.)


def receipt(item,view,name,dimension=None,g=None):
    from geometric_frames import normalize,expected
    r=dict(binding=[view,name],kind=2 if item['kind']=='datum' else 5)
    if r['kind']==2:r['label']=item['label']
    else:r['frames']=expected(normalize(item['frames']))
    if dimension is not None:r['dimension']=dimension
    else:r['shape']=list(_shape(g))
    if hasattr(item,'location'):r['datum_location']=item.location
    if isinstance(item,PlaneMark):
        r.update(owner=item['owner'],tip=list(item['pick']))
        if hasattr(item,'end_plane'):r['end_plane']=item.end_plane
        if hasattr(item,'witness'):r['extension']=True
    return r


def verify(rows,links):
    from turret_witness import real_target
    for r in links:
        key=tuple(r['binding'])
        row=rows.get(key)
        require(row and row['kind']==r['kind'] and len(row.get('targets',()))==1,
                '已确认的基准或公差框缺失或不再唯一关联')
        if 'wall' in r:
            from journal_controls import verify as check_wall
            check_wall(row,r)
            continue
        if r['kind']==2:
            text=''.join(a[0] for a in row['text']).strip()
            require(text==r['label'],'基准代号改变')
        else:
            require(row.get('frames')==r['frames'],'实写的公差行、基准格或数值与批准内容不符')
        target=real_target(row)
        if 'dimension' in r:
            require(target==['dimension',r['dimension']] and
                    rows.get((key[0],r['dimension']),{}).get('kind')==4,'基准或公差引用了其他尺寸')
            if r.get('datum_location'):
                from axis_datum import verify as verify_datum
                verify_datum(row,rows[(key[0],r['dimension'])],r['datum_location'])
            if r['kind']==5:
                from axis_labels import verify as verify_labels
                verify_labels(row,rows[(key[0],r['dimension'])])
            continue
        ty,a,b=r['shape']
        require(target[0]=='edge' and target[1][0]==ty,'基准或公差的几何类型改变')
        s=target[1]
        if ty=='line':
            require(min(max(dist(a,p),dist(b,q)) for p,q in ((s[1],s[2]),(s[2],s[1])))<.002,
                    '基准或面公差与原来实面不符')
        else:
            require(dist(a,s[1])<.002 and abs(b-s[3])<.002,'基准或公差不在原圆边上')
        if r.get('end_plane'):
            from rim_planes import verify as check_end
            check_end(row,target,r)
        if r.get('extension'):require(row.get('witness'),'已批准的公差延长线断开')
        if r.get('tip') and r['kind']==5 and (r.get('extension') or not row.get('witness')):
            require(len(row.get('tips',[]))==1 and dist(r['tip'],row['tips'][0])<.035,
                    '公差箭头从目标实面发生偏移')


class ControlIndex:
    """One native read per view and kind per batch. Targets are checked live."""
    def __init__(self,call):
        self.call=call
        self.by_view={}

    def match(self,view,target,item,selected=None):
        from geometric_frames import capture,expected,normalize
        from association_guard import same_entities,match_dimension
        tag=item['kind']=='datum'
        want=item.get('label') if tag else expected(normalize(item['frames']))
        key=view.GetName2,2 if tag else 5
        if key not in self.by_view:
            rows=[]
            for a in view.GetAnnotations or ():
                if a.GetType!=key[1]:continue
                gt=self.call(a.GetSpecificAnnotation)
                got=self.call(gt.GetLabel) if tag else capture(gt,self.call)
                rows.append((a,got))
            self.by_view[key]=rows
        same=[]
        for a,got in self.by_view[key]:
            conflict=not tag and got!=want and any(
                p['symbol']==q['symbol'] and p['datums']==q['datums'] and
                p['modifiers']!=q['modifiers'] for p in want for q in got)
            if got!=want and not conflict:continue
            refs=a.GetAttachedEntities3 or ()
            match=len(refs)==1 and (match_dimension(view,selected,refs[0]) if selected is not None
                                    else same_entities([target],refs))
            if (not match and not tag and selected is None and len(refs)==1
                    and hasattr(refs[0],'GetStartPoint2')):
                from turret_witness import source
                root,_,_=source(view,a,self.call)
                match=same_entities([target],[root])
            if not match:continue
            require(not conflict,'同要素已有不同实体要求，核实后替换，不可叠加补偿')
            require(not a.IsDangling,'同内容旧标注悬空，不能重复新建')
            same.append(a)
        require(len(same)<=1,'同一要素上有多处内容完全相同的基准或公差框')
        return (same[0] if same else None),(key,want)

    def add(self,entry,ann):
        key,want=entry
        self.by_view[key].append((ann,want))
