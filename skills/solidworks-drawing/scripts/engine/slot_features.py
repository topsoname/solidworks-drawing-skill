"""Straight slots and single rounded ends. Dimensions are in model mm.

A 180-degree arc on its own is insufficient: the trimmed inside cylinder must
share two planar lands and two tangent walls. A pair is a closed straight
slot only if both ends actually share those walls over the measured run.
"""
from collections import defaultdict
from math import dist, hypot, isfinite, pi

from feature_views import _camera, _matches, _ok
from turret_reproject import dot

EPS=.001


def _coord(c,i,z):
    p=list(c)
    p[i]=z
    return p


def _bounds(a,b,c,d):
    return [min(*coords) for coords in zip(a,b,c,d)]+[max(*coords) for coords in zip(a,b,c,d)]


def _end(f,neighbors,ff):
    if f['code'][0]!=4002 or not f.get('rev') or len(neighbors)!=4:return
    props=f.get('props') or ()
    if len(props)!=7 or not all(map(isfinite,props)):return
    normal=props[3:6]
    norm=hypot(*normal)
    if not norm:return
    axis=max(range(3),key=lambda j:abs(normal[j]))
    if abs(normal[axis])/norm<1.-1.e-12:return
    c=_coord(props[:3],axis,0.)
    r=props[6]
    _,area,b=f['code']
    lo,hi=b[axis],b[axis+3]
    h=hi-lo
    if (h<=EPS or r<=EPS or not all(isfinite(u)for u in [*b,area])
        or abs(pi*r*h-area)>.0005*(1+r+h)):return
    i=f['j']
    ids=[q for pair in neighbors if len(pair)==2 and i in pair for q in pair if q!=i]
    if len(set(ids))!=4 or any(j not in ff or ff[j]['code'][0]!=4001 for j in ids):return
    sides=[]
    caps={}
    for j in sorted(ids):
        p=ff[j]
        n=p.get('props')
        if not n or len(n)!=3 or abs(hypot(*n)-1.)>1.e-6:return
        if abs(n[axis])>.99999999:
            z=p['code'][2][axis]
            if abs(z-p['code'][2][axis+3])>EPS or min(abs(z-lo),abs(z-hi))>EPS:return
            caps[int(z>(lo+hi)*.5)]=j
        elif abs(n[axis])<1.e-7:sides.append(j)
        else:return
    if len(sides)!=2 or len(caps)!=2:return
    flanks=[ff[j] for j in sides]
    v=flanks[0]['props']
    if dist(v,[-x for x in flanks[1]['props']])>1.e-6:return
    if abs(flanks[0]['code'][1]-flanks[1]['code'][1])>.0003*(1+h):return
    run=sum(t['code'][1] for t in flanks)/2/h
    if run<EPS:return
    directions=[]
    for direction in (-1,1):
        u=[direction*(v[(j+1)%3]*int((j+2)%3==axis)-v[(j+2)%3]*int((j+1)%3==axis))
           for j in range(3)]
        # Support function of the closed half circle in the positive u half-plane.
        ends=[c[j]+r*sign*(1. if sign*u[j]>=0 else abs(v[j])) for sign in (-1,1) for j in range(3)]
        ends[axis],ends[axis+3]=lo,hi
        if dist(ends,b)>.0018:continue
        for face in flanks:
            start=[c[j]-r*face['props'][j] for j in range(3)]
            stop=[start[j]-u[j]*run for j in range(3)]
            expected=_bounds(*(_coord(p,axis,z) for p in (start,stop) for z in (lo,hi)))
            if dist(expected,face['code'][2])>.0018:break
        else:directions.append(u)
    if len(directions)!=1:return
    planes=[caps[0],caps[1]]
    entrances=[j for j,sign in zip(planes,(-1,1)) if ff[j]['props'][axis]*sign>.999999]
    if not entrances:return
    return dict(end=i,origin=c,axis=axis,interval=[lo,hi],width=round(r*2,6),
                direction=directions[0],flanks=sides,planes=planes,entries=entrances,
                through=len(entrances)==2,run=round(run,5))


