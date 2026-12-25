"""一次读取 SOLIDWORKS 零件和可选边，供本次会话中的通用出图流程使用。

调用方负责打开零件、选定活动配置和创建视图。全程只读，不切换选择集，
不访问旧图或写文件，配置或拓扑变化后须重新扫描。坐标与尺寸统一为毫米。
"""
from collections import defaultdict
from math import degrees, isfinite
from ntpath import normcase, normpath
from types import SimpleNamespace

_SURFACE_PARAMS = {4002:'CylinderParams', 4003:'ConeParams',
                   4004:'SphereParams', 4005:'TorusParams'}
_HOLES = {'HoleWzd','AdvHoleWzd','HoleSeries','Hole','WzdHole','SketchHole'}
_FIELDS = ('Type','FastenerSize','ThreadDepth','ThreadDiameter','TapDrillDepth',
           'TapDrillDiameter','Diameter','Depth','HoleDepth','HoleDiameter',
           'ThruHoleDiameter','ThruHoleDepth','CounterBoreDiameter','CounterBoreDepth',
           'EndCondition','ThreadEndCondition',
           'ThreadClass')


def _optional(obj, name, call, default=None):
    """仅供配置相关的可选接口使用，强制几何读取失败不可伪造成零值。"""
    try:
        return call(getattr(obj, name))
    except (AttributeError, NotImplementedError):
        return default
    except Exception as exc:
        if type(exc).__name__ in ('com_error','COMError'):
            return default
        raise


def _color(x):
    if x and len(x) >= 3 and min(x[:3]) >= 0:
        return [round(v*255) for v in x[:3]]


def _object(obj):
    try:
        return object.__getattribute__(obj, '_oleobj_')
    except AttributeError:
        return obj


def _token(obj):
    # pywin32 的 PyIDispatch 不可哈希，同一代理可被多次包装。其表示中的
    # 对象地址只作快速索引，命中后仍检查代理身份，不用地址或序号判定归属。
    if type(obj).__name__ in ('PyIDispatch','PyIUnknown'):
        _, sep, key = repr(obj).partition(' with obj at ')
        if sep:
            return key
    return id(obj)


class _Objects:
    """本次提取的对象索引。保留引用，防止包装器回收后重复使用同一标识。"""
    def __init__(self):
        self.index = {}

    def find(self, entity):
        proxy = _object(entity)
        item = self.index.get(_token(proxy))
        if item is not None:
            other, value = item
            if proxy is other or (type(proxy).__name__ in ('PyIDispatch','PyIUnknown')
                                  and proxy == other):
                return value

    def put(self, entity, value):
        proxy = _object(entity)
        self.index[_token(proxy)] = (proxy, value)


_EXTREMA=((-1.,0.,0.),(0.,-1.,0.),(0.,0.,-1.),(1.,0.,0.),(0.,1.,0.),(0.,0.,1.))


def face_bounds(face):
    """Get the six support coordinates of the *trimmed face* in model metres.

    IFace2.GetBox changes with tessellation and rebuild. A temporary, undrawn
    sheet is local to this call and is never inserted into the model. Do not
    reuse it across CAD edits or silently use the rough box on a kernel error.
    """
    try:
        sheet=face.CreateSheetBody
    except AttributeError:
        # Plain offline adapters supply exact extents in the GetBox field.
        if hasattr(getattr(face,'_oleobj_',None),'Invoke'):raise
        value=face.GetBox
        return value() if callable(value) else value
    body=sheet() if type(sheet).__name__ in ('method','function','builtin_function_or_method') else sheet
    if body is None:raise ValueError('无法精确量取裁剪面的范围')
    result=[]
    query=body.GetExtremePoint
    mode=0
    for i,d in enumerate(_EXTREMA):
        if mode==0:
            try:
                hit=query(*d,0.,0.,0.)
            except TypeError:
                mode=1
            else:
                if not isinstance(hit,(tuple,list)):
                    # Late-bound pywin32 returns only the Boolean without
                    # explicit by-reference arguments. Use the same IBody2.
                    import pythoncom as c
                    import win32com.client as w
                    raw=w.dynamic.DumbDispatch(body._oleobj_)
                    out=[w.VARIANT(c.VT_R8|c.VT_BYREF,0.) for _ in range(3)]
                    mode=2
        if mode==1:
            hit=query(*d)
        elif mode==2:
            ok=raw.GetExtremePoint(*d,*out)
            hit=[ok]+[q.value for q in out]
        if not isinstance(hit,(tuple,list)) or len(hit)!=4 or not hit[0] or not isfinite(hit[1+i%3]):
            raise ValueError('无法确认裁剪面极点')
        result.append(float(hit[1+i%3]))
    if any(result[i]>result[i+3]+1e-10 for i in range(3)):
        raise ValueError('裁剪面范围失序')
    return result


