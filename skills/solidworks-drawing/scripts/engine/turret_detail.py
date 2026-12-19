"""密集孔位的原生局部视图。几何、标注及索引都属于当前模型的投影视图。"""
from math import dist, isfinite
from association_guard import require
from turret_cosmetics import sketch_mm


def open_detail(doc, parent, plan, nul, call):
    """在母视图的图纸坐标上创建圆形局部图。比例转换只做一次。"""
    x,y,r = plan['profile']
    u,v = plan['position']
    lx,ly = plan['index']
    letter = plan['letter']
    scale = plan['scale']
    mat = list(parent.ModelToViewTransform.ArrayData)
    ratio = mat[12]
    require(ratio > 0 and r>0 and scale>ratio and len(letter)==1
            and all(isfinite(a) for a in (x,y,r,u,v,lx,ly,scale))
            and dist((x,y),(lx,ly))>r+3, '局部图比例、索引或范围无效')
    existing = [c for c in (call(parent.GetDetailCircles) or ()) if c and c.GetLabel==letter]
    require(not existing, '局部索引已存在，不能重复创建')
    local = sketch_mm(parent,((x-mat[9]*1000)/ratio,(y-mat[10]*1000)/ratio))
    doc.ClearSelection2(True)
    require(doc.ActivateView(parent.GetName2),'不能激活局部图的指定母视图')
    sk = doc.SketchManager
    old = sk.AddToDB
    try:
        sk.AddToDB = True
        circle = sk.CreateCircleByRadius(local[0]/1000,local[1]/1000,0.,r/ratio/1000)
    finally:
        sk.AddToDB = old
    require(circle and circle.Select4(False,nul),'无法选取局部图范围')
    try:
        detail = doc.CreateDetailViewAt4(u/1000,v/1000,0.,0,1.,1./scale,letter,1,
                                        False,False,False,3)
    finally:
        doc.ClearSelection2(True)
    require(detail is not None,'无法创建密集孔位的原生局部图')
    detail.SetDisplayTangentEdges2(0)
    candidates = [c for c in (call(parent.GetDetailCircles) or ())
                  if c and c.GetDetailView and c.GetDetailView.GetName2==detail.GetName2]
    require(len(candidates)==1, '局部视图未关联到唯一的母视图索引')
    index = candidates[0]
    index.SetStyle(2)
    # 部分模板在沿用文档字体时把索引肩线画到字身中间，单独设置原生索引字高。
    height = plan.get('label_height',5.)/1000
    fmt = index.GetTextFormat
    fmt.CharHeight = height
    require(index.SetTextFormat(False,fmt) and abs(index.GetTextFormat.CharHeight-height)<1.e-7,
            '局部图索引字高没有生效')
    index.SetLabelPosition(lx/1000,ly/1000)
    require(index.GetLabel==letter and abs(detail.ScaleDecimal-scale)<1.e-7,
            '局部图索引、放大比例与方案不一致')
    return detail


def project_edge_ids(source, target, adj, other, wanted, meta, profile):
    """三维圆心、真实直径、投影深度、整圆和邻面都一致，才允许跨视图重新选取。"""
    result = {}
    x,y,r = profile
    for i in set(wanted):
        row = source[i]
        require(row[1]=='c' and abs(row[5]-360)<.001 and len(adj[i])==2
                and all(isinstance(f,int) and f>=0 for f in adj[i]), '局部图缺少完整的孔口信息')
        require(dist(row[2:4],(x,y))+row[4]*meta[0]['scale']/2 < r-.05, '局部图裁断量取所需的孔口')
        options = []
        for j,g in target.items():
            if (g[1]!='c' or abs(g[4]-row[4])>.0005 or abs(g[5]-360)>.001 or
                    dist(g[9],row[9])>.0005 or sorted(adj[i])!=sorted(other[j])):
                continue
            for geo,m in zip((row,g),meta):
                mat = m['mat']
                pos = [1000*mat[9+a]+mat[12]*sum(b*t for b,t in zip(geo[9],mat[a:9:3])) for a in range(3)]
                require(abs(m['scale']-mat[12])<1.e-7 and dist(pos,[*geo[2:4],geo[6]])<.002,
                        '母视图或局部图的实际投影与模型不一致')
            options.append(j)
        require(len(options)==1, '模型同一孔口在放大图上无法唯一确定')
        result[i] = options[0]
    require(len(result)==len(set(result.values())), '多个孔口关联到同一条边')
    return result