def find(faces,bores):
    ff=faces if isinstance(faces,dict) else {f['j']:f for f in faces}
    grouped=defaultdict(list)
    for key,pairs in bores.items():
        i=int(key)
        end=_end(ff[i],pairs,ff) if i in ff else None
        if end:grouped[tuple(end['flanks'])].append(end)
    slots=[]
    for flanks,rows in grouped.items():
        rows.sort(key=lambda r:r['origin'])
        a=rows[0]
        shared={k:a[k] for k in ('axis','interval','width','planes','entries','through','run')}
        if len(rows)==2:
            b=rows[1]
            if (any(b[key]!=val for key,val in shared.items()) or
                dist(a['direction'],[-x for x in b['direction']])>1.e-6 or
                dist(b['origin'],[x-a['run']*v for x,v in zip(a['origin'],a['direction'])])>EPS):
                continue
        elif len(rows)!=1:continue
        slots.append(dict(**shared,ends=[r['end'] for r in rows],origins=[r['origin'] for r in rows],
                         direction=a['direction'],flanks=list(flanks),
                         kind='obround' if len(rows)==2 else 'round_end'))
    return sorted(slots,key=lambda v:(v['axis'],v['origins'],v['interval']))


def suggestions(features,keys):
    return [dict(kind=s['kind'],ends=[keys[i] for i in s['ends']],width=s['width'],
                 entries=[keys[i] for i in s['entries']],flanks=[keys[i] for i in s['flanks']],
                 depth=round(s['interval'][1]-s['interval'][0],5),through=s['through'],
                 **(dict(center_distance=s['run'],overall=round(s['width']+s['run'],6))
                    if len(s['ends'])==2 else {}))
            for s in features]


def _project(m,p):
    return [1000*m[j+9]+m[12]*dot(p,m[j:9:3]) for j in (0,1,2)]


def _pair(points,expected,tol):
    return (len(points)==len(expected)==2 and
            any(all(dist(a,b)<=tol for a,b in zip(row,expected)) for row in (points,points[::-1])))


def _cylinder(f):
    return dict(bounds=f['code'][2],area=f['code'][1],diameter=f['props'][6]*2,
                center=f['props'][:3],direction=f['props'][3:6])


def same_cylinder(ref,t):
    """Check the exact half-cylinder again in the native proof (mixed API units)."""
    if not (len(ref)==5 and ref[:2]==['face',4002] and len(ref[4])==7
            and abs(ref[2]-t['area'])<.002 and dist(ref[3],t['bounds'])<.002):return False
    p=ref[4]
    j=max(range(3),key=lambda d:abs(t['direction'][d]))
    return (abs(p[6]*2000-t['diameter'])<.001 and abs(abs(p[j+3])-1)<.000001
            and all(abs(p[z+3])<.000001 and abs(t['center'][z]-p[z]*1000)<.001
                    for z in range(3) if z!=j))


def same_arc(ref,m):
    if not (len(ref)==3 and ref[0]=='edge' and len(ref[1])==7 and ref[1][0]=='circle'
            and len(ref[2])==2 and abs(abs(ref[1][4])-pi)<.00004
            and _pair(ref[1][5:7],m['tangents'],.002)
            and dist(ref[1][1],m['xyz'])<.001 and abs(ref[1][3]*2-m['d'])<.001):return False
    return (sum(same_cylinder(f,m['half']) for f in ref[2])==1 and
            sum(f[:2]==['face',4001] and dist(f[3],m['land'])<.002
                and dist(f[4],m['normal'])<.00001 for f in ref[2])==1)


def _tangent(p,n,r):
    return [x-r*y for x,y in zip(p,n)]


