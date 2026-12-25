"""True axial diameters across a whole or interrupted cylindrical land.

The two opposite generators must be visible on the same full-size cut. A
diameter is never inferred from an off-axis chord, an arc end or a notch.
"""
from collections import defaultdict
from itertools import product
from math import dist,hypot,isfinite,tau
from association_guard import require
from feature_views import _camera,_ok,_straight,place_span
from turret_reproject import dot,dif
from turret_surfaces import _belongs
from plane_controls import _trimmed


from analytic_lands import _wall

def _group(w):
    rev,a,c,r,lo,hi=w
    return (rev,a,*(round(x,4) for x in (*c,r,lo,hi)))


def suggestions(ff,keys):
    """List interrupted outer lands without treating every partial arc as a seat."""
    rows=defaultdict(list)
    for j,f in ff.items():
        w=_wall(f)
        if w and not w[0]:rows[_group(w)].append(j)
    for token,ids in sorted(rows.items()):
        if len(ids)<2:continue
        rev,a,x,y,z,r,lo,hi=token
        size=sum(ff[j]['code'][1] for j in ids)
        if hi<=lo or not .33< size/(tau*r*(hi-lo)) <1.00001:continue
        # Require evidence on opposite sides of the axis. Split tangent
        # fillets or a few adjacent arcs do not establish a locating land.
        if not any(min(ff[j]['code'][2][d]for j in ids)<=(x,y,z)[d]-r+.001 and
                   max(ff[j]['code'][2][d+3]for j in ids)>=(x,y,z)[d]+r-.001
                   for d in range(3) if d!=a):continue
        yield dict(faces=sorted(keys[i] for i in ids),diameter=round(r*2,5),axis=a,range=[lo,hi])


def _request(item,ff,resolve):
    require(set(item)<={'kind','face','faces','spec','id','xy','value','view','overall'} and
            ('face' in item)!=('faces' in item),'过轴直径须指定一个圆柱面或若干段同一柱面')
    keys=[item['face']] if 'face'in item else item['faces']
    require(isinstance(keys,(tuple,list)) and keys and all(isinstance(k,str) for k in keys),
            '柱面键无效')
    ids=tuple(resolve(k) for k in keys)
    walls=[_wall(ff[i]) for i in ids]
    require(all(walls) and len(set(ids))==len(ids) and len(set(map(_group,walls)))==1,
            '两侧实壁须同轴同径、同一轴向区间且同为外圆或内腔')
    rev,a,c,r,lo,hi=walls[0]
    require(type(item.get('overall',False)) is bool,'最大外形须明确指定')
    if item.get('overall'):
        require(not rev and all(min(f['code'][2][d] for f in ff.values())>=c[d]-r-.001
                                and max(f['code'][2][d+3] for f in ff.values())<=c[d]+r+.001
                                for d in range(3) if d!=a),'该直径不控制最大外形')
        require(not set(item.get('spec',{})).intersection({'fit','limits','tol','pair','standard'}),
                '毛坯外形不可借此附加配合要求')
    else:
        require(all(_ok(ff[j],'location') for j in ids),'局部柱面不在已确认的标注范围内')
    return dict(ids=ids,axis=a,center=c,r=r,lo=lo,hi=hi,inner=rev,view=item.get('view'))