def add_location(bus, detail_key, edges, original, position, arrow=None):
    """只接收可从当前零件直接量取的定位和孔标注。工艺、受控公差、基准框不自动拆转。"""
    import turret_writer as writer
    from association_guard import confirm
    dim = original['dimension']
    hole = dim['hole']
    kind = 'hole' if hole else dim.get('axis')
    require(original['kind']==4 and kind in ('hole','h','v') and not dim.get('par')
            and not dim.get('override') and dim['tolerance']=={'type':0}
            and len(edges)==(1 if hole else 2), '该尺寸不适合改换视图')
    fields = dim['fields']
    spec = dict(arrow=dim['side'] if arrow is None else arrow)
    if hole:
        require(len(fields)==8 and not fields[5] and not fields[7], '孔标注包含需单独核实的字段')
        spec['schema'] = (fields[6],fields[4])
    else:
        require(not any(fields) and dim['type'] in (2,11,12), '非普通定位尺寸')
        spec['precision'] = dim['precision']
    ann = writer.dimension(bus, detail_key, edges, position, kind, 1000*dim['value'],spec=spec)
    confirm(bus.b.V[detail_key],ann,[bus.b.E[detail_key][i] for i in edges])
    display = ann.GetSpecificAnnotation
    require(not display.GetOverride and bool(display.IsHoleCallout)==hole and
            list(display.GetText(i) or '' for i in range(1,9 if hole else 5))==fields,
            '局部图原生尺寸或孔向导字段发生变化')
    return ann

def verify_mount(row, geometry, ids, metadata, original, marks=()):
    """识别 SOLIDWORKS 自动吸附到原生中心符号的界线，包括入射深度。"""
    from turret_sw_centers import project
    left,right = original['dimension'],row['dimension']
    def stable(d):
        return {k:v for k,v in d.items() if k not in ('side','witness')}
    require(stable(left)==stable(right) and row['text']==original['text']
            and row['font']==original['font'] and row.get('visible',1)==1,
            '改换视图后量值、工艺、显示内容或公差发生变化')
    require(row['view']==metadata['n'] and len(row['targets'])==len(ids), '局部图引用数量或归属有误')
    pending = set(ids)
    for ref in row['targets']:
        if ref[0]=='edge' and ref[1][0]=='circle':
            matches = [i for i in pending if dist(ref[1][1],geometry[i][9])<.001
                       and abs(ref[1][3]*2-geometry[i][4])<.001 and abs(ref[1][4]-6.283185307)<.0001]
        else:
            require(not left['hole'] and ref[:2]==['sketch',0] and len(ref)==5,'不能从截圆或注释重建标注')
            a,b = ref[-2:]
            xy = project(metadata,[(u+v)/2 for u,v in zip(a,b)])
            require(abs(a[2]-b[2])<.001 and abs(a[1 if left['axis']=='v' else 0]-
                    b[1 if left['axis']=='v' else 0])<.001, '引出方向或标记深度不一致')
            matches = [i for i in pending if dist(xy,geometry[i][2:4])<.003 and
                       abs(a[2]*metadata['scale']-geometry[i][6])<.003]
            if not matches:
                # 共用中心线的一侧外伸会改变线段中点。由实际中心符号的两端臂长反求原点。
                for mark in marks:
                    if mark.get('kind')!=13 or mark.get('view')!=metadata['n']:
                        continue
                    for origin,arms in mark.get('native_center',{}).get('arms',()):
                        if len(arms)!=4 or abs(origin[2]-a[2])>.001:
                            continue
                        j = 0 if left['axis']=='v' else 1
                        lo,hi = sorted((a[j],b[j]))
                        d = (arms[1]-arms[3] if j==0 else arms[0]-arms[2])
                        if (abs((lo+hi)-2*origin[j]-d)>.001 or not lo<origin[j]<hi
                            or abs(origin[1-j]-a[1-j])>.001):
                            continue
                        matches.extend(i for i in pending if dist(project(metadata,origin),geometry[i][2:4])<.003
                                       and abs(origin[2]*metadata['scale']-geometry[i][6])<.003)
        require(len(matches)==1, '实际测量对象与目标孔口或中心符号不符')
        pending.remove(matches[0])
    require(not pending,'定位基准不完整')
    return True


