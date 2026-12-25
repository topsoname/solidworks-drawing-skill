"""SOLIDWORKS section scope, keyed to an occurrence in a specific new view.

Call prepare() read-only on the approved inputs, then apply() on the
working copy only. Rebuild at the normal batch boundary, call verify(),
and verify again on reopen. The caller supplies functional roles; never
classify rings by diameter or by their path.
"""
from math import cos, sin, dist, isfinite
from ntpath import normcase, normpath
from section_scope import evaluate, direction, distance, product, LONG, REGIONS
from turret_interfaces import _move, project, norm, sub


def _v(x):
    return x() if type(x).__name__ in ('method','builtin_function_or_method') else x


def _need(test,message):
    if not test:raise ValueError(message)


def _transform(component):
    a=list(_v(_v(component.Transform2).ArrayData))[:13]
    _need(len(a)==13 and all(map(isfinite,a)) and abs(a[12]-1.)<1.e-8,'检查实例刚体变换')
    basis=[a[i:i+3] for i in (0,3,6)]
    _need(all(abs(product(p,q)-(i==j))<1.e-7 for i,p in enumerate(basis)
              for j,q in enumerate(basis)), '装配变换方向轴不正交')
    return a


def _identity(part):
    path=_v(part.GetPathName)
    _need(path and str(path).lower().endswith('.sldprt'),'只处理本装配的直接零件实例')
    return (_v(part.Name2),int(_v(part.GetID)),normcase(normpath(path)),
            _v(part.ReferencedConfiguration),tuple(round(x,10) for x in _transform(part)))


def _plane(parent,view,line):
    # SW may return the full trace or just its two collinear arrow stubs.
    raw=_v(line.GetLineInfo) or ()
    _need(len(raw) in (6,12) and not _v(line.GetPartialSection) and not _v(line.IsAligned)
          and not _v(line.GetDisplayOnlySurfaceCut),'仅对直线全剖设置整件的剖切范围')
    a,b=[_v(_v(v.ModelToViewTransform).ArrayData) for v in (parent,view)]
    pos=_v(parent.Position)
    normal=direction(b[2:9:3])
    _need(len(a)>=13 and a[12]>0 and abs(product(normal,direction(a[2:9:3])))<1.e-7,
          '子视图与切面法向不对应')
    angle=_v(parent.Angle)
    def world(x,y,z):
        _need(abs(z)<1.e-7,'剖切线偏离母视图')
        u=1000*(x*cos(angle)-y*sin(angle)-(a[9]-pos[0])/a[12])
        v=1000*(x*sin(angle)+y*cos(angle)-(a[10]-pos[1])/a[12])
        return tuple(u*a[i]+v*a[i+1] for i in (0,3,6))
    points=[world(*raw[i:i+3]) for i in range(0,len(raw),3)]
    _need(max(dist(points[0],p) for p in points)>.001 and
          all(distance(p,points[0],normal)<.0005 for p in points),
          '剖切线不是同一平面或方向已发生改变')
    return normal,points[0]


