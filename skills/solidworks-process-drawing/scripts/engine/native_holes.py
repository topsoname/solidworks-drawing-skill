"""把工程图孔注中的分布圆、总深文字转换为实际几何和 SW 原生符号。"""
import re
from math import dist,hypot,atan2,pi
from drawing_rules import check

DEPTH='<HOLE-DEPTH>'
DIA='<MOD-DIAM>'


def native_depth(text):
    # 只改孔注中直径后的孔深；不碰局部牙深例外、盲孔说明或标题栏。
    return re.sub(r'((?:<MOD-DIAM>|[Φ⌀Ø])\d+(?:\.\d+)?)[ \t　]*总深[ \t　]*(?=\d)',r'\1'+DEPTH,text)


def pitch_note(text):
    rows=text.splitlines()
    hits=[]
    for j,s in enumerate(rows):
        t=re.fullmatch(r'\s*(分布圆|节圆|PCD)?\s*(?:<MOD-DIAM>|[Φ⌀Ø])\s*(\d+(?:\.\d+)?)\s*(均布)?\s*',s,re.I)
        if t and (t[1] or t[3]):
            hits.append((j,float(t[2]),bool(t[3])))
    if len(hits)!=1:return
    j,v,even=hits[0]
    return v,'\r\n'.join(rows[:j]+rows[j+1:]),even


def circle_members(sketch,edges,scale,minimum=3):
    xc,yc=sketch['center']
    d=sketch['diam']
    members={}
    for i,g in edges.items():
        if g[1]!='c' or abs(g[5]-360)>.001:continue
        if abs(hypot(g[2]-xc,g[3]-yc)*2/scale-d)>.003:continue
        members[i]=atan2(g[3]-yc,g[2]-xc)%(2*pi)
    distinct=sorted({round(a,5)for a in members.values()})
    check(len(distinct)>=minimum,'缺少可验证该分布圆的孔中心')
    differences=[y-x for x,y in zip(distinct,distinct[1:]+[distinct[0]+2*pi])]
    return sorted(members,key=lambda i:members[i]),max(differences)-min(differences)<.0001


def pattern_plan(sketches,edges,scale,notes):
    tasks=[]
    for a in notes:
        rec=pitch_note(a['s'])
        if not rec:continue
        diameter,rest,even=rec
        matching=[]
        for sk in sketches:
            if sk['type']!=1 or not sk.get('cn') or abs(sk.get('diam',0)-diameter)>.001:continue
            members,regular=circle_members(sk,edges,scale)
            if a.get('targets') and set(a['targets'])<=set(members):
                matching.append((sk,members,regular))
        check(len(matching)==1,'原生分布圆和孔中心对应关系不唯一')
        sk,members,regular=matching[0]
        if even:check(regular,'孔心不等分，不能标均布')
        if rest:
            q=re.match(r'^(\d+)[-×xX]M',rest)
            check(q and int(q[1])==len(members),'标注孔数与实际分布圆不一致')
        tasks.append(dict(original=a['n'],diameter=diameter,remain=rest,equal=even,
                          members=members,sketch=sk))
    return tasks


def drill_entry(cut,diameter,depth,geometry,adj,faces,wizards,views):
    """剖切截圆只能用于识别轴线。由钻孔特征、钻尖、圆柱和投影孔口查找实际入口。"""
    check(cut[1]=='c' and abs(cut[4]-diameter)<.001,'剖面截圆直径不匹配')
    choices=[]
    for feature in wizards:
        if abs(feature.get('HoleDiameter',0)-diameter)>.001 or abs(feature.get('HoleDepth',0)-depth)>.001:continue
        for i in feature['codes']:
            f=faces[i]
            if f['code'][0]!=4002:continue
            origin=f['props'][:3]
            axis=f['props'][3:6]
            j=max(range(3),key=lambda t:abs(axis[t]))
            if abs(axis[j])<999.999:continue
            if any(abs(cut[9][q]-origin[q])>.001 for q in (0,1,2) if q!=j):continue
            bb=f['code'][2]
            if not bb[j]-.001<=cut[9][j]<=bb[j+3]+.001:continue
            tip=[faces[n]['props'][:3]for n in feature['codes']if faces[n]['code'][0]==4003 and
                 all(abs(faces[n]['props'][t]-origin[t])<.001 for t in range(3) if t!=j)]
            if len(tip)!=1 or abs(dist(origin,tip[0])-depth)>.001:continue
            for k in views:
                for edge,g in geometry[k].items():
                    if g[1]!='c' or abs(g[5]-360)>.001 or dist(origin,g[9])>.002:continue
                    # 入口允许是上游攻丝开口，必须可回溯到底孔和同轴台阶。
                    if g[4]+.001<diameter:continue
                    pilots=[ii for ii,t in geometry[k].items()if t[1]=='c'and
                           abs(t[4]-diameter)<.001 and dist(t[2:4],g[2:4])<.002 and
                           set(feature['codes']).intersection(adj[k].get(ii,()))]
                    if len(pilots)!=1:continue
                    if edge!=pilots[0]:
                        names={faces[ff]['ft']for ff in adj[k][edge]if ff>=0}
                        if not any(faces[ff]['ft'] in names and ff not in feature['codes']
                                   for ff in adj[k][pilots[0]] if ff>=0):continue
                    choices.append((k,edge,pilots[0],feature['feature']))
    check(len(choices)==1,'找不到唯一的外侧实际钻孔入口，不能按剖切截圆移注')
    return choices[0]