def _round_mouth(g,view):
    """母视图中完整圆边，二维与三维投影、深度均已确认。"""
    mat = view.get('mat')
    if not (g and len(g)>=10 and g[1]=='c' and g[4]>0 and abs(g[5]-360)<.001
            and mat and len(mat)>=13 and abs(view['scale']-mat[12])<1.e-7):
        return False
    projected = [1000*mat[9+j]+mat[12]*sum(a*b for a,b in zip(g[9],mat[j:9:3])) for j in range(3)]
    return dist(projected,[*g[2:4],g[6]])<.003


def _locators(rows,geo,view,support):
    from turret_continuous import EPS, _local, _segments, _profile
    spans = _segments(rows,view['scale'])
    leaders = [l for r in rows if r['t'] in (2,5) for l in r.get('line',())]
    for n,s in spans.items():
        edges = support.get(n,())
        if (s['row'].get('tol') or s['angle'] not in (0.,90.) or len(edges)!=2 or
                any(type(i) is not int or not _round_mouth(geo.get(i),view) for i in edges)
                or not _profile(s,leaders)):
            continue
        left,right = sorted(_local(s,geo[i][2:4])[0] for i in edges)
        if abs(left-s['lo'])<EPS and abs(right-s['hi'])<EPS:
            yield n,tuple(edges),int(s['angle'])


def _clusters(seeds,geometry,step):
    """在同一进刀面内按实际孔距聚类。只有交叉多且相邻的若干孔才值得放大。"""
    rest = set(seeds)
    while rest:
        block = {min(rest)}
        rest -= block
        while rest:
            near = {i for i in rest if any(dist(geometry[i][2:4],geometry[j][2:4])<=step
                                          for j in block)}
            if not near:
                break
            rest -= near
            block.update(near)
        yield block


def _profile_circle(edges,geometry,scale,height):
    circles = [(*geometry[i][2:4],geometry[i][4]*scale/2) for i in sorted(edges)]
    x,y = [(min(p[j]-p[2] for p in circles)+max(p[j]+p[2] for p in circles))/2
           for j in (0,1)]
    # 拟合包含完整孔口的圆，给中心符号、轮廓及加工关系留白，不按固定图号猜范围。
    radius = lambda u,v:max(dist((u,v),(a,b))+r for a,b,r in circles)
    for step in (height,height*.5,height*.25):
        for _ in range(4):
            _,x,y = min((radius(x+i*step,y+j*step),x+i*step,y+j*step)
                        for i in (-1,0,1) for j in (-1,0,1))
    return (round(x,3),round(y,3),round(radius(x,y)+1.35*height,3))


