"""按实际投影轮廓整理尺寸链、孔中心线与孔标注。所有纸面长度单位为 mm。"""
from collections import defaultdict
from math import atan2, cos, degrees, dist, hypot, pi, sin
from statistics import median


def _between_witnesses(row,u,v,lane,span,choices):
    """同长尾线、窄段和公差框只凭跨距不能区分。查两端真实相交的界线。"""
    if not choices:return
    # 不用文字位置或图元顺序。框边只接触尺寸线时，真实穿过尺寸线的界线优先。
    hits=[]
    for a,b,c,d in row['line']:
        p,q=a*u+b*v,c*u+d*v
        if abs(p-q)>.005:continue
        lo,hi=sorted((b*u-a*v-lane,d*u-c*v-lane))
        if hi-lo<.01 or lo>.005 or hi<-.005:continue
        hits.append(((p+q)*.5,lo<-.005 and hi>.005))
    pairs=[(x,y,int(a)+int(b)) for x,a in hits for y,b in hits if abs(y-x-span)<.005]
    if not pairs:
        # A simple span with hidden/oblique witnesses is usable only when unique.
        return choices[0] if len(choices)==1 else None
    best=max(r for _,_,r in pairs)
    runs=[(a,b) for a,b in choices if any(
        rank==best and abs(x-a)<.005 and abs(y-b)<.005 for x,y,rank in pairs)]
    if len(runs)==1:return runs[0]


def interval(row,scale):
    """由真实尺寸段还原方向与两端点，跳过箭头外伸段、公差框和界线。"""
    if row['t']!=4 or row.get('type') not in (2,11,12) or row.get('hole') or row.get('ref') or row.get('over'):
        return
    if not row.get('text') or not row.get('line'):return
    if any(isinstance(t[0],str) and ('<MOD-DIAM>' in t[0] or t[0].lstrip().startswith(('⌀','Φ','Ø')))
           for t in row['text'] if t):return
    theta=row['text'][0][-1]%pi
    if abs(theta-pi)<.0001:theta=0.
    u,v=cos(theta),sin(theta)
    x,y=row['p'][:2]
    lane=y*u-x*v
    span=abs(scale*row['value'])
    if span<.01:return
    actual=[]
    for a,b,c,d in row['line']:
        if max(abs(b*u-a*v-lane),abs(d*u-c*v-lane),abs(dist((a,b),(c,d))-span))>.004:continue
        lo,hi=sorted((a*u+b*v,c*u+d*v))
        actual.append((lo,hi))
    pair=_between_witnesses(row,u,v,lane,span,actual)
    if not pair:return
    lo,hi=pair
    return dict(lo=lo,hi=hi,lane=lane,t=x*u+y*v,angle=round(degrees(theta),4),axis=(u,v))


def station(span,at=None,lane=None):
    x,y=span['axis']
    mid=at if at is not None else (span['lo']+span['hi'])/2.
    off=span['lane'] if lane is None else lane
    return round(mid*x-off*y,5),round(mid*y+off*x,5)


def shared_runs(rows,scale,gap=12.):
    """同向、端点相接、起算相容才共线。重合区段留在独立层。"""
    groups=defaultdict(list)
    for key,row in rows.items():
        s=interval(row,scale)
        if s:groups[s['angle']].append((s['lo'],s['hi'],s['lane'],key))
    for items in groups.values():
        chains=[]
        for lo,hi,lane,key in sorted(items):
            eligible=[c for c in chains if abs(c[-1][1]-lo)<.015 and
                      max(abs(t[2]-lane) for t in c)<=gap]
            if eligible:
                block=min(eligible,key=lambda c:(abs(c[-1][2]-lane),-len(c)))
            else:
                block=[]
                chains.append(block)
            block.append((lo,hi,lane,key))
        for c in chains:
            if len(c)>1:
                yield [v[3] for v in c],median(z[2] for z in c)

def on_axis(line,point,margin=.025):
    x,y,u,v=line
    span=hypot(u-x,v-y)
    if span<.01:return False
    i,j=point[0]-x,point[1]-y
    return (abs(i*(v-y)-j*(u-x))<margin*span and
            -margin*span<=i*(u-x)+j*(v-y)<=span*(span+margin))


