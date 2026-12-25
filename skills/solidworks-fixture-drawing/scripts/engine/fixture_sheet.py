"""夹具图。用投影后的纸面毫米排版，对同一投影上的孔心作双向检查。"""
from dataclasses import dataclass
from itertools import combinations
from math import hypot,dist,isfinite
from collections import defaultdict
from pathlib import Path
import re

def require(ok,msg):
    if not ok: raise ValueError(msg)

def essential_views(coverage,needs,required=(),*,preferred=(),sections=()):
    """每个要素都须有适于标注的投影。先求视图数量最少，再比较复杂度。"""
    req=tuple(dict.fromkeys(required));needs=set(needs)
    require(set(req)<=set(coverage),'必选投影没有有效覆盖依据')
    others=[k for k in coverage if k not in req]
    for n in range(len(others)+1):
        matches=[]
        for selected in combinations(others,n):
            subset=req+selected
            if set(needs)<=set().union(*(set(coverage[k])for k in subset)):
                matches.append(subset)
        if matches:
            return min(matches,key=lambda a:(len(set(a)&set(sections)),len(set(a)-set(preferred)),
                                            sum(len(coverage[k])for k in a),a))
    raise ValueError('没有可表达全部加工要素的视图组合')

@dataclass(frozen=True)
class Field:
    # 已扣除边框、标题栏、孔表、尺寸通道的可用矩形
    rect:tuple
    span:tuple
    turn:bool=False
    def capacity(self,turn):
        x,y,w,h=self.rect
        a,b=self.span[::-1] if turn else self.span
        require(min(w,h,a,b)>0,'视图范围无效')
        return min(w/a,h/b)
    def place(self,turn,scale):
        x,y,w,h=self.rect
        a,b=self.span[::-1] if turn else self.span
        require(min(w-a*scale,h-b*scale)>=-.0005,'所选比例会压住标注或图框')
        return (x+w/2,y+h/2,90 if turn else 0)

def fit(fields_by_sheet,*,paper=None,scale=None,smallest=0,series=None,minimum=.0):
    """依次试 A4、A3，再试必要的大图。可手选图幅和比例，不强制 1:1。"""
    order=(paper,) if paper is not None else (4,3,2,1,0)
    series=series or [2.,1.5,1.25,1.,.8,2/3,.5,1/2.25,.4,1/3,1/3.5,.25,.2,1/6,1/8,.1,1/12,1/15,1/20,1/25]
    if isinstance(scale,(tuple,list)):scale=scale[0]/scale[1]
    for fmt in order:
        candidates=[]
        for fields in fields_by_sheet.get(fmt,()):
            orient={k:bool(x.turn and x.capacity(True)>x.capacity(False)) for k,x in fields.items()}
            cap=min(x.capacity(orient[k])for k,x in fields.items())
            for factor in ([scale]if scale is not None else sorted(series,reverse=True)):
                if not isfinite(factor) or factor<=0 or factor>cap+1e-6 or factor+1e-6<minimum:continue
                if smallest and smallest*factor<1.12:continue
                loc={k:x.place(orient[k],factor)for k,x in fields.items()}
                candidates.append((factor,loc))
                break
        if candidates:
            factor,loc=max(candidates,key=lambda p:p[0])
            return fmt,factor,loc
    raise ValueError('所选图幅或比例不能满足尺寸、最小孔口和留白要求')

def property_values(preset,model,*,name,number='',ratio=None,category='工装图'):
    """优先读取当次模板。保留审批、日期、版本和图类的已有字段。"""
    def clean(x):return str(x).strip() if x is not None else ''
    out={}
    for key,fallback in [('名称',name),('图号',number),('图类',category)]:
        if clean(model.get(key)) and key!='图类':
            if clean(preset.get(key)) and clean(preset[key])!=clean(model[key]):raise ValueError('模型与模板冲突 '+key)
            # 工艺图框将 $PRPSHEET 和 $PRP 拼接，避免重复显示。
            if clean(preset.get(key)):out[key]=''
        elif not clean(preset.get(key)) and clean(fallback):out[key]=clean(fallback)
    if ratio is not None:
        a,b=ratio
        require(a>0 and b>0,'比例非正')
        out['比例']=f'{a:g}:{b:g}'
    return out