def candidates(annotations,geometry,views,supports,openings,completed,links,*,existing=()):
    """依据本次孔口和实测位置链，确定放大范围、可转移标注与留在母图的跨区孔系。"""
    from collections import defaultdict
    from statistics import median
    from turret_readability import review
    difficult = {(d['view'],d['hole']):set(d['difficult']) for d in review(annotations,views,links)}
    proposals = []
    for k,rows in sorted(annotations.items()):
        if k not in views or views[k].get('type') in (2,3) or k not in openings:
            continue
        view,geo = views[k],geometry[k]
        by_name = {r['n']:r for r in rows}
        typ = [t[4] for r in rows if r['t']==4 for t in r.get('text',()) if t[4]>0]
        if not typ or not any(kk==k for kk,_ in difficult):
            continue
        height = median(typ)
        mouth = {}
        for h in openings[k]:
            i = h.get('edge')
            if (type(i) is int and type(h.get('face')) is int and _round_mouth(geo.get(i),view)
                    and dist(h['point'][:2],geo[i][2:4])<.015):
                mouth[i] = h
        seed = defaultdict(dict)
        labels = {}
        for h in completed:
            if (h.get('view')!=k or h.get('role')=='reverse' or not h.get('binding') or
                    h.get('edge') not in mouth):
                continue
            title,n = h['binding']
            i = h['edge']
            if (n not in by_name or not by_name[n].get('hole') or by_name[n].get('tol')
                    or (view.get('name') and title!=view['name'])
                    or mouth[i]['id'] not in h.get('members',())):
                continue
            labels[n] = h
            if (k,n) in difficult:
                seed[mouth[i]['face']][i] = n
        pairs = list(_locators(rows,geo,view,supports.get(k,{})))
        for face,names in sorted(seed.items()):
            for group in _clusters(names,geo,4*height):
                if len(group)<3:
                    continue
                place = {n for i in group for n in difficult[k,names[i]]}
                if len(place)<4:
                    continue
                cluster = set(group)
                # 沿真实测量的两端展开紧邻的孔。相同高度或孔径都不是归组依据。
                for _,(a,b),_ in pairs:
                    for i,j in ((a,b),(b,a)):
                        if (i in group and j in mouth and mouth[j]['face']==face
                            and dist(geo[i][2:4],geo[j][2:4])<=4*height):
                            cluster.add(j)
                axes = defaultdict(set)
                for _,(a,b),direction in pairs:
                    for i,j in ((a,b),(b,a)):
                        if i in cluster and j not in cluster:
                            axes[j].add(direction)
                origins = [i for i,x in axes.items() if len(x)==2]
                if len(origins)!=1:
                    continue
                origin, = origins
                edges = cluster|{origin}
                locations = {n:list(ids) for n,ids,_ in pairs if set(ids)<=edges}
                if len(place & locations.keys())<4:
                    continue
                # 直到所有目标沿尺寸和同一工序的等位关系回到公共定位基准才可拆出。
                reached = {origin}
                while True:
                    found = {i for ids in locations.values() if set(ids)&reached for i in ids}
                    if found<=reached:
                        break
                    reached.update(found)
                if not edges<=reached:
                    continue
                local = {mouth[i]['id'] for i in cluster}
                transfer,keep = {},[]
                for n,h in labels.items():
                    if h['edge'] not in cluster:
                        continue
                    if set(h['members'])<=local:
                        transfer[n] = [h['edge']]
                    else:
                        keep.append(n)
                if len(transfer)<2:
                    continue
                profile = _profile_circle(edges,geo,view['scale'],height)
                if any(old['view']==k and (set(old.get('edges',())) & cluster or
                       dist(old['profile'][:2],profile[:2])<old['profile'][2]+profile[2]) for old in existing):
                    continue
                proposals.append(dict(view=k,face=face,origin=origin,edges=sorted(edges),
                    locations=locations,callouts=transfer,retain=sorted(keep),profile=profile,
                    height=height,scale=view['scale']*2.,difficult=sorted(place & locations.keys())))
    return sorted(proposals,key=lambda p:(-len(p['difficult']),p['view'],p['origin']))