def process_links(members,existing=(),avoid=()):
    """仅连接同一进刀端面、同一工序的真实可见孔心。沿已有共享线续接，跳过节圆。
    members 由实体孔口清单生成。一个成员的 point 为图纸毫米坐标，radius 为纸面半径。
    """
    import itertools
    groups=defaultdict(list)
    all_rows=list(members)
    for z in all_rows:
        if z.get('pattern') or not z.get('visible',True):continue
        if z.get('face') is None or not z.get('operation'):continue
        key=z['face'],z['operation']
        groups[key].append(z)
    result=[]
    for key,group in groups.items():
        if len(group)<2:continue
        ids={z['id'] for z in group}
        roots={i:i for i in ids}
        def connect(i,j):
            r=roots[i]
            s=roots[j]
            if r==s:return False
            for a in roots:
                if roots[a]==r:roots[a]=s
            return True
        for line in existing:
            row=[z['id']for z in group if on_axis(line,z['point'])]
            for m in row[1:]:connect(row[0],m)
        pairs=[]
        for a,b in itertools.combinations(group,2):
            p,q=a['point'],b['point']
            length=dist(p,q)
            if length<=.05:continue
            # 先同排，再连接确属同工序的错列孔，不拉平两者的位置差。
            cost=length*(1. if min(abs(x-y)for x,y in zip(p,q))<.01 else 1.5)
            pairs.append((cost,a['id'],b['id'],a,b))
        for _,i,j,a,b in sorted(pairs):
            if roots[i]==roots[j]:continue
            p,q=a['point'],b['point']
            length=dist(p,q)
            unit=[(q[t]-p[t])/length for t in (0,1)]
            def along(t):return tuple(p[d]+unit[d]*t for d in (0,1))
            if any(on_axis((*p,*q),other['point'],other['radius']+.15)
                   for other in all_rows if other['id']not in (i,j)):continue
            offsets=[]
            for start,end,t in ((p,-a['radius']-1.3,0.),(q,length+b['radius']+1.3,length)):
                ends=[]
                for line in existing:
                    if not on_axis(line,start):continue
                    x,y,u,v=line
                    if abs((u-x)*unit[1]-(v-y)*unit[0])<.01:
                        ends.extend((pt[0]-p[0])*unit[0]+(pt[1]-p[1])*unit[1]for pt in ((x,y),(u,v)))
                offsets.append((max(ends) if t==0 else min(ends)) if ends else
                               (t if any(on_axis(r['line'],start)for r in result) else end))
            if offsets[1]-offsets[0]<.025:continue
            line=along(offsets[0])+along(offsets[1])
            from sheet_layout import inside
            if not any(inside(line,box) for box in avoid):
                connect(i,j)
                result.append(dict(members=[i,j],centers=[p,q],line=line,operation=key))
    # 多段共用中间孔心时在孔心收口，避免两段中心线在孔内叠画。
    from collections import Counter
    used=Counter(i for z in result for i in z['members'])
    for z in result:
        p,q=z['centers']
        i,j=z['members']
        line=z['line']
        z['line']=(tuple(p) if used[i]>1 else line[:2])+(tuple(q) if used[j]>1 else line[2:])
    return result