def _front(k,entry,s,ff,edges,m):
    f=ff[entry]
    if dist(m[2:9:3],f['props'])>.000001:return
    z=s['interval'][s['planes'].index(entry)]
    r=s['width']/2
    tol=EPS*m[12]+.00001
    marks=[]
    walls=[]
    ids=[]
    for i,c in zip(s['ends'],s['origins']):
        pair=edges.get((i,entry),())
        if len(pair)!=1:return
        g=pair[0]
        p=_coord(c,s['axis'],z)
        tangents=[_tangent(p,ff[j]['props'],r) for j in s['flanks']]
        if not (len(g)>=10 and g[1]=='c' and abs(g[4]-s['width'])<EPS
                and abs(abs(g[5])-180)<.002 and dist(g[9],p)<EPS
                and _matches(m,p,[g[2],g[3],g[6]])
                and _pair(g[7:9],[_project(m,t) for t in tangents],tol)):return
        marks.append(dict(xyz=p,d=s['width'],p=g[2:4],z=g[6],tangents=tangents,
                          half=_cylinder(ff[i]),land=f['code'][2],normal=f['props']))
        ids.append(g[0])
    for j,start in zip(s['flanks'],marks[0]['tangents']):
        pair=edges.get((j,entry),())
        if len(pair)!=1:return
        g=pair[0]
        stop=[a-s['run']*v for a,v in zip(start,s['direction'])]
        if not (len(g)>=10 and g[1]=='l' and _pair(g[8:10],(start,stop),EPS)
                and _matches(m,g[8],(g[2],g[3],g[6]))
                and _matches(m,g[9],(g[4],g[5],g[7]))):return
        walls.append(g[0])
    plan=dict(k=k,kind=len(ids)+1,connect=len(ids)-1,ix=ids,members=marks,
              slot_ends=s['ends'],lip=entry,flank_edges=walls)
    if len(ids)==2:
        from math import atan2
        a,b=(m['p'] for m in marks)
        plan['rotation']=atan2(b[1]-a[1],b[0]-a[0])
    return plan


def _index(data):
    for k,items in data.G.items():
        meta=data.views[k]
        m=_camera(meta)
        if not m or meta.get('type',7) not in (4,5,6,7,8):continue
        rows=defaultdict(list)
        for j,g in items.items():
            pair=data.A[k].get(j,())
            if len(pair)==2 and all(i>=0 for i in pair) and g[0]==j:
                rows[tuple(pair)].append(g)
                rows[tuple(reversed(pair))].append(g)
        yield k,rows,m


def front_options(index,slot,faces,view=None,land=None):
    for k,edges,m in index:
        if view is not None and k!=view:continue
        for entry in slot['entries']:
            if land is not None and entry!=land:continue
            row=_front(k,entry,slot,faces,edges,m)
            if row:yield row


def _section(k,items,m,s,ff):
    """A longitudinal cut intersects each end at the apex, not at a tangent.

    The generated cut edges can have no persistent model face. Prove both
    quadrant arcs, including section depth, and their shared generator before
    selecting the *original* half cylinder. Never draw hidden axes on an
    unrelated side outline just because its projection would fit.
    """
    n=m[2:9:3]
    if abs(n[s['axis']])>.000001 or abs(dot(n,s['direction']))>.000001:return []
    r=s['width']/2
    tol=EPS*m[12]+.00001
    rows=[]
    for seq,(i,c) in enumerate(zip(s['ends'],s['origins'])):
        core=[_coord(c,s['axis'],z) for z in s['interval']]
        sign=1 if seq==0 else -1
        tips=[[a+sign*r*b for a,b in zip(p,s['direction'])] for p in core]
        generators=[g for g in items.values() if len(g)>=10 and g[1]=='l'
                    and _pair(g[8:10],tips,EPS)
                    and _matches(m,g[8],(g[2],g[3],g[6])) and _matches(m,g[9],(g[4],g[5],g[7]))]
        if len(generators)!=1:continue
        for p,t in zip(core,tips):
            arc=[_project(m,t),_project(m,_tangent(p,n,r))]
            matches=[g for g in items.values() if len(g)>=10 and g[1]=='c'
                     and abs(g[4]-s['width'])<EPS and abs(abs(g[5])-90)<.002
                     and dist(g[9],p)<EPS and _matches(m,p,[g[2],g[3],g[6]])
                     and _pair(g[7:9],arc,tol)]
            if len(matches)!=1:break
        else:
            center=[_project(m,p)[:2] for p in core]
            if dist(*center)>.05:
                rows.append(dict(k=k,kind=15,slot_end=i,axis=center,half=_cylinder(ff[i])))
    return rows