def _params(face, surface, kind, call, vector):
    if kind == 4001:
        return list(call(face.Normal))
    if kind in _SURFACE_PARAMS:
        return vector(call(getattr(surface, _SURFACE_PARAMS[kind])))


def _configuration(part, call):
    cfg = call(call(part.ConfigurationManager).ActiveConfiguration)
    name = call(cfg.Name)
    if not name:
        raise ValueError('未选定可读的零件配置')
    return name


def _face_data(part, call, vector):
    records, entities, material = [], [], {}
    for body in part.GetBodies2(0, False) or ():
        for face in call(body.GetFaces) or ():
            surf = call(face.GetSurface)
            kind = int(call(surf.Identity))
            box = vector(face_bounds(face), 4)
            if len(box) != 6 or not all(map(isfinite,box)):
                raise ValueError('实体面缺少有效的三维范围')
            code = [kind,round(call(face.GetArea)*1.e6,5),box]
            ft = _optional(face, 'GetFeature', call)
            name = call(ft.Name) if ft is not None else None
            if name not in material:
                material[name] = _color(_optional(ft, 'GetMaterialPropertyValues', call))
            record = dict(j=len(records), ft=name or '?', code=code,
                          props=_params(face, surf, kind, call, vector),
                          fc=_color(_optional(face, 'MaterialPropertyValues', call)),
                          ftc=material[name], rev=bool(call(face.FaceInSurfaceSense)))
            records.append(record)
            entities.append(face)
    if not records:
        raise ValueError('本配置没有可用的三维实体')
    return records, entities


class _Topology:
    """优先同一 COM 实体。视图返回不同代理时，必须能唯一还原模型面的身份。"""
    def __init__(self, records, entities, call, vector):
        self.records, self.call, self.vector = records, call, vector
        self.faces, self.edges = _Objects(), _Objects()
        self.by_box = defaultdict(list)
        self.hits = defaultdict(int)
        for i, (r, obj) in enumerate(zip(records, entities)):
            self.faces.put(obj, i)
            self.by_box[self.key(r['code'][2])].append(i)

    @staticmethod
    def key(box):
        return tuple(round(x,3) for x in box)

    def _resolve(self, face):
        # 先查范围，剖面生成的临时面通常到这里就可淘汰，避免逐个读属性。
        box = self.vector(face_bounds(face), 4)
        indices = self.by_box.get(self.key(box))
        if not indices:
            return -2
        surface = self.call(face.GetSurface)
        kind = int(self.call(surface.Identity))
        area = self.call(face.GetArea)*1.e6
        candidates = []
        for i in indices:
            t, measured, bounds = self.records[i]['code']
            if (kind == t and abs(measured-area) <= .001 and
                all(abs(a-b) <= .0005 for a,b in zip(box,bounds))):
                candidates.append(i)
        if len(candidates) < 2:
            return candidates[0] if candidates else -2
        props = _params(face, surface, kind, self.call, self.vector)
        sense = bool(self.call(face.FaceInSurfaceSense))
        owner = _optional(face, 'GetFeature', self.call)
        name = self.call(owner.Name) if owner is not None else None
        candidates = [i for i in candidates if self.records[i]['props'] == props and
                      self.records[i]['rev'] == sense and
                      (not name or self.records[i]['ft'] == name)]
        # 两个同体积、同法线、同工艺的候选仍不是唯一身份。
        return candidates[0] if len(candidates) == 1 else -5 if candidates else -2

    def matchf(self, face):
        if face is None:
            return -1
        value = self.faces.find(face)
        if value is not None:
            self.hits['face_object'] += 1
            return value
        try:
            value = self._resolve(face)
        except Exception as exc:
            if type(exc).__name__ not in ('com_error','COMError','AttributeError'):
                raise
            return -3
        self.faces.put(face, value)
        self.hits['face_match' if value >= 0 else 'unresolved'] += 1
        return value

    def adj(self, edge):
        pair = self.edges.find(edge)
        if pair is not None:
            self.hits['edge_object'] += 1
            return list(pair)
        members = _optional(edge, 'GetTwoAdjacentFaces2', self.call)
        if not members:
            return [-4]
        pair = tuple(self.matchf(f) for f in members)
        self.edges.put(edge, pair)
        self.hits['edge_scan'] += 1
        return list(pair)