def projected_members(physical, groups, projections):
    """只用本件工序和完整可见孔口。入口面、孔轴线和所在投影必须同时匹配。"""
    by_id = {h['face']: h for h in physical['holes']}
    on_ring = {i for pattern in physical.get('patterns', ()) for i in pattern['members']}
    ordered = defaultdict(list)
    for group in groups:
        k = group['view']
        q = projections[k]
        if q.meta.get('type') in (2, 3):
            continue
        for member in group['members']:
            h = by_id[member]
            if group.get('role') == 'reverse':
                face=h.get('exit_face')
                if face is None or h.get('bore_through') is not True or not h.get('entry'):continue
                if sum(a*b for a,b in zip(q.a[2:9:3],h['normal']))>-.99999:continue
                point=tuple(q.paper(q.project(h['entry']))[:2])
                hits=[i for i in q.ids([member]) if face in q.adj[i] and q.edges[i][1]=='c'
                      and q.edges[i][5]>=359.99 and abs(q.edges[i][4]-h['diameter'])<.002
                      and dist(q.edges[i][2:4],point)<.003]
                if len(hits)==1:
                    ordered[k].append(dict(id=member,edge=hits[0],point=point,radius=h['diameter']*q.scale/2,
                        face=face,operation=(tuple(sorted(group['members'])),h['feature']),pattern=member in on_ring))
                continue
            face = h.get('entry_face')
            if face is None or any(h.get(v) is None for v in ('normal','entry','diameter')):
                continue
            if sum(a*b for a,b in zip(q.a[2:9:3], h['normal'])) < .99999:
                continue
            proj = q.paper(q.project(h['entry']))
            point = tuple(proj[:2])
            mouth = h.get('mouth_diameter') or h['diameter']
            visible = [e for e in q.edges.values() if e[1]=='c' and e[5]>=359.99
                       and dist(e[2:4],point)<.005]
            mouths = [e[0] for e in visible if face in q.adj.get(e[0],())
                      and abs(e[4]-mouth)<.02 and abs(e[6]-proj[2])<.004]
            if len(mouths)!=1:
                continue
            if h.get('counterbore') and not any(member in q.adj.get(e[0],())
                    and abs(e[4]-h['diameter'])<.02 for e in visible):
                continue
            op = (tuple(sorted(group['members'])), h['feature']) if h.get('feature') else None
            ordered[k].append(dict(id=member,edge=mouths[0],point=point,radius=mouth*q.scale/2,
                                   face=face,operation=op,pattern=member in on_ring))
    return dict(ordered)


def blocked_leader(line, members, origin, pad=.35):
    """线可相交，但引线不得穿过别的孔口造成误读。自己的同心台阶不构成障碍。"""
    x,y,u,v = line
    dx,dy = u-x,v-y
    r2 = dx*dx+dy*dy
    if r2 < 1e-8:
        return False
    for hole in members:
        if not hole.get('visible',True) or dist(origin,hole['point']) < .02:
            continue
        i,j = hole['point']
        t = min(1.,max(0., ((i-x)*dx+(j-y)*dy)/r2))
        if (x+t*dx-i)**2+(y+t*dy-j)**2 < (hole['radius']+pad)**2:
            return True
    return False

