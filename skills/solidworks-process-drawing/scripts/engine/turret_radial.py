"""同一加工平面内，跟随单个直孔沿其已标径向移动。所有输入来自实测孔口和已登记的中心距。"""
from copy import deepcopy
from math import dist, pi
from sheet_layout import bounds,inside,overlap
from turret_engine import num
from turret_verify import _key
from drawing_delivery import ensure


def _profile(faces,w):
    if (not w or w.get('ThreadDepth') or w.get('EndCondition')!=0 or len(w['codes'])!=2
        or not w.get('HoleDiameter') or not w.get('HoleDepth')):return
    if any(type(i)!=int or i<0 or i>=len(faces)for i in w['codes']):return
    pair={faces[i]['code'][0]:faces[i]for i in w['codes']}
    if set(pair)!={4002,4003} or not pair[4002]['rev']:return
    if any(f['ft']!=w['feature'] for f in pair.values()):return
    bar=pair[4002]
    if abs(bar['code'][1]-pi*w['HoleDiameter']*w['HoleDepth'])>.005:return
    return pair


def _difference(a,b):
    return [x-y for x,y in zip(a,b)]


def _project(p,mat):
    return [1000.*mat[9+i]+mat[12]*sum(x*u for x,u in zip(p,mat[i:9:3]))for i in range(2)]


def _shift_position(p,delta):
    return [round(x+d,3) or 0. for x,d in zip(p,delta)]


def _room(rows,xy):
    """只允许小范围跟随，文字避开相邻尺寸、引线和图框，不把变动扩散至其他视图。"""
    selected=[r for r in rows if r['n']in xy]
    if len(selected)!=len(xy):return False
    for r in selected:
        offset=xy[r['n']]
        if dist(offset,[0.,0.])>.8:return False
        for t in r.get('text')or []:
            box=bounds(t,r['t'],*offset)
            if not box:continue
            if box[0]<35 or box[2]>1176 or box[1]<10 or box[3]>829:return False
            for other in rows:
                if other is r:continue
                delta=xy.get(other['n'],(0.,0.))
                for v in other.get('text')or []:
                    keep=bounds(v,other['t'],*delta)
                    if keep and overlap(box,keep):return False
                if any(inside(line,box) for line in other.get('line',[])):return False
    return True


def _match(oldpair,newpair,base,reference,chart):
    cyl,new=oldpair[4002],newpair[4002]
    p0,p1=cyl['props'][:3],new['props'][:3]
    if dist(p0,p1)<.0001:return
    if cyl['props'][3:]!=new['props'][3:]:return
    normal=[v/1000. for v in cyl['props'][3:6]]
    if abs(sum(x*y for x,y in zip(normal,_difference(p1,p0))))>.00001:return
    links=[r for r in reference['records'] if any(t[0]=='edge' and cyl['j']in t[2] for t in r['targets'])]
    if len(links)!=2 or len({t['view'] for t in links})!=1 or any(t['kind']!=4 for t in links):return
    h,spacing=sorted(links,key=lambda t:0 if t['hole']else 1)
    if not h['hole'] or spacing['hole'] or spacing.get('arc')!=[1,1] or spacing.get('tol'):return
    if not h['diameter']['text'].startswith('<MOD-DIAM>'):return
    k=h['view']
    view=reference['views'][k][0]
    mat=base['views'][view]['transform']
    anchors={r['name']:r for r in base['records'] if r['view']==view}
    label,measure=anchors[h['name']],anchors[spacing['name']]
    if len(label['targets'])!=1 or len(measure['targets'])!=2:return
    edge=label['targets'][0]
    if edge[0]!='edge' or edge[1][0]!='circle' or len(edge[1])!=5 or dist(edge[1][1],p0)>.0001:return
    if edge not in measure['targets']:return
    other=next((e for e in measure['targets']if e!=edge),None)
    if other is None or other[0]!='edge' or other[1][0]!='circle':return
    old=edge[1][1];origin=other[1][1]
    if not any(f in other[2]and f[1]==4001 for f in edge[2]):return
    d=measure['dimension']
    r=d['value']*1000.
    if (d['type']!=2 or d.get('precision',-1)<0 or r<=0 or abs(dist(old,origin)-r)>.00002
        or len(measure['text'])!=1 or measure['text'][0][0]!=num(r) or any(d['fields'])):return
    new_radius=round(dist(p1,origin),d['precision'])
    if new_radius<=0 or len(num(new_radius))>len(num(r)):return
    factor=new_radius/r-1.
    delta=[(a-b)*factor for a,b in zip(old,origin)]
    if dist(_difference(p1,old),delta)>.00009:return
    center=_project(origin,mat)
    vec=_difference(_project(old,mat),center)
    size=dist(vec,(0,0))
    if abs(size-mat[12]*r)>.00002:return
    unit=[t/size for t in vec]
    extension=sum(x*y for x,y in zip(unit,_difference(measure['position'],center)))
    positions={h['name']:[x*factor for x in vec],spacing['name']:[x*extension*factor for x in unit]}
    if not _room(chart['ann'][k],positions):return
    return dict(view=view,name=cyl['ft'],before=old,after=p1,axis=origin,shift=delta,box=new['code'][2],
                diameter=cyl['props'][6]*2,positions=positions,measure=spacing['name'],radii=[r,new_radius])