def _read(view,names):
    line=_v(view.GetSection)
    parent=_v(view.GetBaseView)
    _need(line and parent and _v(_v(line.GetView).GetName2)==_v(parent.GetName2)
          and _v(_v(line.GetSectionView).GetName2)==_v(view.GetName2),
          '当前剖视图、剖切线和母视图不对应')
    _need(not _v(line.ExcludeFasteners),'整图的紧固件排除开关已启用，先核对其适用范围')
    asm=_v(parent.ReferencedDocument)
    _need(asm and _v(asm.GetType)==2 and _v(asm.GetPathName),'需要已解析且已保存的装配体')
    conf=_v(parent.ReferencedConfiguration)
    cfg=_v(_v(asm.ConfigurationManager).ActiveConfiguration)
    _need(conf and _v(view.ReferencedConfiguration)==conf==_v(cfg.Name),'当前装配配置与剖视图不符')
    path=normcase(normpath(_v(asm.GetPathName)))
    _need(normcase(normpath(_v(_v(view.ReferencedDocument).GetPathName)))==path,'子视图模型已变更')
    normal,point=_plane(parent,view,line)
    current={}
    for excluded in _v(line.GetExcludedComponents) or ():
        key=_identity(excluded)
        _need(key[0] not in current,'已有排除实例重名')
        current[key[0]]=key
    instances={}
    ids={}
    for name in set(names)|current.keys():
        component=asm.GetComponentByName(name)
        _need(component and not _v(component.IsSuppressed),'实例缺失、压缩或未解析')
        key=_identity(component)
        _need(name==key[0] and current.get(name,key)==key,'实例路径、配置或标识不符')
        _need(not line.GetDontCutAllInstances(component),'不能把单个实例的处理推广到全部实例')
        instances[name]=component
        ids[name]=key
    stamp=(path,conf,_v(parent.GetName2),_v(view.GetName2),tuple(round(v,9) for v in normal),
           round(product(normal,point),6))
    return line,normal,point,instances,ids,set(current),stamp


def _cylinder(faces):
    """Prove a complete plain pin or a complete straight sleeve."""
    from math import pi
    if len(faces) not in (3,4):return None
    ends=[]
    walls=[]
    for face in faces:
        s=_v(face.GetSurface)
        if _v(s.Identity)==4002:
            p=list(_v(s.CylinderParams))
            walls.append((p[6]*1000,_v(face.GetArea)*1.e6))
            continue
        if _v(s.Identity)!=4001:return None
        edges=_v(face.GetEdges) or ()
        if len(edges)!=len(faces)-2:return None
        rims=[]
        for edge in edges:
            c=_v(edge.GetCurve)
            if not c or not _v(c.IsCircle):return None
            vals=_v(c.CircleParams)
            rims.append((tuple(x*1000. for x in vals[:3]),vals[6]*1000))
        (a,R)=max(rims,key=lambda q:q[1])
        if R<=0:return None
        r=0.
        if len(rims)==2:
            b,r=min(rims,key=lambda q:q[1])
            if dist(a,b)>.0005 or not 0<r<R:return None
        if abs(_v(face.GetArea)*1.e6-pi*(R*R-r*r))>.0005:return None
        ends.append((a,r,R))
    if len(ends)!=2:return None
    (a,r,R),(b,q,Q)=ends
    h=dist(a,b)
    if h<.001 or abs(q-r)+abs(Q-R)>.0005:return None
    for (actual,area),wanted in zip(sorted(walls),[r,R] if r else [R]):
        if abs(actual-wanted)>.0005 or abs(area-2*pi*h*wanted)>.001:return None
    return a,b,r,R


def _witness(geometry,place,n,p):
    from math import pi, sqrt
    a,b,r,R=geometry
    a,b=place(a),place(b)
    axis=direction(sub(b,a))
    if abs(product(axis,n))>1.-1.e-10:
        # A transverse pin must contain one disk. A transverse sleeve
        # contains one annular patch even when it shares a shaft axis.
        t=product(sub(p,a),n)/product(axis,n)
        if not .0005<t<dist(a,b)-.0005:return None
        center=tuple(x+t*u for x,u in zip(a,axis))
        extent=[R*sqrt(max(0.,1.-v*v)) for v in n]
        bbox=tuple(x+s*y for s in (-1,1) for x,y in zip(center,extent))
        return dict(boxes=[bbox],area=pi*(R*R-r*r),center=center,inside=r,outside=R,
                    profile='annulus' if r else 'disk')
    if max(distance(x,p,n) for x in (a,b))>.0005:return None
    if abs(product(n,axis))>1.e-8:return None
    span=direction([n[i-2]*axis[i-1]-n[i-1]*axis[i-2] for i in range(3)])
    boxes=[]
    quads=[]
    for sign in ((-1,1) if r else (1,)):
        vertices=[tuple(x+sign*u*rad for x,u in zip(point,span))
                  for rad in (r if r else -R,R) for point in (a,b)]
        quads.append(vertices)
        boxes.append(tuple(fn(c) for fn in (min,max) for c in zip(*vertices)))
    return dict(boxes=boxes,quads=quads,area=(R-r if r else 2*R)*dist(a,b),
                profile='sleeve' if r else 'bar')