def verify_frames(proof, face_keys=(), *, sizes=()):
    """读回本次原生引用，检验面公差独立挂边、末段法向和孔公差所属视图。"""
    from turret_witness import real_target, check_path, verify_spacing
    rows = {(z['view'], z['name']): z for z in proof['records']}
    from geometric_frames import slot_width
    widths={tuple(s['binding']):s for s in sizes if 'binding' in s and slot_width(s)}
    faces = set(face_keys)
    count = dict(independent=0, on_dimension=0)
    for key, row in rows.items():
        if row['kind'] != 5:
            continue
        view, name = key
        controls = row.get('targets', ())
        if len(controls) != 1:
            raise ValueError((view, name, '被测要素不唯一'))
        target = real_target(row)
        if target[0] == 'dimension':
            parent = rows.get((view, target[1]))
            if not parent or parent['kind'] != 4:
                raise ValueError((view, name, '公差引用不在本视图内'))
            dim = parent['dimension']
            diam = any('<MOD-DIAM>' in s[0] or 'Ø' in s[0] or 'Φ' in s[0]
                       for s in parent.get('text', ()))
            frames=row.get('frames') or ()
            if any(f['symbol']=='<IGTOL-SYMMETRY>' for f in frames):
                w=widths.get((view,target[1]))
                if (key in faces or not w or diam or dim.get('hole') or
                        dim.get('type') not in (2,11,12) or dim.get('axis')!=w['axis'] or
                        abs(dim['value']*1000-w['value'])>.0005 or
                        any(f['symbol']!='<IGTOL-SYMMETRY>' or any(f['diameter']) for f in frames)):
                    raise ValueError((view,name,'对称度未关联本视图已核实的两侧壁宽度'))
                count['on_dimension'] += 1
                continue
            if (key in faces or any(s[0]=='<IGTOL-FLAT>' for s in row.get('text', ()))
                    or not (diam or dim.get('hole') or dim.get('type') == 6)):
                raise ValueError((view, name, '面公差应独立引至轮廓'))
            count['on_dimension'] += 1
            continue
        if any(f['symbol']=='<IGTOL-SYMMETRY>' for f in row.get('frames') or ()):
            raise ValueError((view,name,'对称度不能指向单侧轮廓'))
        generator=(len(target)==6 and target[:2]==['silhouette',3001] and
                   target[-1][:2]==['face',4002])
        if (target[0] != 'edge' and not generator) or not row.get('leaders'):
            raise ValueError((view, name, '面公差未引至实际边线'))
        tr = proof['views'][view]['transform']
        def project(pt):
            return tuple(1000*tr[j+9] + tr[12]*sum(u*v for u,v in zip(pt,tr[j:9:3]))
                         for j in (0,1))
        curve = ['line',*target[2:4]] if generator else target[1]
        for coords in row['leaders']:
            if len(coords)<6 or len(coords)%3:
                raise ValueError((view,name,'缺少完整引线'))
            x,y = (1000*q for q in coords[-3:-1])
            dx,dy = x-coords[-6]*1000,y-coords[-5]*1000
            if curve[0] == 'line':
                a,b = project(curve[1]),project(curve[2])
                u,v = b[0]-a[0],b[1]-a[1]
                # 同一条轮廓线的延长线上也允许落点。
                if abs((x-a[0])*v-(y-a[1])*u) > .03*hypot(u,v):
                    raise ValueError((view,name,'引线落点离开相应轮廓线'))
                check_path(row, a, b, (x, y))
            elif curve[0] == 'circle':
                a,b = project(curve[1])
                from association_guard import end_projection
                ends=(end_projection((a,b),curve[2],tr[12]*curve[3],curve[4],tr)
                      if len(curve)>4 else None)
                if ends:
                    p,q=ends
                    u,v=q[0]-p[0],q[1]-p[1]
                    if (abs((x-p[0])*v-(y-p[1])*u)>.03*hypot(u,v)
                            or hypot(x-a,y-b)>tr[12]*curve[3]+.03):
                        raise ValueError((view,name,'端面箭头未落在整圆边的直线投影内'))
                else:
                    u,v = y-b,a-x
                    if (abs(hypot(u,v)-tr[12]*curve[3]) > .03 or
                            abs(sum(t*s for t,s in zip(curve[2],tr[2:9:3])))<.999999):
                        raise ValueError((view,name,'箭头未落到正视圆弧'))
            else:
                raise ValueError((view,name,'需确认该轮廓在箭头处的法线'))
            length = hypot(dx,dy)*hypot(u,v)
            if length < 1e-5 or abs(dx*u+dy*v) > .002*length:
                raise ValueError((view,name,'末段不垂直于被测轮廓'))
        count['independent'] += 1
    if any(key not in rows or rows[key]['kind']!=5 for key in faces):
        raise ValueError('既定的面公差有遗漏')
    verify_spacing(proof)
    return count


def verify_links(proof, meta, links):
    """从每个视图的草图还原纸面线段，逐条核实点画线的两个端点和构造线属性。"""
    lookup = {}
    checked = 0
    for k, line in links:
        if k not in lookup:
            m = meta[k]
            view = proof['views'][m['n']]
            scale = view['transform'][12]
            c,s = scale*cos(m['angle']),scale*sin(m['angle'])
            def paper(p):
                return m['loc'][0]+c*p[0]-s*p[1], m['loc'][1]+s*p[0]+c*p[1]
            lookup[k] = [paper(t[3])+paper(t[4]) for t in view.get('sketch',())
                         if t[0]=='sketch' and t[1]==0 and t[2]]
        match = [seg for seg in lookup[k] if
                 min(dist(seg,line),dist(seg[2:]+seg[:2],line)) < .005]
        if len(match)!=1:
            raise ValueError((k,'工序中心线缺失、重复或偏移',line))
        lookup[k].remove(match[0])
        checked += 1
    return checked