def _free_slot(layout, limits, half, origin):
    """按已画出的轮廓、标注及图框分行查找空白。视图的矩形外框不等于实际占用。"""
    x0,y0,x1,y1 = limits
    w,h = half
    rects = [b for _,b in layout.rects]
    for _,_,(a,b,c,d) in layout.lines:
        rects.append((min(a,c),min(b,d),max(a,c),max(b,d)))
    best = None
    for y in range(int(y0+h)+1,int(y1-h),3):
        busy = sorted((a-w,c+w) for a,b,c,d in rects if b<y+h and d>y-h)
        left = x0+w
        for a,c in busy+[(x1-w,x1+w)]:
            right = min(a,x1-w)
            if right-left>.5:
                x = (left+right)/2
                rank = dist((x,y),origin) - min(20.,right-left)
                if best is None or rank<best[0]:
                    best = rank,(round(x,2),y)
            left = max(left,c)
            if left>x1-w:
                break
    if best:
        return best[1]


def _index_place(layout, limits, profile, height, outline, omit):
    from turret_proximity import exterior
    from math import cos,sin,radians
    from sheet_layout import overlap,inside,crosses
    x,y,r = profile
    choices = []
    for length in (4*height,6*height,8*height,10*height):
        for angle in range(0,360,15):
            u,v = cos(radians(angle)),sin(radians(angle))
            lx,ly = x+(r+length)*u,y+(r+length)*v
            box = (lx-height,ly-1.5*height,lx+height,ly+1.4*height)
            if any(a<b for a,b in zip(box[:2],limits[:2])) or any(
                    a>b for a,b in zip(box[2:],limits[2:])):
                continue
            if any(overlap(box,b) for key,b in layout.rects if key not in omit) or any(
                    inside(l,box) for key,_,l in layout.near(box) if key not in omit):
                continue
            leader = (lx,ly-height*.8,x+r*u,y+r*v)
            if any(inside(leader,b) for key,b in layout.rects if key not in omit):
                continue
            hits = sum(crosses(l,leader) for key,_,l in layout.near(leader) if key not in omit)
            choices.append(((hits+4*(exterior((lx,ly),outline)<height),length,abs(v)),(round(lx,2),round(ly,2))))
    if choices:
        return min(choices)[1]


def arrange(proposals,annotations,geometry,views,*,limits,exclusions=(),details=None,strokes=(),letters=()):
    """给出原生局部图所需的圆、比例、落位及索引。不具备清楚的放大位置则保留母图。"""
    from sheet_layout import Layout
    if not proposals:
        return []
    used = {str(k).upper() for k in (*views,*letters)}
    layout = Layout(annotations,geometry,{k:m['scale'] for k,m in views.items()},
                    exclusions,details=details)
    for i,ln in enumerate(strokes):
        layout.add(('axis',i),'axis',ln)
    from turret_proximity import geometry_hulls
    hulls = geometry_hulls(layout)
    plans = []
    for spec in proposals:
        plan = dict(spec)
        profile = spec['profile']
        h = spec['height']
        transferred = {(spec['view'],n) for n in (*spec['locations'],*spec['callouts'])}
        index = _index_place(layout,limits,profile,h,hulls.get(spec['view'],()),transferred)
        radius = profile[2]*spec['scale']/views[spec['view']]['scale']
        w,v = radius+11*h,radius+5*h
        pos = _free_slot(layout,limits,(w,v),profile[:2])
        next_letter = next((a for a in 'ABCDEFGHJKLMNPQRSTUVWXYZ' if a not in used),None)
        if not pos or not index or not next_letter:
            plan['action'] = '另张常规投影复核'
        else:
            x,y = pos
            layout.rects.append((('reserve',next_letter),(x-w,y-v,x+w,y+v)))
            a,b = index
            layout.rects.append((('index',next_letter),(a-h,b-1.5*h,a+h,b+1.4*h)))
            used.add(next_letter)
            plan.update(action='局部放大',letter=next_letter,index=index,position=pos)
        plans.append(plan)
    return plans
