"""Associative dimensions on confirmed external cones in axial projections.

Only real rim edges and analytic silhouettes are accepted. A numeric taper is
not silently changed into an angular control. All planning uses the model and
its projection, never a previous drawing or an edge's enumeration order.
"""
from math import degrees, dist, tau

from angular_text import GB, select_standard, set_angle, verify_text
from association_guard import require
from feature_views import _views, _ok, _matches, _rank
from size_limits import specification
from taper_geometry import profile
from turning import _position, _free, _diameter
from turret_reproject import dot

EPS = .001


class ConeAngle(dict):
    """Only an in-memory plan can carry physical silhouettes and pick stations."""


def _rims(data, k, edges, m, face, shape, dim):
    ids = []
    for j,g in edges.items():
        if (len(g)<10 or g[1]!='c' or g[10:11]==['section_only'] or abs(g[5]-360)>.0005
                or face not in data.A[k].get(j,())):
            continue
        pair = data.A[k][j]
        if len(pair)!=2 or min(pair)<0 or len(set(pair))!=2 or not g[9]:
            continue
        for end,center in enumerate((shape['large_center'],shape['small_center'])):
            if (dist(g[9],center)>EPS or abs(g[4]-shape['diameters'][end])>EPS
                    or not _matches(m,center,(*g[2:4],g[6]))):
                continue
            if not all(p and len(p)==3 and abs(p[dim]-g[2+dim])<EPS*m[12]+.00001 and
                       abs(dist(p,(*g[2:4],g[6]))-g[4]*m[12]/2)<EPS*m[12]+.00001
                       for p in g[7:9]):
                continue
            ids.append((end,j))
    n = 2 if shape['end']=='ring' else 1
    if sorted(i for i,j in ids)==list(range(n)):
        return [j for i,j in sorted(ids)]


def _options(data,face,shape,view):
    axis = max(range(3),key=lambda i:abs(shape['axis_to_small'][i]))
    if abs(shape['axis_to_small'][axis])<.999999999:
        return
    for k,edges,m in _views(data,view):
        dims = [j for j in (0,1) if abs(m[3*axis+j])>.999999999]
        if len(dims)!=1:
            continue
        i = dims[0]
        rims = _rims(data,k,edges,m,face,shape,i)
        if not rims:
            continue
        r = edges[rims[0]]
        large = r[2+i]
        small = m[9+i]*1000 + dot(m[i:9:3],shape['small_center'])*m[12]
        if abs(abs(large-small)-shape['length']*m[12])>EPS:
            continue
        # The apex must be an actual end, not a tiny annular land.
        if len(rims)==1 and shape['diameters'][1]>.00035:
            continue
        if len(rims)>1:
            small = edges[rims[1]][2+i]
        yield dict(k=k,dim=i,axial=[large,small],cx=r[3-i],scale=m[12],
                   transverse=m[1-i:9:3],axis=axis,rims=rims)


def _generators(row, shape):
    lines = []
    centers = [shape['large_center'],shape['small_center']]
    for sign in (-1,1):
        lines.append([[x+sign*y*d*.5 for x,y in zip(c,row['transverse'])]
                      for c,d in zip(centers,shape['diameters'])])
    return lines


def _pt(i,axial,height):
    return [axial,height] if i==0 else [height,axial]


def _angle_position(row, shape, manual, occupied, limits, data, precision):
    """Keep the angle in the included sector, respecting the paper scale."""
    x0,x1 = row['axial']
    i = row['dim']
    y = row['cx']
    D,d = (x*row['scale'] for x in shape['diameters'])
    w = 3.+1.12*len(f"{shape['included_deg']:.{precision}f}")
    h = 3.1
    avoid = list(occupied)
    for k,meta in data.views.items():
        if k!=row['k'] and meta.get('outline'):
            avoid.append([meta['outline']]*2)
    if manual:
        positions = [manual]
    else:
        positions = [_pt(i,x0+(x1-x0)*t,y) for t in (.37,.23,.52,.65,.14)]
    for pos in positions:
        x,b = pos[i],pos[1-i]
        t = (x-x0)/(x1-x0)
        if not 0<t<1:
            continue
        rx,ry = (w,h) if not i else (h,w)
        margin = rx/abs(x1-x0)
        if t-margin<0 or t+margin>1:
            continue
        if (D+(d-D)*(t+margin))*.5<abs(b-y)+ry+.8:
            continue
        a = (D+(d-D)*t)*.5
        xx,yy = pos
        space = ((xx-w,yy-h,xx+w,yy+h),(*_pt(i,x-.6,y-a),*_pt(i,x+.6,y+a)))
        if _free(space,avoid,limits):
            occupied.append(space)
            return list(pos)
    return None