def requested(scan,case,pockets=()):
    case=case or {}
    # The two planes of a filleted recess need an axial cut even when
    # neither a bore callout nor a diameter is requested. No diameter is added.
    actions=case.get('targets',{}).get('actions',())
    ops=[q for q in actions if q.get('kind')=='section_diameter']
    steps=[q for q in actions if q.get('kind')=='span' and q.get('mode')=='step'
           and not q.get('carrier') and len(q.get('faces') or ())==2] if pockets else []
    radii=[q for q in actions if q.get('kind')=='radius']
    reveals=[q for q in actions if q.get('kind')=='solid_bore' and 'section_view' in q]
    if not ops and not steps and not radii and not reveals:return []
    from shop_rules import face_key
    require(case.get('config')==scan.config,'过轴直径的模型配置已改变')
    ff={f['j']:f for f in scan.faces}
    by=defaultdict(list)
    for j,f in ff.items():by[face_key(f)].append(j)
    def resolve(k):
        require(len(by[k])==1,'过轴直径的柱面缺失或不唯一')
        return by[k][0]
    result=[_request(item,ff,resolve) for item in ops]
    if reveals:
        from bore_reveal import request as reveal
        result.extend(reveal(ff,resolve,item) for item in reveals)
    for item in steps:
        ids=set(resolve(k) for k in item['faces'])
        matches=[p for p in pockets if ids=={p['mouth'],p['floor']}]
        if len(matches)!=1:continue
        p,=matches
        wall=p['wall']
        v=item.get('view')
        if any(q['ids']==(wall,) and v in (None,q['view']) for q in result):continue
        shape=_wall(ff[wall])
        require(shape and shape[0] and all(_ok(ff[j],'location') for j in ids),
                '圆底过渡或台阶实面与确认的加工范围不符')
        inner,a,c,r,lo,hi=shape
        result.append(dict(ids=(wall,),axis=a,center=c,r=r,lo=lo,hi=hi,inner=True,view=v))
    if radii:
        from arc_sizes import axial_requests
        if not case['targets'].get('half_section'):
            result.extend(axial_requests(ff,radii,resolve))
    return result


def _possible(scan,q,u):
    """Before adding a section, prove both rails on the trimmed model."""
    if q.get('blend'):
        from arc_sizes import meridian
        return meridian(scan,q,u)
    from turret_surfaces import _in_box
    ff={f['j']:f for f in scan.faces}
    fn=getattr(scan,'face_at',None)
    if not fn:return False
    owners={j:fn(j) for j in q['ids']}
    def at(v,s):
        p=[x+s*y*q['r'] for x,y in zip(q['center'],u)]
        p[q['axis']]=v
        for j,face in owners.items():
            if not _in_box(p,ff[j]['code'][2]):continue
            xyz=[x*.001 for x in p]
            y=face.GetClosestPointOn(*xyz)
            if y and len(y)>=3 and dist(xyz,y[:3])<3.e-7:return True
        return False
    length=q['hi']-q['lo']
    for frac in (.5,.15,.85,.03,.97,.32,.68):
        t=q['lo']+frac*length
        step=min(length*.02,.2)
        if all(at(t+i*step,s) for i in (0,1,-1) for s in (-1,1)):return True
    return False


def _directions(route,q,cameras):
    """Only the straight portion traversing both measured sides is useful."""
    m=cameras.get(route['base'])
    if not m or abs(m[3*q['axis']+2])<.999999999:return
    c=[dot(q['center'],m[d:9:3]) for d in (0,1)]
    for a,b in zip(route['line'][::2],route['line'][1::2]):
        l=dist(a,b)
        if l<2*q['r']:continue
        n=[(y-x)/l for x,y in zip(a,b)]
        t=dot(dif(c,a),n)
        if not q['r']-.0005<=t<=l-q['r']+.0005:continue
        if dist(c,[x+y*t for x,y in zip(a,n)])>.0005:continue
        yield [n[0]*m[j]+n[1]*m[j+1] for j in (0,3,6)]