def leader_gap(dim,sketch,edges,scale):
    ids,_=circle_members(sketch,edges,scale)
    p=dim['line'][0][:2]
    check(abs(dist(p,sketch['center'])-sketch['diam']*scale*.5)<.018,'直径箭头未落在分布圆')
    return min(dist(p,edges[i][2:4])-edges[i][4]*scale*.5 for i in ids)


def choose_position(plan,source,edges,scale,scene,view):
    """在已有标注周围寻找未占用位置，优先落在两孔之间，避开孔口和邻近文字。"""
    from sheet_layout import inside,overlap,crosses
    c=plan['sketch']
    cx,cy=c['center']
    rad=c['diam']*scale/2
    excluded=(view,source['n'])
    px,py=source['p'][:2]
    # 孔规格仍保留时需给原占位留出间隔。
    result=[]
    for x0,y0 in [(px,py),(cx-rad-18,cy),(cx+rad+18,cy)]:
        for dy in (0.,-10.,10.,-20.,20.,-30.,30.,-40.,40.):
            for dx in (0.,-8.,8.,-16.,16.):
                x,y=x0+dx,y0+dy
                if min(x,y)<13:continue
                rect=(x-7.,y-2.8,x+7.,y+2.7)
                elbow=x+(6.5 if x<cx else -6.5),y-2.
                l=dist(elbow,(cx,cy))
                if l<rad+8:continue
                end=cx+(elbow[0]-cx)*rad/l,cy+(elbow[1]-cy)*rad/l
                gap=min(dist(end,edges[i][2:4])-edges[i][4]*scale*.5 for i in plan['members'])
                if gap<1.65:continue
                path=elbow+end
                if any(overlap(r,rect)or inside(path,r) for who,r in scene.rects
                       if who!=excluded or plan['remain']):continue
                if any(inside(s,rect)for who,_,s in scene.near(rect)if who!=excluded or plan['remain']):continue
                hits=sum(1 for who,role,s in scene.near(path)
                         if who!=excluded and role!='e' and crosses(path,s))
                result.append((hits,.8*dist(end,elbow)+.35*dist((x,y),(px,py))-min(4.,gap),x,y))
    check(result,'可用区域内没有清晰的分布圆位置')
    return min(result)[-2:]