def plan(data,faces,actions,resolve,limits,occupied):
    result = {}
    seen = set()
    for ix,item in enumerate(actions):
        if item['kind']!='cone':
            continue
        require(set(item)<={'kind','measure','id','view','xy','value','spec','face'},
                '锥面尺寸只接收指定端径或全锥角，不得写入替代文字')
        measure = item.get('measure')
        require(measure in ('angle','large','small'),'指定全锥角、大端或小端')
        view,xy = _position(item,data)
        fid = resolve(item['face'])
        face = faces[fid]
        shape = profile(face)
        require(shape and shape['side']=='outside' and _ok(face,'location'),
                '须确认完整、可标注的外圆锥，内锥及残缺锥面另行处理')
        rows = sorted(_options(data,fid,shape,view),key=lambda r:(-r['scale'],_rank(r['k'])))
        require(rows,'缺少实长投影或锥面交界圆边不完整')
        spec = dict(item.get('spec',{}))
        require(set(spec)<={'tol','limits','precision','reference'},'锥面不得沿用普通圆柱配合或替代文字')
        precision = spec.get('precision')
        require(precision is None or type(precision)==int and 0<=precision<=8,'尺寸精度无效')
        source = dict(face=fid,bounds=list(face['code'][2]),params=list(face['props'][:8]),
                      area=face['code'][1])
        if measure=='angle':
            value = shape['included_deg']
            nominal = item.get('value')
            require(type(nominal) in (int,float) and 0<nominal<180 and abs(value-nominal)<.0001,
                    '按度给出已确认的全锥角，与锥面半角的两倍核对')
            specification(spec,3)
            default = len(f'{nominal:.6f}'.rstrip('0').partition('.')[2])
            prec = spec.setdefault('precision',default)
            require(type(prec)==int and abs(round(nominal,prec)-nominal)<.0000006,
                    '显示精度不足以表达确认的锥角')
            tag = ('angle',fid)
            for r in rows:
                pos = _angle_position(r,shape,xy,occupied,limits,data,prec)
                if not pos:
                    continue
                picks = []
                for sign,t in ((1,.34),(-1,.49)):
                    a,b = r['axial']
                    D = data.G[r['k']][r['rims'][0]][4]
                    d = data.G[r['k']][r['rims'][1]][4] if len(r['rims'])==2 else 0.
                    v = r['cx']+sign*r['scale']*(D+(d-D)*t)*.5
                    picks.append(_pt(r['dim'],a+(b-a)*t,v))
                proof = dict(source,role='cone_angle',value=nominal,
                             lines=_generators(r,shape),spec=spec)
                result[ix] = ConeAngle(kind='cone_angle',id=item.get('id'),view=r['k'],
                                       xy=pos,picks=picks,proof=proof)
                break
            require(ix in result,'锥角内空间不足，选择放大视图或调整位置')
        else:
            index = int(measure=='small')
            require(index==0 or shape['end']=='ring','尖点没有可量取的小端圆边')
            out = []
            for r in rows:
                j = r['rims'][index]
                g = data.G[r['k']][j]
                v = g[4]*r['scale']*.5
                station = r['axial'][index]
                step = r['axial'][1-index]-station
                # Only the local part of a long taper is available for an
                # interior witness. A midpoint far from its rim is ambiguous.
                interval = sorted((station,station+max(-14.,min(14.,step))))
                out.append(dict(r,axial=interval,j=j,center=g[9],sid=None,
                                pos=r['axial'][index],width=[r['cx']-v,r['cx']+v],
                                shape=dict(diameter=g[4],axis=r['axis'])))
            require(all(abs(r['shape']['diameter']-out[0]['shape']['diameter'])<.0002 for r in out),
                    '不同视图中的锥面端径不一致')
            clean = {k:v for k,v in item.items() if k!='measure'}
            result[ix] = _diameter(clean,out,fid,faces,resolve,data,limits,occupied)
            proof = result[ix]['proof']
            proof.update(source,role='cone_diameter')
            tag = ('diameter',tuple(round(x,4) for x in proof['center']),round(proof['value'],4))
        require(tag not in seen,'同一锥角或交界直径重复控制')
        seen.add(tag)
    return result