def align(old,new,wiz,wiz2,reference,base,chart):
    """消去由径向定位尺寸直接约束的平移，其余几何仍交给完整同族识别。"""
    byname={w['feature']:w for w in wiz2}
    result=list(new)
    motions=[]
    for a in wiz:
        b=byname.get(a['feature'])
        left,right=_profile(old,a),_profile(new,b)
        if not left or not right:continue
        info=_match(left,right,base,reference,chart)
        if not info:continue
        motions.append(info)
        for f in right.values():
            rec=deepcopy(f)
            sh=info['shift']
            for j in range(3):
                rec['props'][j]=round(rec['props'][j]-sh[j],4)
                for t in (j,j+3):rec['code'][2][t]=round(rec['code'][2][t]-sh[j],4)
            result[rec['j']]=rec
    return result,motions


def follow(canonical,motions):
    """按已知向量推算入口圆、邻面、中心符号、尺寸和文字。不得从待验收结果反推。"""
    for info in motions:
        shift,old=info['shift'],info['before']
        count=0
        for t in canonical['records']+canonical['auxiliary']:
            moved=False
            for edge in t['targets']:
                if (edge[0]!='edge' or edge[1][0]!='circle' or dist(edge[1][1],old)>.00002 or
                    abs(2*edge[1][3]-info['diameter'])>.00001):continue
                ensure(len(edge[1])==5 and t['view']==info['view'],'孔位还有未核实的跨视图标注')
                wall,=[a for a in edge[2] if a[1]==4002]
                # 圆柱参数保留到米的 9 位，比纸面边圆心多一位，先变换再统一舍入。
                precise=[x*1000. for x in wall[4][:3]]
                ensure(dist(precise,old)<.00002,'孔口与圆柱轴起点不一致')
                edge[1][1]=[round(x+s,5) or 0. for x,s in zip(precise,shift)]
                wall[3]=[round(v,3) or 0. for v in info['box']]
                wall[4][:3]=[round(x+s/1000.,9) or 0. for x,s in zip(wall[4],shift)]
                edge[2].sort(key=_key)
                moved=True
            if not moved:continue
            t['targets'].sort(key=_key)
            if t['kind']==13:continue
            ensure(t['kind']==4 and t['name']in info['positions'],'检测到未登记的联动尺寸')
            count+=1
            t['position']=_shift_position(t['position'],info['positions'][t['name']])
            if t['name']==info['measure']:
                value=info['radii'][1]
                t['dimension']['value']=round(value*.001,9)
                t['text'][0][0]=num(value)
        ensure(count==2,'变更孔缺少实际孔径或径向定位尺寸')