def _wizards(part, lookup, call):
    rows, features = [], []
    ft = call(part.FirstFeature)
    while ft is not None:
        typ = call(ft.GetTypeName2)
        name = call(ft.Name)
        features.append([name,typ])
        if typ in _HOLES:
            definition = _optional(ft, 'GetDefinition', call)
            if definition is not None:
                faces = _optional(ft,'GetFaces',call) or ()
                codes = [lookup.matchf(f) for f in faces]
                row = dict(feature=name, type=typ, codes=codes)
                for field in _FIELDS:
                    v = _optional(definition, field, call)
                    if type(v) == float:
                        v = round(v*1000,6)
                    if type(v) in (float,int,str,bool):
                        row[field] = v
                if typ=='SketchHole':
                    # SimpleHole2 的 Type 表示终止条件，不是 Hole Wizard 的孔类别。
                    row['EndCondition']=row.pop('Type',None)
                    row['HoleDiameter']=row.get('Diameter')
                if row.get('ThreadDepth') or row.get('Type') in range(37,43):
                    # A bare pipe size can be shared by incompatible standards.
                    for key in ('Standard2','FastenerType2'):
                        v=_optional(definition,key,call)
                        row[key]=v if type(v) is int else None
                rows.append(row)
        ft = call(ft.GetNextFeature)
    return rows, features


def scan_model(part, call, vector):
    """提取活动配置。faces/wizards/features 与历史测量文件同型；bores 按面号查。"""
    config = _configuration(part, call)
    path = _optional(part, 'GetPathName', call, '')
    faces, entities = _face_data(part, call, vector)
    lookup = _Topology(faces, entities, call, vector)
    wizards, features = _wizards(part, lookup, call)
    span = [round(max(r['code'][2][j+3] for r in faces)-
                  min(r['code'][2][j] for r in faces),4) for j in range(3)]
    if min(span) <= 0.:
        raise ValueError('实体范围无效')
    bores = {}
    # Cut extrudes, revolves and imported bores can have no wizard. Restrict
    # topology reads to interior cylinders, sharing the same edge cache as views.
    for i, face in enumerate(faces):
        if face['code'][0] != 4002 or not face['rev']:
            continue
        ends = _optional(entities[i], 'GetEdges', call)
        if ends and len(ends)>=2:
            pairs=[lookup.adj(edge) for edge in ends]
            from imported_edges import classify
            ends,pairs=classify(i,faces,ends,pairs,lookup.matchf,call,_optional)
            bores[str(i)]=pairs
            from cross_bores import scan_rims
            scan_rims(ends,pairs,i,faces,call,_optional,vector)
    # A cone can end on a tiny continuation or relief. Loop count does
    # not distinguish it from a real apex in SOLIDWORKS. Inspect each
    # adjacent cone once and reuse the cylinder adjacency above.
    for j in {j for sides in bores.values() for pair in sides for j in pair
              if 0<=j<len(faces) and faces[j]['code'][0]==4003 and faces[j]['rev']}:
        count=_optional(entities[j],'GetEdgeCount',call)
        if count is None:
            cap=_optional(entities[j],'GetEdges',call)
            count=len(cap) if cap else -1
        faces[j]['cone_edges']=int(count)
    from round_pockets import collect, torus_seam
    def neighbours(j):
        for e in _optional(entities[j],'GetEdges',call) or ():
            pair=lookup.adj(e)
            if (sorted(pair)==[-1,j] and torus_seam(j,faces[j],e,lookup.matchf,call,_optional)):
                continue
            yield pair
    collect(faces,bores,neighbours)
    from bore_recesses import collect as shoulders,native_rings
    shoulders(faces,bores,lambda j:native_rings(j,entities[j],lookup.adj,call,_optional,vector))
    if _configuration(part, call) != config:
        raise ValueError('读取模型时活动配置已更改')
    return SimpleNamespace(faces=faces, wizards=wizards, features=features, span=span,
                           config=config, path=path, bores=bores, matchf=lookup.matchf, face_at=entities.__getitem__,
                           adj=lookup.adj, statistics=lookup.hits)


