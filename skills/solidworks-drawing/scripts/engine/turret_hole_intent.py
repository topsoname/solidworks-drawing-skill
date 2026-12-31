"""三维成品孔口驱动标注。从完整入口集合生成义务，单独检查切削层，最后再选择视图。"""
from turret_reproject import dot,dist
from math import hypot
from collections import defaultdict,Counter
from turret_drill_text import qty,THRU,Z,D,DCB,TAP,SP,number,pipe
def entrance(q,h,*,back=False):
    target=set([h['face'],h.get('mouth_face'),*([s['face'] for s in h['segments']] if back else [])])
    host=h['entry_face'] if not back else h.get('exit_face')
    p=q.project(h['entry'] or h['origin'])
    db=h['diameter'] if back else h['mouth_diameter']
    candidates=[]
    for i in q.ids(target):
        g=q.edges[i]
        if g[1]!='c':continue
        uv=q.elements[i][0]
        if dist(uv,p[:2])>.003:continue
        xyz=q.local([g[2],g[3],g[6]])
        if not back and abs(xyz[2]-p[2])>.007:continue
        if db is not None and abs(g[4]-db)>.002:continue
        candidates.append(((host not in q.adj[i],-g[5],-xyz[2]),i))
    if not candidates:return None
    candidates.sort()
    return candidates[0][1] if len(candidates)<2 or candidates[0][0]!=candidates[1][0]else None

def assign(physical,views):
    hits={};out={}
    for h in physical['holes']:
        opts=[]
        for k,q in views.items():
            if dot(q.a[2:9:3],h['normal'])<.99999 or q.meta['type']in(2,3):continue
            i=entrance(q,h)
            if i is not None:opts.append((k,i))
        if len(opts)==1:hits[h['face']]=opts[0]
        else:out[h['face']]=opts
    return hits,out

def profile(h):
    tap,bore=h.get('tap_through'),h.get('bore_through')
    # 横向油路或另一钻孔切入孔壁，不代表轴向钻穿。只在同轴钻尖确实保留时合并加工深度。
    if (h['kind']=='thread' and h['bore_end']==h['thread_end']==0 and h.get('exit_face') is None
        and h.get('bore_depth') and h.get('nominal_thread_depth') and h['bore_depth']>h['nominal_thread_depth']
        and any(s['kind']=='pilot' and s['source']=='retained_tip' for s in h['stages'])):
        if tap is None:tap=False
        if bore is None:bore=False
    from thread_specs import identity
    return (h['kind'],identity(h),h['diameter'],h.get('nominal_thread_depth'),
       tap,bore,h.get('bore_depth') if not bore else None,
       h.get('mouth_form'),h.get('mouth_diameter'),
       tuple(sorted((f['axial'],f['angle']) for f in h.get('chamfers',()))),
       tuple((s['kind'],s.get('diameter'),s.get('depth'))for s in h['stages'] if s['kind'] not in ('bore','thread','pilot')))

def families(physical):
    """同一特征发出的孔可位于分离的面上。工作起点和所有工序必须相同。"""
    by={h['face']:h for h in physical['holes']}
    pat={m:(tuple(c['center']),c['diameter'])for c in physical['patterns']for m in c['members']}
    groups=defaultdict(list)
    for f in physical['families']:
        for m in f['members']:
            h=by[m]
            key=(pat.get(m,h['feature']),profile(h),tuple(round(s,5) for s in h['normal']),round(dot(h['normal'],h['entry'] or h['origin']),3))
            groups[key].append(m)
    ids=[m for v in groups.values() for m in v]
    if set(ids)!=set(by)or len(ids)!=len(set(ids)):raise ValueError('未能一一还原全部实际孔口')
    return list(groups.values())