def hole_text(kind,quantity=1,*,wizard=True,reverse=False):
    """使用孔向导变量，贯穿和部分牙深按层独立表达。普通实测直径只需后缀。"""
    from turret_drill_text import Z,TAP,THRU,DCB,qty,D
    p=qty(quantity,wizard); t=p+'<hw-threaddesc>'; through=' 通孔'
    if kind=='diameter':return {'prefix':qty(quantity,False)+D,'suffix':through}
    if kind=='sleeve':return {'prefix':qty(quantity,False)+D}
    cb=('反面'if reverse else '')+DCB
    return {'schema':{'tap':(t+Z+'<hw-threaddepth>',TAP),'mt':('',t+through),
             'partial':(t+Z+'<hw-threaddepth>',D+'<hw-tapdrldia>'+through),
             'plain':('',p+THRU+through),'blind':('',p+THRU+Z+'<hw-depth>'),
             'cb':(p+THRU+through,cb),'blind_cb':(p+THRU+Z+'<hw-depth>',cb)}[kind]}

def network(holes,tol=.001):
    """输入每个物理孔心的一条记录 {id: (x,y[,diameter])}。方向独立，距离不限。"""
    points={j:tuple(x[:2])for j,x in holes.items()}
    require(all(isfinite(x)for p in points.values()for x in p),'无效孔中心')
    parent={u:u for u in points}
    def root(u):
        while parent[u]!=u:
            parent[u]=parent[parent[u]];u=parent[u]
        return u
    links=[]
    for d in (0,1):
        z=1-d
        lines=[]
        for j in sorted(points,key=lambda j:points[j][z]):
            if not lines or abs(points[j][z]-points[lines[-1][0]][z])>tol:lines.append([])
            lines[-1].append(j)
        for row in lines:
            row.sort(key=lambda j:points[j][d])
            for a,b in zip(row,row[1:]):
                require(points[b][d]-points[a][d]>tol,'同轴多层孔须先合并为一个中心')
                links.append((d,a,b));parent[root(b)]=root(a)
    groups=defaultdict(list)
    for a in points:groups[root(a)].append(a)
    return list(groups.values()),links

def radius(holes,ids,links):
    # SW 线性组把连接段裁至两端各两倍十字半长。为短节距留出可见连接段。
    pitch=min((dist(holes[a][:2],holes[b][:2])for _,a,b in links if a in ids and b in ids),default=1e8)
    return min(1.48,pitch*.166,min(p[2]*.39 for i,p in holes.items() if i in ids and len(p)>2) if all(len(holes[j])>2 for j in ids) else 1.48)

def check_links(holes,lines,tol=.012):
    """核对实际显示线里的端点和方向。中心符号“已分组”不代表线已画出。"""
    groups,pairs=network(holes)
    missing=[]
    for d,a,b in pairs:
        z=1-d;y=holes[a][z];u=holes[a][d];v=holes[b][d]
        served=False
        for l in lines:
            if max(abs(l[z]-y),abs(l[z+2]-y))>tol:continue
            s,t=sorted((l[d],l[d+2]))
            if s>u+(v-u)*.46 or t<v-(v-u)*.46:continue
            # 线段须越过本对孔之间的中部。不能拿相邻尺寸线或单十字代替。
            if min(v,t)-max(u,s)<.2*(v-u)-tol:continue
            if s-u>3.45 or v-t>3.45:continue
            served=True;break
        if not served:missing.append((d,a,b))
    return {'horizontal':sum(d==0 for d,a,b in pairs),'vertical':sum(d==1 for d,a,b in pairs),'missing':missing}

@dataclass(frozen=True)
class ProcessFiles:
    template:Path
    frame:Path
    standard:Path
    properties:Path
    source:Path
    def inputs(self):
        return tuple(dict.fromkeys((self.template,self.frame,self.standard,self.properties,self.source)))