def _projector(mat):
    a,b,c,d,e,f,g,h,i = mat[:9]
    x,y,z,s = mat[9:13]
    def project(pt):
        u,v,w = pt[:3]
        return [round(1000*(x+s*(u*a+v*d+w*g)),6),
                round(1000*(y+s*(u*b+v*e+w*h)),6),
                round(1000*(z+s*(u*c+v*f+w*i)),6)]
    def direction(pt):
        u,v,w=pt
        return (u*a+v*d+w*g,u*b+v*e+w*h,u*c+v*f+w*i)
    project.direction=direction
    return project


def curve_interval(curve, cp, call):
    # GetCurve can be trimmed to a new local parameter origin in a cropped view.
    lo,hi=call(cp.UMinValue),call(cp.UMaxValue)
    nearest=getattr(curve,'GetClosestPointOn',None)
    if callable(nearest):
        from math import dist
        a,b=call(cp.StartPoint),call(cp.EndPoint)
        x,y=nearest(*a),nearest(*b)
        if (x and y and len(x)>=4 and len(y)>=4 and dist(a,x[:3])<1.e-8
            and dist(b,y[:3])<1.e-8 and abs(y[3]-x[3])>1.e-12):
            lo,hi=x[3],y[3]
    return lo,hi

def straight_section(curve, cp, call):
    """Analytic cone cuts can arrive as straight splines. Never infer from endpoints alone."""
    from math import dist
    try:
        a,b=call(cp.StartPoint),call(cp.EndPoint)
        length=dist(a,b)
        lo,hi=curve_interval(curve,cp,call)
        if length<1.e-6 or abs(hi-lo)<1.e-12:return False
        if hi<lo:a,b,lo,hi=b,a,hi,lo
        direction=[(v-u)/length for u,v in zip(a,b)]
        prev=-1.e-8
        for i in range(1,16):
            p=curve.Evaluate2(lo+(hi-lo)*i/16.,1)
            if not p or len(p)<6 or not all(isfinite(x)for x in p[:6]):return False
            t=sum((x-u)*w for x,u,w in zip(p,a,direction))
            if not prev<t<length or dist(p[:3],[u+t*w for u,w in zip(a,direction)])>1.e-8:return False
            speed=sum(x*w for x,w in zip(p[3:6],direction))
            if speed<=0 or dist(p[3:6],[speed*w for w in direction])>1.e-6*speed:return False
            prev=t
        return True
    except (AttributeError,TypeError,ValueError,ArithmeticError):
        return False

def _geometry(index, edge, project, call, vector):
    cp = call(edge.GetCurveParams3)
    if cp is None:
        return
    curve = call(edge.GetCurve)
    if curve is None:
        return
    kind = int(call(curve.Identity))
    linear = kind==3001 or (kind in (3004,3006) and straight_section(curve,cp,call))
    cir = None if linear else _optional(curve,'CircleParams',call)
    if not linear and not cir:
        return
    p,q = call(cp.StartPoint), call(cp.EndPoint)
    a,b = project(p), project(q)
    if linear:
        return [index,'l',a[0],a[1],b[0],b[1],a[2],b[2],vector(p),vector(q)]
    x,y,z = project(cir)
    span=call(cp.UMaxValue)-call(cp.UMinValue)
    row=[index,'c',x,y,round(cir[-1]*2000,5),round(degrees(span),3),z,a,b,vector(cir[:3])]
    from projection_rims import trim
    frame=trim(edge,cir,p,q,span,getattr(project,'direction',None))
    if frame:row.extend(['projected',frame])
    return row