def _overlap(a,b):
    from turret_sw_centers import axis_delta
    if axis_delta(a,b)>.005:return False
    j=max((0,1),key=lambda z:abs(a[0][z]-a[1][z]))
    l,h=sorted(p[j] for p in a)
    u,v=sorted(p[j] for p in b)
    return min(h,v)-max(l,u)>-.01


def plan(data,faces,bores,existing=(),preferred=None):
    ff=faces if isinstance(faces,dict) else {f['j']:f for f in faces}
    slots=find(ff,bores)
    if not slots:return [],[]
    preferred=preferred or {}
    problems=[]
    fronts=list(_index(data))
    sections=[(k,data.G[k],_camera(meta)) for k,meta in data.views.items()
              if meta.get('type')==2 and k in data.G]
    todo=[]
    by_view=defaultdict(list)
    for s in slots:
        ids=s['ends']
        if not all(_ok(ff[i],'location') for i in ids+s['flanks']):continue
        view,land=preferred.get(tuple(ids),(None,None))
        options=list(front_options(fronts,s,ff,view,land))
        if not options:
            problems.append(['槽中心',ids,'找不到两侧切边和全部端弧均可见的同一入口'])
        else:
            def score(row):
                k=row['k']
                v='FULRDB'
                return -data.views[k]['scale'],v.index(k) if k in v else len(v),k
            r=min(options,key=score)
            old=[x for x in existing if x['k']==r['k'] and x.get('slot_ends')==ids]
            other=[x for x in existing if x['k']==r['k'] and x.get('kind') in (2,3,4)
                   and set(r['ix']).intersection(x.get('ix',()))]
            if len(old)==1 and other==old and old[0]['ix']==r['ix'] and old[0]['members']==r['members']:
                pass
            elif old or other:
                problems.append(['槽中心',ids,'当前视图中已有不同归属的中心符号'])
            else:todo.append(r)
        for k,items,m in sections:
            if not m:continue
            axes=_section(k,items,m,s,ff)
            if axes and len(axes)!=len(ids):
                problems.append(['槽剖视',k,ids,'仅一端通过剖切位置校核，核实局部裁剪'])
                continue
            by_view[k].extend(axes)
    for k,axes in by_view.items():
        prev=[r for r in existing if r['kind']==15 and r['k']==k]
        for r in axes:
            hits=[e for e in axes+prev if e is not r and _overlap(e['axis'],r['axis'])]
            if not hits:todo.append(r)
            elif len(hits)!=1 or hits[0].get('slot_end')!=r['slot_end'] or hits[0]['axis']!=r['axis']:
                problems.append(['槽剖视',k,r['slot_end'],'轴线投影重合，核实深度和原有归属'])
    return todo,problems


def _annotations(v,kind):
    from association_guard import require
    items={}
    for a in v.GetAnnotations or ():
        if a.GetType!=kind:continue
        key=a.GetName
        require(key and key not in items,'原生标注名称不唯一')
        items[key]=a
    return items


def _trim(batch,v,kind,keep):
    from association_guard import require
    current=_annotations(v,kind)
    require(set(keep).issubset(current),'原生操作改变了先前标注')
    for key in current.keys()-set(keep):
        require(batch.api['remove'](batch.b.m,current[key]),'不能清理自动附带的槽中心标注')
    require(_annotations(v,kind).keys()==set(keep),'清理原生附带项后已有标注发生改变')


def _face_ok(face,scan,row):
    if not hasattr(face,'GetSurface') or scan.matchf(face)!=row['slot_end']:return False
    from turret_sw_centers import value
    from turret_scan import face_bounds
    s=value(face.GetSurface)
    if int(value(s.Identity))!=4002 or not value(face.FaceInSurfaceSense):return False
    t=['face',4002,value(face.GetArea)*1.e6,[x*1000. for x in face_bounds(face)],value(s.CylinderParams)]
    return same_cylinder(t,row['half'])