def _touch(a,b):
    """Only pairs of verified cylinder sections, never just bounding boxes."""
    from math import dist
    if a['profile'] in ('disk','annulus') and b['profile'] in ('disk','annulus'):
        return (dist(a['center'],b['center'])<.0005 and
                min(abs(a['outside']-b['inside']),abs(b['outside']-a['inside']))<.0005)
    # Rectangles include opposite sides of the same longitudinal sleeve.
    # Require shared line of positive length and material on opposite sides.
    for one in a.get('quads',()):
        for two in b.get('quads',()):
            for i,p in enumerate(one):
                ux=direction(sub(one[i-2],p))
                uy=direction(sub(one[i^1],p))
                for dx,dy,s in [(ux,uy,dist(one[i-2],p)),(uy,ux,dist(one[i^1],p))]:
                    if max(product(sub(t,p),dy) for t in two)>.0005:continue
                    hit=[product(sub(t,p),dx) for t in two if distance(t,p,dy)<.0005]
                    if len(hit)==2 and min(s,max(hit))-max(0.,min(hit))>.0005:return True
    return False


def _style(h):
    v=(_v(h.Pattern),float(_v(h.Angle)),float(_v(h.Scale2)))
    _need(v[0] and all(map(isfinite,v[1:])) and v[2]>0,'剖面图案、角度或比例无效')
    return v


def _same(a,b):
    return (a[0]==b[0] and abs(sin(a[1]-b[1]))<1.e-6 and
            abs(a[2]-b[2])<=max(a[2],b[2])*1.e-6)


def _bearing_contacts(groups,styles):
    """Compare native pattern identities in place. Scale2 is not a measured pitch."""
    results={}
    pending=[]
    for key,g in groups.items():
        rings=[]
        links=[]
        unread=[]
        for k,role in g['roles'].items():
            if role=='rolling_element':continue  # Verified by the excluded occurrence set.
            if not styles.get(k):
                unread.append(k)
                continue
            (rings if role=='bearing_ring' else links).append(k)
            _need(all(_same(styles[k][0],v) for v in styles[k]),'同件不同剖面块不一致 '+k)
        if rings:
            base=styles[rings[0]][0]
            for k in rings[1:]:
                _need(_same(base,styles[k][0]),'同套轴承的套圈剖面线不一致 '+key+' / '+k)
            for k in links:
                seen=styles[k][0]
                _need(base[0]==seen[0] and not _same(base,seen),
                      '须核实配套件和套圈实际线距、方向 '+key+' / '+k)
        results[key]=dict(rings=rings,accessories=links,unread=unread)
        pending.extend('bearing_hatch_unread:'+k for k in unread)
    return results,pending


def _contrast(expected,styles,groups=None):
    from itertools import combinations
    pairs=[]
    for name,values in styles.items():
        _need(all(_same(values[0],x) for x in values[1:]),'同一零件的剖面线不一致')
    same_set={name:key for key,g in (groups or {}).items() for name,role in g['roles'].items()
              if role=='bearing_ring'}
    for a,b in combinations(sorted(styles),2):
        if a in same_set and same_set.get(b)==same_set[a]:continue
        if not _touch(expected[a],expected[b]):continue
        x,y=styles[a][0],styles[b][0]
        _need(not _same(x,y),'相邻零件的剖面线未分开 '+a+' / '+b)
        pairs.append([a,b])
    return pairs


