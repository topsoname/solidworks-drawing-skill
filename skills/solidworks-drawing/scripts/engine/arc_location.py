"""Plane-to-centre dimensions on a specified, trimmed cylindrical arc.

The radius and its one or two independent locating dimensions must use the
same real end face and view. This does not infer a design datum from a nearby
line, a section, an outside silhouette or the back of a workpiece.
"""
from math import dist
from association_guard import require,AssociationError
from feature_views import _camera,_ok
from turret_reproject import dot
from row_location import model_box,_arrange,_collect,_origins,_same,_key


def restrict(data,ff,by,item,choices):
    req=item['locate']
    require(isinstance(req,dict) and set(req)<={'from_edges','method'}
            and req.get('method','baseline') in ('chain','baseline') and
            item.get('center_mark') is not False,'圆心定位须保留中心符号并指定起算边')
    keys=req.get('from_edges')
    require(isinstance(keys,list) and 1<=len(keys)<=2 and
            all(isinstance(key,str) and len(by[key])==1 for key in keys)
            and len(set(keys))==len(keys),'指定圆心定位的一至两个不同加工侧面')
    sides=[by[k][0] for k in keys]
    usable=[]
    for row in choices:
        k=row['view']
        m=_camera(data.views[k])
        arc=row['index']
        pr=row['proof']
        adj=data.A[k].get(arc,())
        if pr['surface']!=4002 or not m or data.views[k].get('type')==2:continue
        if len(adj)!=2 or pr['face'] not in adj:continue
        land,=[j for j in adj if j!=pr['face']]
        if land not in ff or ff[land]['code'][0]!=4001 or not _ok(ff[land],'location'):continue
        g=data.G[k]
        try:
            origins=_origins(data,k,m,ff,land,sides,g[arc][6])
        except AssociationError:
            continue
        if not all(abs(dot(ff[q]['props'][:3],m[i:9:3]))>.99999999
                   and abs(g[edge][2+i]-g[arc][2+i])>.001*m[12]
                   for q,(i,edge) in zip(sides,origins.items())):continue
        row['origins']=origins
        usable.append(row)
    require(usable,'指定的侧面和圆弧没有共用同一端面，或圆心已落在起算线上')
    return usable


def dimensions(data,radius,origins,limits,obstacles,rect):
    from bore_actions import Measurement
    k=radius['view']
    g=data.G[k]
    arc,=radius['ids']
    m=_camera(data.views[k])
    result=[]
    source=radius['proof']
    source['located_axes']=['hv'[i] for i in sorted(origins)]
    radius['center_mark']=True
    for i,edge in sorted(origins.items()):
        rows,steps=_collect(g,m,i,edge,[arc],'baseline')
        t,=_arrange(data,k,m,i,rows,steps,limits,obstacles,'baseline',rect)
        line=_key(g[edge],m)
        proof=dict(role='arc_location',arc_owner=source['face'],origin=line,
                   axis=t['axis'],direction=m[i:9:3],value=t['value'])
        result.append(Measurement(kind='size',view=k,ids=t['edges'],axis=t['axis'],value=t['value'],
                      xy=t['xy'],id=None,spec=dict(precision=t['precision']),proof=proof))
    return result


def expand(data,resolved,orders,limits,keep,ff):
    if not orders:return resolved
    occupied=[(rect,rect) for rect in keep]
    for t in resolved:
        if t.get('kind')=='size' and t.get('xy') is not None:
            x,y=t['xy']
            box=(x-8,y-4.5,x+8,y+4.5)
            occupied.append((box,box))
    output=[]
    for ix,item in enumerate(resolved):
        output.append(item)
        if ix in orders:
            rect=model_box(data,item['view'],ff)
            output.extend(dimensions(data,item,orders[ix],limits,occupied,rect))
    return output


def pairs(receipts):
    owners={}
    links={}
    for q in receipts:
        if 'located_axes' in q:
            require(q.get('role')=='radius' and q['face'] not in owners,'重复的圆弧定位源')
            owners[q['face']]=q
        if q.get('role')=='arc_location':
            key=(q['arc_owner'],q['axis'])
            require(key not in links,'同一圆弧重复定位')
            links[key]=q
    require(set(links)=={(k,a) for k,p in owners.items() for a in p['located_axes']},
            '缺少圆心定位或存在没有所属圆弧的定位尺寸')
    return owners


def readback(r,link,owners):
    from arc_sizes import same_arc
    origin=link['origin']
    arc=owners[link['arc_owner']]
    require(link['binding'][0]==arc['binding'][0],'圆心定位与半径不在相同视图')
    d=r['dimension']
    i='hv'.index(link['axis'])
    require(r['kind']==4 and d['type'] in (2,11+i) and d['axis']==link['axis'] and not d.get('par')
            and abs(1000*d['value']-link['value'])<.00021,'圆心定位读数或方向不符')
    targets=list(r['targets'])
    if r.get('center_reference'):
        for j,target in r.get('arc_support',()):
            require(0<=j<len(targets) and targets[j][:3]==['sketch',0,False],
                    '圆弧中心臂未关联原圆弧')
            targets[j]=target
    require(len(targets)==2 and len(d['arc'])==2 and
            any(_same(targets[1-j],origin,0) and d['arc'][j]==1 and same_arc(targets[j],arc)
                for j in (0,1)),'圆心定位已改挂至其他圆弧、相切点或起算边')
    p=dot(arc['center'],link['direction'])
    require(all(abs(abs(p-dot(e,link['direction']))-link['value'])<.00021
                for e in origin['ends']),'起算边到圆心的三维实距已变化')