def hole_text(rows,*,uniform=False,linked=False,detail=None,recess='include',special=None):
    h=rows[0]
    for r in rows:
        if r.get('thread_problem'):raise ValueError(r['thread_problem'])
    if len(set(profile(r)for r in rows))>1 and detail!='section':raise ValueError('孔加工要求不相同')
    spec=h['kind']
    prefix=qty(len(rows),linked)
    if spec=='thread':
        head=prefix+'<hw-threaddesc>'
        if h['tap_through'] is not True:
            number(h['nominal_thread_depth'])
            head+=Z+'<hw-threaddepth>'
        if uniform:head+=' 均布'
        if h['bore_through'] is True:return '',head
        number(h['nominal_bore_depth'])
        return head,TAP
    if spec=='pipe':
        rs=next(((s['diameter'],s['depth']) for s in h['stages']if s['kind']=='recess'),None)
        steps=[(s['diameter'],s['depth']) for s in h['stages']if s['kind']=='deep_drill']
        return pipe(h['spec'],len(rows),recess=rs if recess=='include'else None,steps=[] if detail=='section'else steps,
                    each_group=not linked,changed_pilot=special,dynamic_spot=recess=='dynamic')
    if spec=='counterbore':
        if detail=='reverse':return '',prefix+DCB
        return prefix+THRU+('' if h['bore_through'] else Z+'<hw-depth>'),DCB
    if spec in ('plain','clearance'):
        field=prefix+THRU
        if h['bore_through'] is True:return (field,special)if special else ('',field)
        return '',field+Z+'<hw-depth>'
    raise ValueError('阶梯孔必须由实际断面的独立尺寸控制')
def uniform_on_ring(group,holes,rings):
    """分度圆上可以同时存在完整螺钉阵列和定位销孔。只按本工序的三维孔心判断均布。"""
    from math import atan2,dist,tau
    from turret_reproject import dot
    if len(group)<3 or len(set(group))!=len(group):return False
    candidates=[r for r in rings if set(group).issubset(r['members'])]
    if len(candidates)!=1:return False
    r=candidates[0]
    radius=r['diameter']/2
    if radius<=.002:return False
    normal=r['normal']
    vectors=[]
    for i in group:
        q=holes[i].get('entry')
        if not q or abs(dist(q,r['center'])-radius)>.003:return False
        x=[v-c for v,c in zip(q,r['center'])]
        if abs(dot(x,normal))>.003:return False
        vectors.append(x)
    x=vectors[0]
    y=[normal[(i+1)%3]*x[(i+2)%3]-normal[(i+2)%3]*x[(i+1)%3] for i in range(3)]
    theta=sorted(atan2(dot(v,y),dot(v,x)) for v in vectors)
    return all(abs(b-a-tau/len(group))*radius<.004
               for a,b in zip(theta,theta[1:]+[theta[0]+tau]))


def ring_intent(records):
    for c in records['rings']:
        if len(c['members'])!=len(set(c['members'])):raise ValueError('圆周阵列出现重复项')
        if not c['diameter'] or c['max_radial_error']>.002:raise ValueError('分布圆不成立')
        ring = dict(diameter=c['diameter'],center=c['center'],normal=c['axis'],support=c.get('support',[]),members=[int(v[1:])for v in c['members']],even=c['even'])
        if c.get('evidence') == 'simple_holes_adjacent_axis_one_gap':
            ring['vacant_angle'] = c['unoccupied_angles'][0]
        yield ring
def verify_inventory(physical,records,covered,ring_dims):
    """以生产实物的集合做差集，不能只复查已写入的标注。"""
    def sig(c):
        return tuple(sorted(c['members'])),tuple(round(z,3) for z in c['center']),round(c['diameter'],3)
    need=Counter(h['face'] for h in physical['holes'])
    got=Counter(m for g in covered for m in g)
    expect=Counter(map(sig,ring_intent(records)));actual=Counter(map(sig,ring_dims))
    return dict(holes=len(need),rings=len(expect),absent=sorted(need-got),duplicates=sorted(got-need),
                 rings_left=list(expect-actual),rings_extra=list(actual-expect))