def scan_views(views, model, call, vector):
    """只遍历一遍各视图可见边。E 保持 CAD 实体，G、A 复用 E 的同一键空间。"""
    E,G,A,meta = {},{},{},{}
    for k,vw in views.items():
        cfg = _optional(vw,'ReferencedConfiguration',call)
        ref = call(vw.GetReferencedModelName)
        if cfg and cfg != model.config:
            raise ValueError(f'{k} 引用配置与模型扫描结果不一致')
        if model.path and normcase(normpath(ref or '')) != normcase(normpath(model.path)):
            raise ValueError(f'{k} 引用了其他零件')
        mat = list(call(call(vw.ModelToViewTransform).ArrayData))
        scale = float(call(vw.ScaleDecimal))
        if len(mat)<13 or not isfinite(scale) or scale <= 0 or abs(mat[12]-scale)>1.e-7:
            raise ValueError(f'{k} 视图比例或变换无效')
        meta[k] = dict(name=call(vw.GetName2),scale=scale,mat=mat,ref=ref,configuration=cfg or model.config,
                       outline=vector(call(vw.GetOutline)),type=int(call(vw.Type)))
        if k in ('F','U','L','R','B','D') and _optional(vw,'GetBreakOutSectionCount',call):
            meta[k]['broken_out']=True
        components = call(vw.GetVisibleComponents)
        if not components or len(components) != 1:
            raise ValueError(f'{k} 不是单零件可见视图')
        project = _projector(mat)
        e,g,a = {},{},{}
        for j,edge in enumerate(vw.GetVisibleEntities2(components[0],1) or ()):
            e[j] = edge
            a[j] = model.adj(edge)
            row = _geometry(j,edge,project,call,vector)
            if row is not None:
                g[j] = row
        if not g and e and hasattr(model,'faces'):
            # STEP views sometimes consist only of closed SPCurve rims. Keep
            # their positions for context but never submit them as diameters.
            from imported_edges import evidence
            for j,edge in e.items():
                row=evidence(j,call(edge.GetCurve),call(edge.GetCurveParams3),
                             a[j],model.faces,project,call,vector)
                if row is not None:g[j]=row
        if not g:
            raise ValueError(f'{k} 没有可用的投影轮廓')
        E[k],G[k],A[k] = e,g,a
    return SimpleNamespace(E=E,G=G,A=A,views=meta)


def refresh_section_links(data, current):
    """剖视重建后重新取得原生边。只替换本轮内存代理，保留原几何键和标注对象。

    current 为同一模型与配置再次 scan_views 所得的视图子集。匹配不唯一的旧键
    直接失效，交由调用端重新解析，避免旧代理的序号偶然指向另一条相似边。
    """
    def point(p):
        return tuple(round(v,4) for v in p)

    def signature(ob,k,i):
        g=ob.G[k][i]
        adjacent=tuple(sorted(ob.A[k][i]))
        if g[1]=='l':
            return adjacent,'line',tuple(sorted((point(g[8]),point(g[9]))))
        if g[1]=='c':
            return (adjacent,'circle',point(g[9]),round(g[4],4),round(g[5],3),
                    tuple(sorted((point(g[7]),point(g[8])))))
        raise ValueError('不能匹配未知曲线')

    def index(ob,k):
        group=defaultdict(list)
        for i in ob.G[k]:group[signature(ob,k,i)].append(i)
        return group

    entries,missed={},{}
    for k,new in current.views.items():
        old=data.views[k]
        if (any(old[key]!=new[key] for key in ('name','type','ref')) or
                len(old['mat'])!=len(new['mat']) or
                any(abs(x-y)>1.e-8 for x,y in zip(old['mat'],new['mat']))):
            raise ValueError(f'{k} 的视图、模型或投影已变更，须重新生成该视图的选取计划')
        target=index(current,k)
        entries[k]={}
        for sig,prior in index(data,k).items():
            candidates=target.get(sig,())
            if len(candidates)!=1 or len(prior)!=1:
                missed.setdefault(k,[]).extend(prior)
                continue
            entries[k][prior[0]]=current.E[k][candidates[0]]
    for k,edges in entries.items():
        data.E[k].clear()
        data.E[k].update(edges)
    return missed