def _same_face(t,item):
    return (len(t)>=5 and t[:2]==['face',4003] and abs(t[2]-item['area'])<.002
            and dist(t[3],item['bounds'])<.002 and len(t[4])>=8
            and dist([x*1000 for x in t[4][:8]],item['params'])<.0005)


def _same_line(target,line,item):
    if (len(target)<6 or target[:2]!=['silhouette',3001] or not _same_face(target[-1],item)):
        return False
    a,b = target[2:4]
    u,v = line
    return min(max(dist(a,u),dist(b,v)),max(dist(a,v),dist(b,u)))<EPS


def _pair(targets,item):
    return (len(targets)==2 and len(item['lines'])==2 and
            any(all(_same_line(t,g,item) for t,g in zip(order,item['lines']))
                for order in (targets,targets[::-1])))


def _select(doc,view,scan,plan):
    """SW2021 sometimes reports both apex selections as the first generator.

    Prime the view's silhouette cache. Require the right drawing view, model
    face, selection type, pick coordinates and distinct selections. The final
    two physical generators must be checked on the new dimension itself.
    """
    sm = doc.SelectionManager
    label = view.GetName2
    require(doc.ActivateView(label),'无法激活指定锥面视图')
    comps = view.GetVisibleComponents or ()
    require(len(comps)==1,'锥面必须位于单零件视图')
    visible = view.GetVisibleEntities2(comps[0],4)
    require(visible,'锥面视图无可用轮廓')
    # Activating a view can leave its border in the selection manager.
    doc.ClearSelection2(True)
    for i,(x,y) in enumerate(plan['picks'],1):
        ok = doc.Extension.SelectByRay(x*.001,y*.001,.01,0.,0.,-1.,.000012,46,i>1,0,0)
        if i==1 and not ok and sm.GetSelectedObjectCount2(-1)==0:
            # On a newly activated sheet the first hit can just update HLR.
            doc.GraphicsRedraw2
            ok = doc.Extension.SelectByRay(x*.001,y*.001,.01,0.,0.,-1.,.000012,46,False,0,0)
        require(ok and sm.GetSelectedObjectCount2(-1)==i and sm.GetSelectedObjectType3(i,-1)==46,
                f'未选到第{i}条独立的锥面轮廓')
        o = sm.GetSelectedObject6(i,-1)
        pick = sm.GetSelectionPoint2(i,-1)
        require(o and o.GetView and o.GetView.GetName2==label and o.GetCurve.Identity==3001
                and scan.matchf(o.GetFace)==plan['proof']['face'] and pick and len(pick)>=2
                and dist([x,y],[pick[0]*1000,pick[1]*1000])<.001,
                '锥面选择的视图、实面或落点不符')


