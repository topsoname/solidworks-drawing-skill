"""Read mating planes of a fixture weldment. Never choose process, depth or seam size from a box."""
from itertools import combinations
from math import dist
from fixture_sheet import require

def scan(part,call,vector):
    # Keep plane boundaries in the common part coordinate system. Never select assembly instances.
    items=[]
    for body in part.GetBodies2(0,False):
        b=dict(name=body.Name,bounds=vector(call(body.GetBodyBox)),planes=[])
        items.append(b)
        for face in call(body.GetFaces)or ():
            norm=list(face.Normal)
            if sum(t*t for t in norm)<.5:continue
            one=dict(normal=norm,area=round(face.GetArea*1e6,5),box=vector(call(face.GetBox)),loops=[])
            for lp in call(face.GetLoops)or():
                ring=dict(outer=bool(call(lp.IsOuter)),edges=[])
                for e in call(lp.GetEdges)or():
                    c=call(e.GetCurve);d=call(e.GetCurveParams3)
                    entry=[int(c.Identity),vector(d.StartPoint),vector(d.EndPoint)]
                    if c.Identity==3002:entry.append(vector(c.CircleParams))
                    ring['edges'].append(entry)
                one['loops'].append(ring)
            b['planes'].append(one)
    return items

def contacts(bodies,*,tol=.001):
    """Exact straight outside boundaries with enclosed circular apertures. Flag any other geometry."""
    import numpy as np
    from shapely.geometry import Point,Polygon
    from shapely.ops import snap
    from math import hypot,pi
    def polygon(plane,uv):
        outer=[];holes=[]
        for loop in plane['loops']:
            e=loop['edges']
            if len(e)==1 and e[0][0]==3002 and dist(e[0][1],e[0][2])<tol:
                circ=e[0][3]
                g=Point(uv(circ[:3])).buffer(circ[-1],resolution=128)
            else:
                require(e and all(t[0]==3001 for t in e),'存在圆弧或复杂接触边，需单独判定')
                left=[t[1:3]for t in e];nodes=list(left.pop())
                while left:
                    a,=[q for q in left if min(dist(nodes[-1],p)for p in q)<tol]
                    left.remove(a);nodes.append(max(a,key=lambda x:dist(x,nodes[-1])))
                require(dist(nodes[0],nodes[-1])<tol,'板面边界不闭合')
                g=Polygon([uv(p) for p in nodes])
            require(g.is_valid and g.area>.00001,'自交或退化边界')
            (outer if loop['outer']else holes).append(g)
        s,=outer
        for h in holes:s=s.difference(h)
        require(abs(s.area-plane['area'])<max(.05,plane['area']*.00008),'接触面边界面积不符')
        return s
    result=[]
    for (i,bi),(j,bj)in combinations(enumerate(bodies),2):
        for a,fa in enumerate(bi['planes']):
            n=np.array(fa['normal']);O=np.array(fa['loops'][0]['edges'][0][1])
            u=np.cross(n,np.eye(3)[np.abs(n).argmin()]);u=u/np.linalg.norm(u);v=np.cross(n,u)
            def uv(p):return (np.dot(p-O,u),np.dot(p-O,v))
            def xyz(x,y):return np.round(O+u*x+v*y,4).tolist()
            for b,fb in enumerate(bj['planes']):
                if np.linalg.norm(n+np.array(fb['normal']))>1e-5:continue
                if abs(np.dot(np.array(fb['loops'][0]['edges'][0][1])-O,n))>tol:continue
                p=polygon(fa,uv);q=polygon(fb,uv)
                area=p.intersection(snap(q,p,tol))
                for part in getattr(area,'geoms',[area]):
                    if part.area<=tol:continue
                    require(not part.interiors,'带孔接触面须先核实环边和避让')
                    vertices=[xyz(x,y)for x,y in list(part.exterior.coords)[:-1]]
                    result.append(dict(pair=[i,j],faces=[a,b],area=round(part.area,3),ends=vertices))
    return result

def ordered_bodies(part,scan_data,call,vector):
    """GetBodies2 enumeration can change when reopening a document."""
    live=part.GetBodies2(0,False)or ()
    by_name={}
    for obj in live:by_name.setdefault(obj.Name,[]).append((obj,vector(call(obj.GetBodyBox))))
    require(len(live)==len(scan_data),'焊件数量改变，须重新采集接头')
    result=[]
    for row in scan_data:
        hits=[obj for obj,box in by_name.get(row['name'],())if dist(box,row['bounds'])<.005]
        require(len(hits)==1 and hits[0] not in result,'板件身份或几何范围改变，须重新采集接头')
        result.extend(hits)
    return result