def process_files(source,menu,size=4,*,pattern='A{size}ME',standard='drawing.sldstd'):
    """Use the current configured ME menu, including its local property links, with the shared ME family as source."""
    source=Path(source);menu=Path(menu)
    require(size in (0,1,2,3,4),'不支持的工艺图幅')
    code=pattern.format(size=size)
    require(code and Path(code).name==code and code not in ('.','..'),'图幅文件名无效')
    src=source/'文件模板'/(code+'.drwdot')
    fmt=source/'图纸格式'/(code+'.slddrt')
    loc=menu/'工艺图纸'/(code+'.DRWDOT')
    now=menu/'图纸格式'/(code+'.slddrt')
    std=standard
    require(src.is_file() and fmt.is_file(),'未找到对应共享工艺原版 '+code)
    synced=loc.is_file()and now.is_file()and loc.stat().st_mtime_ns>=src.stat().st_mtime_ns and now.stat().st_mtime_ns>=fmt.stat().st_mtime_ns
    lib=menu if synced else source
    ui=menu/'自定义属性/工艺图属性.drwprp'
    out=ProcessFiles(loc if synced else src,now if synced else fmt,lib/'文档属性'/std,ui if ui.exists()else source/'自定义属性/工程图属性.drwprp',src)
    require(all(p.is_file() for p in out.inputs()),'工艺模板、图纸格式、制图标准或属性页缺失')
    return out

def field_defaults(path):
    """Only explicit defaults are presets. A combobox item or a sample is not a default."""
    import xml.etree.ElementTree as ET
    root=ET.parse(path).getroot()
    return {r.get('PropName'):r.get('DefaultValue') for r in root.iter('Control') if r.get('PropName') and (r.get('DefaultValue')or '').strip()}

def apply_defaults(model,files):
    manager=model.Extension.CustomPropertyManager('')
    raw={x:model.CustomInfo2('',x)for x in manager.GetNames or ()}
    for k,t in field_defaults(files.properties).items():
        if not str(raw.get(k)or '').strip():
            manager.Add3(k,30,t,2)
            require(model.CustomInfo2('',k)==t,'预设没有写入 '+k)
    return {x:model.CustomInfo2('',x)for x in manager.GetNames or ()}

def order_centers(members,links):
    """A SW linear set derives its direction from the first two references."""
    start=next(((a,b) for d,a,b in links if a in members and b in members and d==0),None)
    if start is None:start=next(((a,b)for d,a,b in links if a in members and b in members),None)
    if not start:return list(members)
    return list(start)+[i for i in members if i not in start]

def table_operation(desc,reverse=False):
    """Classify the actual linked wizard/diameter text. Never replace a linked native size field."""
    through=('贯穿' in desc or '通孔' in desc)
    thread=bool(re.search(r'\bM\d',desc))
    depth='<HOLE-DEPTH>' in desc
    cb='<HOLE-SPOT>' in desc
    require(through or depth,'孔表缺少终止条件 '+desc)
    if reverse:require(cb,'背面沉孔标记与模型不符')
    if cb:
        require(depth,'沉孔缺少深度')
        return ('通孔' if through else '盲孔')+'\r\n'+('背面'if reverse else '')+'沉孔'
    if thread:
        if through and depth:return '底孔通孔'
        return '螺纹通孔' if through else '螺纹盲孔'
    return '通孔' if through else '盲孔'

def chain_stations(items,threshold=6.5):
    """Actual station coordinates in sheet mm, keyed by view and direction. Only change shared arrow tips."""
    from collections import defaultdict
    small={}
    used=defaultdict(list)
    for view,key,axis,value,ends in items:
        a,b=ends
        if dist(a,b)>=threshold or dist(a,b)<.03:continue
        small[view,key]=dict(view=view,name=key,value=value,ends=ends,styles=[1,1])
        for j,(x,y) in enumerate(ends):
            used[view,axis,round(x,3),round(y,3)].append((key,j))
    for (k,axis,x,y),hits in used.items():
        if len(hits)!=2:continue
        vals=[small[k,t]['ends'][1-j][axis] for t,j in hits]
        if min(vals)<(x,y)[axis]<max(vals):
            for key,j in hits:small[k,key]['styles'][j]=3
    return [s for s in small.values() if 3 in s['styles']]

def short_dots(o):
    from turret_short import apply_dots, verify_dots
    items=[]
    for r in o.done:
        if r['kind'] not in ('h','v') or r['opt'].get('arrow')!=1:continue
        d=int(r['kind']=='v')
        k=r['k']
        ends=[[o.loc(k,j,d),r['xy'][1-d]][::1-2*d] for j in r['ref']]
        items.append((k,r['n'],d,r['mm'],ends))
    work=chain_stations(items)
    if work:
        apply_dots(o.batch,work)
        verify_dots(o.V,work)
    return work
