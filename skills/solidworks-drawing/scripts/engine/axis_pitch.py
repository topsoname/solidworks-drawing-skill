"""Locate parallel bores from their verified native centerlines in one section."""
from math import dist
from association_guard import require
from bore_actions import Measurement
from feature_views import _camera,place_span
from turret_reproject import dot,unit
from size_limits import specification


def applies(item):
    return isinstance(item,Measurement) and item['proof']['role']=='axis_pitch'


def _node(row,ff,m,d,data):
    i=row['proof']['face']
    f=ff[i]
    p=f['props']
    require(f['code'][0]==4002 and f.get('rev') is True and len(p)>=7
            and abs(2*p[6]-row['value'])<.001,'中心距来源不是所量取的真实圆柱孔壁')
    n=unit(p[3:6])
    require(abs(dot(n,m[1-d:9:3]))>.999999999,'孔轴非正投影')
    center=1000*m[9+d]+m[12]*dot(p[:3],m[d:9:3])
    ends=[]
    off=[]
    for j in row['ids']:
        g=data.G[row['view']][j]
        require(g[1]=='l' and abs(g[2+d]-g[4+d])<.001,'孔壁投影不平行')
        off.append(g[2+d]-center)
        ends.append(sorted((g[3-d],g[5-d])))
    require(len(off)==2 and abs(sum(off))<.001 and abs(abs(off[0])-m[12]*p[6])<.001,
            '剖面中心没有平分实际孔壁')
    limits=(max(x[0] for x in ends),min(x[1] for x in ends))
    require(limits[1]-limits[0]>.05,'可见孔壁没有交叠')
    return i,center,limits


def plan(data,scan,rows,limits,blocked):
    if not any(r['kind']=='axis_pitch' for r in rows):return rows
    from turret_engine import CANVAS
    from turning import _position
    from collections import defaultdict
    occupied=[(r,r) for r in blocked]
    names=defaultdict(list)
    ff={f['j']:f for f in scan.faces}
    for item in rows:
        if item.get('id'):names[item['id']].append(item)
        if item['kind']=='axis_pitch' or 'xy' not in item:continue
        x,y=item['xy']
        rect=getattr(item,'keepout',None) or (x-7,y-4,x+7,y+4)
        occupied.append((rect,rect))
    result=[]
    for item in rows:
        if item['kind']!='axis_pitch':
            result.append(item)
            continue
        require(set(item)<={'kind','id','sources','value','spec','view','xy'},'孔中心距字段无效')
        refs=item.get('sources')
        require(isinstance(refs,(list,tuple)) and len(refs)==2 and
                all(isinstance(z,str) and z and len(names[z])==1 for z in refs)
                and refs[0]!=refs[1],'孔中心距须引用两个不同的有效孔径代号')
        pair=[names[z][0] for z in refs]
        require(all(isinstance(z,Measurement) and z['proof']['role']=='diameter' for z in pair),
                '仅能引用剖面内量取的两处孔径')
        k=pair[0]['view']
        axis=pair[0]['axis']
        view,xy=_position(item,data)
        require(view in (None,k) and all(x['view']==k and x['axis']==axis for x in pair)
                and axis in ('h','v') and data.views[k].get('type')==2,
                '两孔须在同一剖视，轴线方向一致')
        m=_camera(data.views[k])
        require(m,'中心距的视图变换无效')
        d='hv'.index(axis)
        nodes=[_node(r,ff,m,d,data) for r in pair]
        a,b=[ff[i]['props'][:3]for i,_,_ in nodes]
        require(abs(dot(a,m[2:9:3])-dot(b,m[2:9:3]))<.0005,'阶梯剖切投影间距不能代替实际孔距')
        centers=sorted(x[1] for x in nodes)
        width=round((centers[1]-centers[0])/m[12],6)
        target=item.get('value',width)
        require(width>.001 and type(target) in (int,float) and abs(width-target)<.00021,
                '孔心同轴或中心距与实际不符')
        spec=dict(item.get('spec',{}))
        require(set(spec)<={'precision','tol','reference','arrow','middle'},'孔位不能使用配合公差')
        specification(spec,2)
        spec.setdefault('precision',len(f'{width:.6f}'.rstrip('0').partition('.')[2]))
        ends=[x[2] for x in nodes]
        t=dict(view=k,axis=axis,value=width,scale=m[12],span=centers,endpoints=ends,overlap=0.)
        hit=place_span([t],data.views,limits or CANVAS,occupied,xy=xy,spec=spec)
        edges=[list(r['ids']) for r in pair]
        task=Measurement(kind='size',id=item.get('id'),axis=axis,view=k,xy=hit['xy'],
                         value=width,ids=edges[0]+edges[1],spec=spec,
                         proof=dict(role='axis_pitch',value=width,axis=axis,
                                    faces=[x[0] for x in nodes],pairs=edges,stations=[x[1] for x in nodes]))
        result.append(task)
    return result


def stations(data,ff,item):
    d='hv'.index(item['axis'])
    proof=item['proof']
    m=_camera(data.views[item['view']])
    require(m and item['axis']==proof['axis'],'原孔中心距方向改变')
    v=m[d:9:3]
    j=max(range(3),key=lambda t:abs(v[t]))
    sign=1 if v[j]>0 else -1
    key=j if abs(v[j])>.999999999 else tuple(round(x*sign,8) for x in v)
    for i,pos in zip(proof['faces'],proof['stations']):
        x=dot(ff[i]['props'][:3],v)
        require(abs(1000*m[9+d]+x*m[12]-pos)<.001,'孔轴的投影位置已改变')
        yield key,sign*x,('axis',i)