def joint_edge(bodies,contact,depth,call,vector,*,primary=None,axis=2):
    """Edge-on projection of a contact. Match on the required body, not the first visible line."""
    segment=sorted(p for p in contact['ends']if abs(p[axis]-depth)<.001)
    require(len(segment)==2 and dist(*segment)>.001,'接头在该深度没有唯一的拼接线')
    choices=contact['pair'] if primary is None else [primary]
    for index in choices:
        require(index in contact['pair'],'焊缝指定板件不属于该接头')
        candidates=[]
        for edge in call(bodies[index].GetEdges)or ():
            c=call(edge.GetCurveParams3)
            ends=sorted([vector(c.StartPoint),vector(c.EndPoint)])
            if all(dist(a,b)<.002 for a,b in zip(ends,segment))and call(edge.GetCurve).Identity==3001:
                candidates.append(edge)
        if candidates:
            require(len(candidates)==1,'同一焊件上有重合边')
            return candidates[0],segment
    raise ValueError('接触边不在指定板件，须核实视向、板面、实际焊段')

def on_joint(contact,segment,mat,tip,tol=.003):
    """A straight native rim or true section must lie within the actual rectangular contact."""
    from math import sqrt
    def delta(a,b):return [x-y for x,y in zip(a,b)]
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def image(p):return [1000*mat[9+i]+mat[12]*dot(p,mat[i:9:3]) for i in (0,1)]
    e=contact['ends']
    require(len(e)==4,'非矩形接缝按实际边界单独处理')
    base=e[0];u=delta(e[1],base);v=delta(e[3],base)
    require(abs(dot(u,v))<tol*max(1,dist(base,e[1]),dist(base,e[3])) and
            abs(contact['area']-sqrt(dot(u,u)*dot(v,v)))<max(.1,contact['area']*.00002),
            '接头不是完整矩形')
    for p in segment:
        r=delta(p,base)
        a,b=(dot(r,x)/dot(x,x) for x in [u,v])
        shadow=[x+a*y+b*z for x,y,z in zip(base,u,v)]
        require(dist(shadow,p)<tol and all(-tol<x<length+tol for x,length in
                ((a*sqrt(dot(u,u)),sqrt(dot(u,u))),(b*sqrt(dot(v,v)),sqrt(dot(v,v))))),'焊缝挂接边不在实际接头')
    a,b=map(image,segment)
    line=delta(b,a)
    require(dot(line,line)>tol*tol,'该视图不能分辨此拼接线')
    t=max(0,min(1,dot(delta(tip,a),line)/dot(line,line)))
    require(dist(tip,[x+t*y for x,y in zip(a,line)])<.02,'焊缝箭头已偏离拼接线')
    return True

def matching(members,tol=.003):
    """Necessary geometric test only. Grouping still requires the same process, side and position."""
    def distances(m):
        return sorted(dist(p,q)for p,q in combinations(m['ends'],2))
    ds=distances(members[0])
    for other in members[1:]:
        q=distances(other)
        require(len(q)==len(ds) and max(abs(s-t)for s,t in zip(ds,q))<tol,
                '接缝不等长或板厚不同，不能沿用同一组尾注')
    return len(members)

def fillet(doc,view,edge,tip,pos,count,call,move):
    """Arrow-side fillet only after the joint type has been established, without adding shop dimensions."""
    require(isinstance(count,int)and count>=1,'焊缝尾注数量不正确')
    require(doc.ActivateView(view.GetName2),'无法激活焊件视图')
    doc.ClearSelection2(True)
    try:
        dd=call(doc.SelectionManager.CreateSelectData);dd.View=view
        dd.X=tip[0]/1e3;dd.Y=tip[1]/1e3;dd.Z=0.
        require(edge.Select4(False,dd),'无法选择拼接的真实边')
        ws=call(doc.InsertWeldSymbol3)
        require(ws is not None,'新增原生焊缝符号失败')
        an=call(ws.GetAnnotation)
        require(ws.SetSymmetric(3)and ws.SetText(True,'','<WELD-FILL>','','',1),'角焊缝符号')
        if count>1:require(ws.SetProcess(True,str(count),False),'焊缝数量尾注')
    finally:doc.ClearSelection2(True)
    move(an,*pos)
    return an

def verify_fillet(record,count,tip):
    require(record['kind']==8 and not record['detached'] and len(record['targets'])==1 and
            record['targets'][0][0]=='edge'and len(record['tips'])==1 and dist(record['tips'][0],tip)<.02,
            '焊缝符号的引线或箭头偏移')
    z=record['weld']
    require(z['fields']==['','<WELD-FILL>','','','','','','',str(count)if count>1 else '']
            and z['side']==3 and z['tail']==(count>1) and z['contour']==[1,1]
            and z['field']==1 and not any(z[k] for k in ('peripheral','stagger','reference')),
            '焊缝侧别、附加符号或数量不符')