def _insert(doc,view,scan,row):
    from association_guard import require
    from turret_sw_centers import value
    doc.ClearSelection2(True)
    try:
        require(doc.ActivateView(view.GetName2),'不能激活槽剖视图')
        sm=doc.SelectionManager
        data=sm.CreateSelectData
        data.View=view
        face=scan.face_at(row['slot_end'])
        require(face.Select4(False,data) and sm.GetSelectedObjectCount2(-1)==1,
                '截面槽端原始模型面选择失败')
        owner=sm.GetSelectedObjectsDrawingView2(1,-1)
        require(owner and owner.GetName2==view.GetName2 and _face_ok(sm.GetSelectedObject6(1,-1),scan,row),
                '选中的半圆柱面或剖视图归属改变')
        # This call can create *many* lines. The returned object is sometimes
        # a sibling on a different opening. Read back the view instead.
        value(doc.InsertCenterLine2)
    finally:
        doc.ClearSelection2(True)


def _read_axes(v,scan,table,before):
    import turret_sw_centers as native
    from association_guard import require
    result={}
    axes=_annotations(v,15)
    for name,a in axes.items():
        if name in before:continue
        refs=a.GetAttachedEntities3 or ()
        if len(refs)!=1 or not hasattr(refs[0],'GetSurface'):continue
        i=scan.matchf(refs[0])
        if i not in table:continue
        r=table[i]
        require(i not in result and not a.IsDangling and _face_ok(refs[0],scan,r),
                '槽端中心线重复或还原到另一个圆柱面')
        line=native.line_display(a.GetSpecificAnnotation)
        require(native.axis_covers(r['axis'],(line[:2],line[2:])), '原生轴线未覆盖槽端实际深度')
        result[i]=dict(r,name=name,line=line)
    return result


def _axes(batch,scan,k,rows,plans,issues):
    from association_guard import require
    from turret_sw_centers import line_display
    v=batch.b.V[k]
    table={r['slot_end']:r for r in rows}
    before={name:line_display(a.GetSpecificAnnotation) for name,a in _annotations(v,15).items()}
    try:
        require(not any(_overlap(r['axis'],(line[:2],line[2:])) for r in rows for line in before.values()),
                '已有原生轴线占据同一投影，请核实归属')
        done={}
        for i,r in table.items():
            if i in done:continue
            _insert(batch.b.m,v,scan,r)
            done=_read_axes(v,scan,table,before)
        keep=set(before)|{r['name'] for r in done.values()}
        _trim(batch,v,15,keep)
        after=_annotations(v,15)
        require(all(dist(line_display(after[name].GetSpecificAnnotation),line)<.003
                    for name,line in before.items()),'原有中心线被自动移动')
        actual=_read_axes(v,scan,table,before)
        require(actual==done,'清理后槽端中心线改变')
    except Exception as exc:
        _trim(batch,v,15,before)
        issues.append(['槽剖视',k,sorted(table),str(exc)[:150]])
        return
    plans.extend(done.values())
    missing=sorted(table.keys()-done.keys())
    if missing:issues.append(['槽剖视',k,missing,'无可独立挂接的原生轴线'])


def apply(batch,data,scan,plans,issues,preferred=None):
    """Add only verified native marks/axes to the current unsaved working copy."""
    import turret_sw_centers as native
    from association_guard import require
    rows,problems=plan(data,scan.faces,scan.bores,plans,preferred)
    start=len(plans)
    if rows:batch.api['require_copy'](batch.b.m)
    axes=defaultdict(list)
    for row in rows:
        k=row['k']
        if row['kind']==15:
            axes[k].append(row)
            continue
        v=batch.b.V[k]
        before=_annotations(v,13)
        try:
            for i in row['ix']+row['flank_edges']:batch.verify_edge(k,i)
            native.create_group(batch.b,k,row)
            require(_annotations(v,13).keys()==(before.keys()|{row['name']})
                    and row['name'] not in before,'原有标注被合并或替换')
        except Exception as exc:
            _trim(batch,v,13,before)
            problems.append(['槽中心',k,row['slot_ends'],str(exc)[:150]])
            continue
        plans.append(row)
    for k,items in axes.items():_axes(batch,scan,k,items,plans,problems)
    for item in problems:
        if item not in issues:issues.append(item)
    return len(plans)-start