def _linked(di,keys,width):
    from turret_writer import actual
    ann=di.GetAnnotation
    require(not ann.IsDangling and not di.GetOverride and di.Type2==2 and
            abs(actual(di)-width)<.001,'孔中心距量值或关联已改变')
    refs=ann.GetAttachedEntities3 or ()
    ids=[x.GetAnnotation.GetName if hasattr(x,'GetAnnotation') else '?' for x in refs]
    tags=tuple(ann.GetAttachedEntityTypes or ())
    require(tags==(103,103) and sorted(ids)==sorted(keys),
            '中心距应挂在两条原生轴线上 '+str((keys,ids,tags)))


def _create(batch,q,axes):
    """Select at display data coordinates and verify both owners and exact native IDs."""
    from turret_writer import apply_tolerance
    from turret_sw_centers import line_display
    b=batch.b
    doc=b.m
    k=q['view']
    v=b.V[k]
    names=[a.GetName for a in axes]
    x,y=q['xy']
    spec=q['spec']
    ann=None
    try:
        try:
            doc.ClearSelection2(True)
            require(doc.ActivateView(v.GetName2),'剖面未激活')
            sm=doc.SelectionManager
            for j,a in enumerate(axes):
                line=line_display(a.GetSpecificAnnotation)
                for t in (.5,.35,.65):
                    u,w=[(line[i]*(1-t)+line[i+2]*t)*.001 for i in (0,1)]
                    good=doc.Extension.SelectByID2('','CENTERLINE',u,w,0.,j>0,0,batch.api['nul'],0)
                    if good:break
                require(good and sm.GetSelectedObjectCount2(-1)==j+1 and
                        sm.GetSelectedObjectType3(j+1,-1)==103 and
                        sm.GetSelectedObject6(j+1,-1).GetAnnotation.GetName==names[j],
                        '所选对象不是原生孔轴线')
                parent=sm.GetSelectedObjectsDrawingView2(j+1,-1)
                require(parent and parent.GetName2==v.GetName2,'中心距误选相邻视图')
            func=doc.AddHorizontalDimension2 if q['axis']=='h' else doc.AddVerticalDimension2
            di=func(x*.001,y*.001,0.)
        finally:
            doc.ClearSelection2(True)
        require(di is not None,'未生成原生孔中心距')
        ann=di.GetAnnotation
        _linked(di,names,q['value'])
        apply_tolerance(di,spec)
        if spec.get('arrow') is not None:di.ArrowSide=spec['arrow']
        di.CenterText=bool(spec.get('middle'))
        if not spec.get('middle'):b.move(ann,x,y)
        _linked(di,names,q['value'])
        batch.ob[k][ann.GetName]=ann
        b.hist.append((k,axes,ann.GetName,q['axis'],q['value']))
        return ann.GetName
    except Exception:
        if ann is not None:
            doc.ClearSelection2(True)
            require(ann.Select2(False,0) and doc.Extension.DeleteSelection2(0),'无法撤回未通过的中心距')
            doc.ClearSelection2(True)
        raise


def insert(batch,items,plans,receipts,*,size_controls=None):
    if not items:return
    from slot_features import _annotations
    from turret_writer import apply_tolerance
    from turret_sw_centers import line_display
    b=batch.b
    cache={}
    b.call(b.m.GraphicsRedraw2)
    for q in items:
        k=q['view']
        proof=q['proof']
        v=b.V[k]
        if k not in cache:cache[k]=_annotations(v,15)
        axes=[]
        for pair in proof['pairs']:
            for j in pair:batch.verify_edge(k,j)
            found=[p for p in plans if p['kind']==15 and p['k']==k
                   and sorted(p.get('ix',()))==sorted(pair)]
            require(len(found)==1,'原生孔壁轴线不唯一')
            a=cache[k].get(found[0]['name'])
            require(a and not a.IsDangling and dist(found[0]['line'],line_display(a.GetSpecificAnnotation))<.003,
                    '原生轴线消失或已移动')
            axes.append(a)
        keys=[a.GetName for a in axes]
        old=[n for view,refs,n,mode,val in b.hist
             if view==k and mode==q['axis'] and len(refs)==2 and
             all(getattr(x,'GetType',None)==15 for x in refs)
             and sorted(x.GetName for x in refs)==sorted(keys)]
        require(len(old)<=1,'同一对轴线重复标注')
        if old:
            name=old[0]
            di=batch.ob[k][name].GetSpecificAnnotation
            _linked(di,keys,q['value'])
            apply_tolerance(di,q['spec'],existing=True)
        else:name=_create(batch,q,axes)
        from controlled_sizes import limits,register
        register(size_controls,limits(q),v.GetName2,name)
        link=dict(proof,binding=(v.GetName2,name),axes=keys)
        if receipts is not None and link not in receipts:receipts.append(link)


def readback(r,link):
    dim=r['dimension']
    require(r['kind']==4 and dim['type']==2 and dim['axis']==link['axis'] and not dim['hole']
            and abs(dim['value']*1000-link['value'])<.001 and len(set(link['axes']))==2
            and sorted(r['targets'])==sorted([['annotation',15,n] for n in link['axes']]),
            '中心距已改值、改向或脱离原生孔轴线')