def _check_lining(view,expected,styles=None):
    """A section-face proxy may have no GetComponent, so use actual patches."""
    if not expected:return []
    patches=[]
    hatches=list(_v(view.GetFaceHatches) or ())
    for h in hatches:
        f=_v(h.Face)
        _need(f is not None,'读不到剖面线关联的实体面')
        bb=tuple(x*1000 for x in _v(f.GetBox))
        area=_v(f.GetArea)*1.e6
        _need(len(bb)==6 and all(map(isfinite,bb+(area,))),'剖面块范围或面积无效')
        patches.append((bb,area,bool(h.Pattern) and not h.SolidFill))
    verified=[]
    used=set()
    for name,w in expected.items():
        for target in w['boxes']:
            ids=[i for i,(b,_,_) in enumerate(patches) if dist(b,target)<.003]
            if w['cut']:
                _need(len(ids)==1 and ids[0] not in used,'圆柱或圆环剖面块缺少、重复或归属不明')
                j=ids[0]
                used.add(j)
                if styles is not None:styles.setdefault(name,[]).append(_style(hatches[j]))
                _,area,pattern=patches[j]
                _need(abs(area-w['area'])<.002 and pattern,'圆柱或圆环剖面面积或图案不符')
            else:
                _need(not ids,'未剖切组件仍有剖面线')
        verified.append(name)
    return sorted(verified)


def _coaxial(part):
    # Use one confirmed axis only. Secondary bores/fillet cylinders or an
    # inactive configuration require feature-specific evidence.
    doc=_v(part.GetModelDoc2)
    _need(doc and _v(doc.GetType)==1,'必须能访问实例的零件实体')
    conf=_v(_v(doc.ConfigurationManager).ActiveConfiguration)
    _need(_v(conf.Name)==_v(part.ReferencedConfiguration),'零件活动配置与实例不符')
    solids=doc.GetBodies2(0,False) or ()
    _need(len(solids)==1,'多实体零件须逐体核对')
    ref=None
    faces=_v(solids[0].GetFaces) or ()
    for f in faces:
        surface=_v(f.GetSurface)
        if _v(surface.Identity)!=4002:continue
        p=tuple(_v(surface.CylinderParams))
        pt=tuple(q*1000 for q in p[:3])
        axis=direction(p[3:6])
        if ref is None:
            ref=pt,axis
        elif (abs(product(axis,ref[1]))<1.-1.e-10 or
              norm(project(sub(pt,ref[0]),ref[1]))>.0005):
            return None
    if not ref:return None
    return *ref,_cylinder(faces)


def prepare(view,roles,*,alternate=False,bearings=None):
    """Only list confirmed roles of reached top-level part instances.

    An unknown axis or a requested local cut is left unchanged. Global
    fastener exclusion and 'all instances' flags are never changed.
    """
    groups={}
    if bearings is not None:
        from bearing_section import bind
        roles,_,groups=bind(bearings,roles,None,native=True)
    _need(isinstance(roles,dict) and roles and all(isinstance(k,str) and k for k in roles),
          '按装配中的实例名给出本剖面所涉零件的用途')
    _need(type(alternate)==bool,'是否按相邻组件交错剖面线必须明确')
    line,n,p,items,ids,old,stamp=_read(view,roles)
    parts=[]
    axes={}
    rings={}
    for name,role in roles.items():
        row=dict(name=name,role=role)
        if isinstance(role,dict):
            _need(set(role)<={'role','reveal'},'仅指定用途和需揭示的结构，轴线从实体读取')
            row.update(role)
        _need(isinstance(row['role'],str) and row['role'] not in REGIONS,'不能按局部区域排除整件')
        if row['role'] in LONG or row['role'] in ('spacer','bush','sleeve','bearing_ring','bearing_accessory'):
            component=items[name]
            key=ids[name][2:4]
            if key not in axes:axes[key]=_coaxial(component)
            if axes[key]:
                point,axis,ring=axes[key]
                local=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]
                place,rotate=_move(_transform(component),local)
                row.update(point=place(point),direction=rotate(axis))
                if ring and row['role']=='bearing_ring':
                    _need(ring[2]>0,'已确认为实心柱的实例不能充当套圈 '+name)
                if ring:rings[name]=_witness(ring,place,n,p)
        parts.append(row)
    r=evaluate(dict(parts=parts,normal=n,point=p))
    wanted=set(old)
    for row in r['parts']:
        if row['mode']=='uncut':wanted.add(row['name'])
        elif row['mode']=='cut':wanted.discard(row['name'])
    lining={row['name']:dict(rings[row['name']],cut=row['mode']=='cut') for row in r['parts']
            if row['mode'] in ('cut','uncut') and rings.get(row['name'])}
    if old and not wanted:
        r['issues'].append('empty_scope_requires_new_view')
    return dict(result=r,identities=ids,before=sorted(old),after=sorted(wanted),stamp=stamp,
                lining=lining,alternate=alternate,bearings=groups)