def process(batch,*,wizards=None,entry_views=(),positions=None,details=None):
    """在本件工作副本执行，新尺寸和真实孔口验证通过后，才移除文字标注。"""
    from association_guard import confirm
    from sheet_layout import Layout
    b=batch.b;api=batch.api
    todo={(k,n):a.GetSpecificAnnotation.GetText for k,d in batch.ob.items() for n,a in d.items()
          if a.GetType==6 and a.GetLeaderCount and a.GetAttachedEntityCount3}
    def set_text(k,n,text):
        ann=batch.ob[k][n]
        note=ann.GetSpecificAnnotation
        check(note.SetText(text) and note.GetText==text and not ann.IsDangling,'孔标注更新失败')
    for (k,n),s in todo.items():
        t=native_depth(s)
        if t!=s:
            set_text(k,n,t)
            batch.record('native_depth',k,n,t)
    if not any(pitch_note(s) or (k.islower() and re.fullmatch(
            r'<MOD-DIAM>\d+(?:\.\d+)?<HOLE-DEPTH>\d+(?:\.\d+)?',s))for (k,n),s in todo.items()):return
    data=batch.data()
    if entry_views and wizards:
        records=list(wizards.values())
        for k,aa in data.items():
            if not k.islower():continue
            for a in aa:
                if a['t']!=6 or len(a.get('targets',()))!=1:continue
                target=a['targets'][0]
                if type(target)!=int or min(batch.adj[k][target])>=0:continue
                mo=re.fullmatch(r'<MOD-DIAM>(\d+(?:\.\d+)?)<HOLE-DEPTH>(\d+(?:\.\d+)?)',a['s'])
                if not mo:continue
                z,opening,bore,feature=drill_entry(b.G[k][target],float(mo[1]),float(mo[2]),
                        b.G,batch.adj,batch.faces,records,entry_views)
                ref=[x for x in data[z]if x['t']==6 and x.get('targets')==[opening]and len(x.get('leader',()))==1]
                check(len(ref)==1,'孔口没有可合并的唯一标注')
                item=ref[0]
                check(re.fullmatch(r'(?:Rc|G)\d+/\d+<HOLE-DEPTH>\d+(?:\.\d+)?',item['s']),'需分别确认组合孔的加工要求')
                main=batch.verify_edge(z,opening)
                batch.verify_edge(z,bore)
                set_text(z,item['n'],item['s']+'\r\n'+a['s'])
                confirm(b.V[z],batch.ob[z][item['n']],[main],True)
                check(api['remove'](b.m,batch.ob[k][a['n']]),'无法安全移除剖切截圆上的旧标注')
                batch.record('drill_entry',z,item['n'],[feature,opening,bore,k,a['n']])
    for k in b.G:
        aa=[a for a in data[k] if a['t']==6 and a.get('targets')and pitch_note(a['s'])]
        if not aa:continue
        vi=b.V[k];scale=vi.ScaleDecimal
        plans=pattern_plan(api['skPaper17'](vi),b.G[k],scale,aa)
        for p in plans:
            sk=p['sketch'];d=p['diameter']
            sg=next(s for s in vi.GetSketch.GetSketchSegments if tuple(s.GetID)==tuple(sk['id']))
            check(sg.GetType==1 and sg.ConstructionGeometry and abs(sg.GetRadius*2000-d)<.001,
                  '视图内的分布圆已改变')
            existing=[a for a in vi.GetAnnotations if a.GetType==4 and a.GetSpecificAnnotation.Type2==6
                      and sg in (a.GetAttachedEntities3 or ())]
            check(len(existing)<=1,'同一个分布圆已经有重复的直径尺寸')
            if existing:
                obj=existing[0]
            else:
                if (k,d) in (positions or {}):x,y=positions[k,d]
                else:
                    batch.read()
                    scene=Layout(batch.data(),b.G,{v:b.V[v].ScaleDecimal for v in b.G},details=details)
                    origin=next(a for a in aa if a['n']==p['original'])
                    x,y=choose_position(p,origin,b.G[k],scale,scene,k)
                number=api['dn'](b,k,[sg],x,y,'d',d,prec=len(f'{d:g}'.partition('.')[2]),loc=(x,y))
                check(number is not None,'原生分布圆直径创建失败')
                obj=b.ob[k][b.hist[-1][2]]
            di=obj.GetSpecificAnnotation
            di.SolidLeader=False
            di.SetSecondArrow(False,False)
            check(di.Type2==6 and not di.GetOverride and not obj.IsDangling and sg in obj.GetAttachedEntities3
                  and abs(di.GetDimension2(0).SystemValue*1000-d)<.001,'分布圆实测值或关联目标异常')
            if p['equal']:
                holes=[a for a in data[k] if a['t']==4 and a['hole'] and
                       re.match(r'^'+str(len(p['members']))+'-M',''.join(t[0]for t in a['text']))]
                check(len(holes)==1,'均布要求无法归属到唯一螺孔组')
                host=batch.ob[k][holes[0]['n']]
                check(any(b.E[k][j]in(host.GetAttachedEntities3 or ())for j in p['members']),'均布要求与孔系不一致')
                h=host.GetSpecificAnnotation
                before=h.GetText(7)
                check('<hw-threaddesc>' in before,'缺少孔向导原生关联')
                if '均布'not in ''.join(api['ddtext'](host)):
                    h.SetText(2,' 均布')
                    check('均布'in ''.join(api['ddtext'](host)) and h.GetText(7)==before,'孔数量或均布要求未保留')
            if p['remain']:set_text(k,p['original'],p['remain'])
            else:check(api['remove'](b.m,batch.ob[k][p['original']]),'旧分布圆文字无法移除')
            batch.record('pitch_diameter',k,obj.GetName,[d,p['members']])
    batch.read()