def insert(batch,scan,plan,receipts,standard=GB):
    from turret_proof import _Geometry
    from turret_writer import apply_tolerance,actual
    require(isinstance(plan,ConeAngle),'锥角须由本次三维数据生成')
    proof = dict(plan['proof'],angle_standard=select_standard(standard))
    b = batch.b
    k = plan['view']
    view = b.V[k]
    label = view.GetName2
    geo = _Geometry(label,b.call)
    geo.owner = view
    def matches(a):
        return _pair([geo.target(o) for o in (a.GetAttachedEntities3 or ())],proof)
    existing = []
    for a in view.GetAnnotations or ():
        if a.GetType!=4 or a.GetSpecificAnnotation.Type2!=3:
            continue
        targets = a.GetAttachedEntities3 or ()
        if len(targets)==2 and all(hasattr(o,'GetView') and hasattr(o,'GetFace') for o in targets):
            if matches(a):
                existing.append(a)
    require(len(existing)<=1,'本视图已有重复的锥角')
    m = b.m
    ann = None
    try:
        if existing:
            ann = existing[0]
            di = ann.GetSpecificAnnotation
        else:
            x,y = plan['xy']
            m.ClearSelection2(True)
            screen = m.ActiveView
            previous = bool(screen.EnableGraphicsUpdate)
            try:
                if not previous:
                    screen.EnableGraphicsUpdate = True
                m.GraphicsRedraw2
                _select(m,view,scan,plan)
                di = m.AddDimension2(.001*x,.001*y,0.)
            finally:
                m.ClearSelection2(True)
                if not previous:
                    screen.EnableGraphicsUpdate = False
            require(di is not None,'无法建立原生角度尺寸')
            ann = di.GetAnnotation
        require(di.Type2==3 and not ann.IsDangling and not di.GetOverride and
                abs(actual(di)-proof['value'])<.0001 and matches(ann),
                '锥角未关联同一锥面的两条不同实长母线')
        if existing:
            require(di.GetPrimaryPrecision2==proof['spec']['precision'] and
                    bool(di.ShowParenthesis)==proof['spec'].get('reference',False),
                    '已有锥角的显示精度或控制方式与方案不同')
            _tolerance(di.GetDimension2(0).Tolerance,proof['spec'])
        else:
            set_angle(di,standard)
            apply_tolerance(di,proof['spec'])
            di.CenterText=False
            b.move(ann,x,y)
            require(not ann.IsDangling and not di.GetOverride and matches(ann)
                    and abs(actual(di)-proof['value'])<.0001,'锥角排版后量取对象改变')
        name = ann.GetName
        batch.ob[k][name]=ann
        if not any(row[0]==k and row[2]==name for row in b.hist):
            b.hist.append((k,[],name,'angle',actual(di)))
        link = dict(proof,binding=(label,name))
        if receipts is not None and link not in receipts:
            receipts.append(link)
        return ann
    except Exception:
        if ann is not None and not existing:
            m.ClearSelection2(True)
            require(ann.Select2(False,0) and m.Extension.DeleteSelection2(0),'无法撤回新建的无效锥角')
            m.ClearSelection2(True)
        raise


def _tolerance(t,spec):
    kind,lo,hi,_,factor=specification(spec,3)
    require(t.Type==kind,'已有锥角公差类型不同')
    if kind in (2,4):
        require(abs(t.GetMaxValue/factor-hi)<.00001 and
                (kind==4 or abs(t.GetMinValue/factor-lo)<.00001),'已有锥角偏差不同')


def readback(row,proof):
    d = row['dimension']
    targets = row['targets']
    require(row['kind']==4 and not d['hole'],'锥面尺寸类型错误')
    if proof['role']=='cone_angle':
        spec = proof['spec']
        require(d['type']==3 and not any(d['fields']) and abs(degrees(d['value'])-proof['value'])<.0001
                and d['precision']==spec['precision'] and d['par']==spec.get('reference',False)
                and d['tolerance']['type']==spec.get('tol',0) and _pair(targets,proof),
                '锥角值、字位精度、控制方式或实际两条轮廓有变')
        kind,lo,hi,_,factor = specification(spec,3)
        if kind in (2,4):
            tol = d['tolerance']
            require(abs(tol['high']/factor-hi)<.00001 and
                    (kind==4 or abs(tol['low']/factor-lo)<.00001),'重开后锥角偏差改变')
        verify_text(row,proof['angle_standard'])
        return
    require(proof['role']=='cone_diameter' and d['type']==2 and d['axis']==proof['axis']
            and d['fields'][0].strip()=='<MOD-DIAM>' and abs(d['value']*1000-proof['value'])<EPS
            and len(targets)==1 and targets[0][0]=='edge' and targets[0][1][0]=='circle',
            '锥面端径缺失、方向不符或未引用真实交界圆')
    g = targets[0][1]
    require(abs(g[4]-tau)<1.e-5 and abs(g[2][proof['model_axis']])>.999999999
            and abs(g[3]*2-proof['value'])<EPS and dist(g[1],proof['center'])<EPS
            and sum(_same_face(t,proof) for t in targets[0][2])==1,
            '锥面端径转挂、测量截面或支承面已更改')