def add_sections(routes,slots,requests,bounds,cameras,scan):
    if not requests:return
    if any('parent' in q for q in requests):
        from bore_reveal import reserve
        reserve(routes,slots,requests,bounds,cameras,scan)
        requests=[q for q in requests if 'parent' not in q]
    for q in sorted(requests,key=lambda x:(bool(x.get('blend')),-len(x['ids']),-x['r'],x['center'])):
        v=q['view']
        if any(_possible(scan,q,u) for route in routes
               if v in (None,route['label'].lower()) for u in _directions(route,q,cameras)):continue
        k=len(routes)
        require(k<min(len(slots)+1,4),'过轴剖视空间不足，需改用合适的已有剖面或分张')
        label='ABCE'[k]
        require(v in (None,label.lower()),'指定剖面未穿过同一圆柱的两条相对母线')
        a=q['axis']
        bases=[z for z,m in cameras.items() if abs(m[3*a+2])>.999999999]
        require(bases,'缺过轴剖视的正投影母图')
        base=min(bases,key=lambda z:(-cameras[z][3*a+2],str(z)))
        m=cameras[base]
        c=[dot(q['center'],m[i:9:3]) for i in (0,1)]
        corners=list(product(*bounds))
        for x,y in ((1,0),(0,1),(1,1),(1,-1),(2,1),(2,-1),(1,2),(1,-2)):
            x,y=x/hypot(x,y),y/hypot(x,y)
            u=[x*m[j]+y*m[j+1] for j in (0,3,6)]
            if not _possible(scan,q,u):continue
            size=[dot(dif(p,q['center']),u) for p in corners]
            line=[[c[0]+x*t,c[1]+y*t]for t in (min(size)-8.,max(size)+8.)]
            routes.append(dict(base=base,line=line,axis=tuple(float(j==a) for j in range(3)),
                               label=label,slot=slots[k-1] if k else 'main'))
            break
        else:require(False,'圆柱中断，无法在同一轴向剖面量到一对真实母线')


def options(data,scan,ff,q):
    a=q['axis']
    r=q['r']
    c=q['center']
    for k,meta in data.views.items():
        if q['view'] not in (None,k) or meta.get('type')!=2:continue
        m=_camera(meta)
        if m is None:continue
        s=m[12]
        d=next((j for j in (0,1) if abs(m[3*a+1-j])>.999999999),None)
        if d is None:continue
        center=1000*m[9+d]+dot(c,m[d:9:3])*s
        sides=defaultdict(list)
        for i,g in data.G[k].items():
            if not _straight(g,m,d):continue
            off=(g[2+d]-center)/s
            if abs(abs(off)-r)>.0003:continue
            adj=data.A[k].get(i,())
            if not adj or -2 not in adj or max(adj)>=0:continue
            owners=[j for j in q['ids'] if _belongs(g,ff[j],m,True) and _trimmed(scan,j,g)]
            if len(owners)!=1:continue
            j=owners[0]
            if any(h!=j and f['code'][0]==4002 and _belongs(g,f,m,True)
                   and _trimmed(scan,h,g) for h,f in ff.items()):continue
            low,high=sorted((g[3-d],g[5-d]))
            sides[off>0].append((i,g,low,high,j))
        for u,v in product(sides[False],sides[True]):
            overlap=min(u[3],v[3])-max(u[2],v[2])
            if overlap<.25 or abs(u[1][6]-v[1][6])>.0005*s:continue
            span=[u[1][2+d],v[1][2+d]]
            if abs(span[1]-span[0]-2*r*s)>.0005*s:continue
            yield dict(view=k,edges=[u[0],v[0]],axis='hv'[d],value=round(2*r,6),span=span,
                       scale=s,endpoints=[u[2:4],v[2:4]],overlap=overlap,owners=[u[4],v[4]])


def plan(data,scan,ff,actions,resolve,limits,occupied):
    from turning import _spec,_position
    from bore_actions import Measurement
    out={}
    seen=set()
    for ix,item in enumerate(actions):
        if item['kind']!='section_diameter':continue
        view,xy=_position(item,data)
        q=_request(item,ff,resolve)
        token=_group(_wall(ff[q['ids'][0]]))
        require(token not in seen,'同一柱面重复标直径')
        seen.add(token)
        spec=_spec(item,2*q['r'],'hole' if q['inner'] else 'shaft')
        choices=sorted(options(data,scan,ff,q),
                       key=lambda x:(-x['overlap'],-x['scale'],x['view'],x['endpoints']))
        require(choices,'指定柱面在过轴剖视中缺少相对的真实母线')
        t=place_span(choices,data.views,limits,occupied,xy=xy,spec=spec)
        k=t['view']
        proof=dict(role='section_diameter',faces=t['owners'],axis=t['axis'],value=t['value'],
                   ends=[[list(p) for p in data.G[k][i][8:10]]for i in t['edges']])
        out[ix]=Measurement(kind='size',id=item.get('id'),view=k,ids=t['edges'],axis=t['axis'],
                            value=t['value'],spec=spec,xy=t['xy'],proof=proof)
    return out