def _match(view,plan):
    line,_,_,items,ids,existing,stamp=_read(view,plan['identities'])
    _need(ids==plan['identities'] and stamp==plan['stamp'],'实例、配置、位置或剖切面已变化，请重算')
    return line,items,sorted(existing)


def apply(doc,view,plan,*,require_copy,dispatch_array=None):
    """Apply once. No rebuild, save, activation or global option changes."""
    require_copy(doc)
    _need(_v(doc.GetType)==3 and not _v(doc.IsOpenedReadOnly),'仅写入可编辑的工程图工作副本')
    active=_v(doc.GetFirstView)
    matched=False
    while active:
        if active==view:
            matched=True
            break
        active=_v(active.GetNextView)
    _need(matched,'待处理的剖视图不在工作副本的当前图纸')
    line,items,existing=_match(view,plan)
    change=existing!=plan['after']
    if change:
        _need(existing==plan['before'],'原有排除范围有变，先重新读取')
        _need(plan['after'],'此版不接受空的排除集，保留原视图，另建正确范围后再迁移标注')
        if dispatch_array is None:
            from runner import vecd as dispatch_array
        if hasattr(line,'_FlagAsMethod'):line._FlagAsMethod('SetExcludedComponents')
        ok=line.SetExcludedComponents(dispatch_array([items[k] for k in plan['after']]))
        _need(ok,'原生剖切范围写入失败，请保留原图')
    if plan.get('alternate') and not _v(line.GetAutoHatch):
        if hasattr(line,'_FlagAsMethod'):line._FlagAsMethod('SetAutoHatch')
        line.SetAutoHatch(True)
        change=True
    return change


def verify(view,plan):
    """Verify the actual excluded instances after the caller's rebuild.

    The face regions and local cuts must still be checked geometrically.
    """
    line,_,actual=_match(view,plan)
    _need(actual==plan['after'],'重建后剖视图的实例排除范围不符')
    r=plan['result']
    alternate=plan.get('alternate',False)
    if alternate:_need(_v(line.GetAutoHatch),'未保留按组件交错剖面线的设置')
    groups=plan.get('bearings',{})
    styles={} if alternate or groups else None
    checked=_check_lining(view,plan['lining'],styles)
    bearings,pending=_bearing_contacts(groups,styles)
    pairs=_contrast(plan['lining'],styles,groups) if alternate else []
    def by_profile(*profiles):
        return [name for name in checked if plan['lining'][name]['profile'] in profiles]
    return dict(excluded=actual,issues=r['issues']+pending,local=r['local'],hatch_contacts=pairs,
                bearings=bearings,
                annuli_checked=by_profile('sleeve','annulus'),
                transverse_checked=by_profile('disk','annulus'),bars_checked=by_profile('bar'))
