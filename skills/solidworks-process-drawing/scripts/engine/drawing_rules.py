"""二维图规则的几何执行部分，单位为图纸毫米。数据来自当次模型和工程图。"""
from math import hypot,dist,sin,cos,atan2,pi,ceil
from statistics import median
from collections import defaultdict, Counter
import re


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def eligible_face(face, purpose):
    """A confirmed job uses only its own classification for affected operations."""
    if 'shop_uses' not in face:
        return face.get('fc')==[255]*3
    if purpose not in face['shop_uses']:
        return True
    return face.get('shop_machined',False)


def projection_faces(edges, adjacent, faces, transform, axis):
    """可量取坐标的正投影加工面；同一面的多个可见边保留为候选。"""
    out=defaultdict(list)
    n=0 if axis=='h' else 1
    basis=[transform[j*3+n] for j in range(3)]
    for i,g in edges.items():
        if g[1]!='l' or abs(g[2+n]-g[4+n])>.001 or dist(g[2:4],g[4:6])<.2:
            continue
        for f in adjacent.get(i,()):
            if f<0 or faces[f]['code'][0]!=4001 or not eligible_face(faces[f],'finish'):
                continue
            if abs(sum(a*b for a,b in zip(basis,faces[f]['props'])))<.999999:
                continue
            out[f].append(i)
    return out


def paired_projection(rows, keys, edges, other, source_map, dest_map, axis, scale):
    """在两视图中匹配同一组平面，绝不靠相近距离改换尺寸基准。"""
    ix=2 if axis=='h' else 3
    ans=[]
    for pair,nom in zip(rows,keys,strict=True):
        target=[]
        for e in pair:
            candidates=[f for f,ii in source_map.items() if e in ii and f in dest_map]
            check(len(candidates)==1,'有多组候选加工面')
            f=candidates[0]
            choices=dest_map[f]
            check(max(other[j][ix] for j in choices)-min(other[j][ix] for j in choices)<.0005,
                  '目标视图的候选边不共面')
            dest=max(choices,key=lambda j:dist(other[j][2:4],other[j][4:6]))
            target.append([f,dest])
        check(abs(abs(other[target[0][1]][ix]-other[target[1][1]][ix])/scale-nom)<.0005,
              '换视图后测量值改变')
        ans.append(target)
    return ans


def align_stations(rows, tolerance=.6):
    """只拉齐同向、相接且近乎共线的尺寸。短尺寸外置的文字保持轴向位置。"""
    pts=defaultdict(list)
    for r in rows:
        pts[r['axis'],r['side']].append(r)
    out={}
    for group in pts.values():
        while group:
            chain=[group.pop(0)]
            for a in chain:
                for b in group[:]:
                    if max(abs(b['lane']-c['lane']) for c in chain)>tolerance:
                        continue
                    if min(abs(a['lo']-b['hi']),abs(a['hi']-b['lo']))<.002:
                        group.remove(b)
                        chain.append(b)
            if len(chain)<2:
                continue
            common=round(median(r['lane'] for r in chain),3)
            out.update({r['id']:common for r in chain if abs(r['lane']-common)>.002})
    return out


def nested_lanes(rows, clearance=7.):
    """沿轮廓向外排序。只交换同侧、套叠、有共同起点的尺寸，保持原有留白。"""
    out={}
    continuous={r["id"] for r in rows if any(r is not s and abs(s["lane"]-r["lane"])<.6 and min(abs(s["lo"]-r["hi"]),abs(s["hi"]-r["lo"]))<.01 for s in rows)}
    for a in sorted(rows,key=lambda r:r['hi']-r['lo']):
        for b in rows:
            if a['id'] in continuous or b['id'] in continuous: continue
            if b is a or (a['axis'],a['side'])!=(b['axis'],b['side']):
                continue
            if b['lo']>a['lo']+.001 or b['hi']<a['hi']-.001:
                continue
            if min(abs(a[f]-b[f]) for f in ('hi','lo'))>.001:
                continue
            if b['hi']-b['lo']-a['hi']+a['lo']<.001:
                continue
            u=out.get(a['id'],a['lane'])
            v=out.get(b['id'],b['lane'])
            if a['side']*(u-v)>clearance and a.get('free',True) and b.get('free',True):
                out.update({a['id']:v,b['id']:u})
    return out


def normalize_hole(text):
    lines=text.replace('\r\n','\n').split('\n')
    head=re.match(r'^(\d+)[-×xX](?=(?:M|G|Rc|Φ|<MOD-DIAM>))',lines[0])
    return (int(head[1]) if head else 1,
            (text[head.end():] if head else text))


def hole_families(view, edges, adj, faces, annotations):
    """按实际孔特征及加工要求匹配，不用孔径或文字相同代替同一孔系。"""
    byfeature=defaultdict(dict)
    def feature(i):
        g=edges[i]
        if g[1]!='c' or abs(g[5]-360)>.005 or len(g[9])!=3:
            return
        candidates=[]
        for f in adj.get(i,()):
            if f<0:continue
            fc=faces[f]
            if fc['code'][0]!=4002:continue
            if not re.search('螺纹孔|钻孔|沉头孔|柱形沉头孔|异型孔|直径.*孔|孔向导',fc['ft']):continue
            candidates.append(fc['ft'])
        if len(candidates)==1:
            return (view,candidates[0],round(g[4],4),round(g[6],4))
    for i,g in edges.items():
        f=feature(i)
        if f:
            byfeature[f][tuple(g[9])]=i
    notes=defaultdict(list)
    for a in annotations:
        if a['t']!=6 or not a.get('targets') or not a.get('leader'): continue
        if not all(type(i)==int and i in edges for i in a['targets']):continue
        if len(a['leader'])!=len(a['targets']):continue
        keys={feature(i) for i in a['targets']}
        if len(keys)!=1 or None in keys:continue
        count,s=normalize_hole(a['s'])
        if not re.match('^(M[0-9]|G[0-9]|Rc[0-9]|Φ|<MOD-DIAM>)',s):continue
        f=next(iter(keys))
        notes[f,s].append((a,count))
    tasks=[]
    for (f,s),items in notes.items():
        group=list(byfeature[f].values())
        count=len(group)
        if count<2 or sum(n for _,n in items)!=count:continue
        # 不同孔组即使规格相同也分开。组内允许非共线的孔。
        if len(set(i for a,_ in items for i in a['targets']))<len(items):continue
        leader=min(((a,j,i) for a,_ in items for j,i in enumerate(a['targets'])),
                   key=lambda row:dist(row[0]['leader'][row[1]][-6:-4], row[0]['leader'][row[1]][-3:-1]))
        keep,j,i=leader
        tasks.append(dict(feature=f[1],view=view,members=group,target=i,text=f'{count}-'+s,
                          sources=[a['n'] for a,_ in items],name=keep['n'],
                          foot=keep['leader'][j][-6:-4],pos=keep['p'][:2],
                          change=len(items)>1 or len(keep['targets'])!=1 or keep['s']!=f'{count}-'+s))
    return tasks


def finish_groups(items):
    """一个面重复出现仅保留最清晰者，存在不同工艺或分区要求时不得删除。"""
    grouped=defaultdict(list)
    for r in items:
        if r.get('faces') and all(f>=0 for f in r['faces']):
            grouped[tuple(sorted(set(r['faces']))),r.get('zone')].append(r)
    drop=[]
    for family in grouped.values():
        if len(family)<2 or len({(r['ra'],r.get('process','')) for r in family})!=1:continue
        best=min(family,key=lambda r:(r['obstructed'],not r.get('dimensioned',False),not r['outside'],r['length']))
        drop.extend(r['id']for r in family if r is not best)
    return drop


def offset_branch(g, dist_from_end):
    """两端沿原投影线外伸，返回符号可放置的坐标。"""
    if g[1]!='l':return []
    x,y,u,v=g[2:6]
    l=hypot(u-x,v-y)
    if l<.05:return []
    p=dist_from_end/l
    return [(x+p*(x-u),y+p*(y-v)),(u+p*(u-x),v+p*(v-y))]


def stations(ann, names, axis, side):
    """从 SOLIDWORKS 尺寸界线读取两端，忽略文字偏置。"""
    pos=0 if axis=='h' else 1
    rows=[]
    for a in ann:
        if a['n'] not in names or a['t']!=4:continue
        check(a['type'] in (2,11,12) and not a.get('over'), '需要原生线性尺寸')
        ends=sorted(r[pos] for r in a.get('line',[]) if abs(r[pos]-r[pos+2])<.001 and
                    abs(r[1-pos]-r[3-pos])>1.)
        check(len(ends)>=2,'尺寸界线不足')
        rows.append({'id':a['n'],'axis':axis,'side':side,'lo':ends[0],'hi':ends[-1],
                     'lane':a['p'][1-pos],'pos':a['p'][:2]})
    check(len(rows)==len(names),'尺寸链缺少成员')
    return rows


def layout_lanes(rows, tolerance=.6):
    shifts=nested_lanes(rows)
    newrows=[dict(r,lane=shifts.get(r['id'],r['lane'])) for r in rows]
    shifts.update(align_stations(newrows,tolerance))
    todo=[]
    for r in rows:
        if r['id'] not in shifts: continue
        pos=list(r['pos'])
        at=0 if r['axis']=='h' else 1
        pos[1-at]=shifts[r['id']]
        if r['lo']<pos[at]<r['hi']:pos[at]=(r['hi']+r['lo'])/2
        todo.append([r['id'],*pos])
    return todo


def metadata_adjacent(loader,keys):
    return {k:{int(i):v for i,v in loader(('fxadj' if k in 'MNPS' else 'adj0')+(k*2 if k.islower()else k)).items()} for k in keys}


def orient_last(leader,contour):
    """给出可平移量。垂直箭头沿原边法线，弧线沿半径。"""
    x,y,u,v=leader
    if contour[1]=='l':
        a,b,c,d=contour[2:6]
        length=hypot(c-a,d-b)
        check(length>.001,'投影过短')
        tx,ty=(c-a)/length,(d-b)/length
        check(abs((u-a)*ty-(v-b)*tx)<.03,'公差箭头与目标不一致')
    else:
        cx,cy=contour[2:4]
        length=hypot(u-cx,v-cy)
        check(length>.001,'圆心不是轮廓')
        tx,ty=(cy-v)/length,(u-cx)/length
    amount=(u-x)*tx+(v-y)*ty
    return amount*tx,amount*ty


def self_check_family(operations):
    seen=set()
    for op in operations:
        check(len(op['members'])==normalize_hole(op['text'])[0], '数量与源孔系不一致')
        check(op['target'] in op['members'], '代表孔不属于本孔系')
        for n in op['sources']:
            check((op['view'],n) not in seen,'孔注释不能重复处理')
            seen.add((op['view'],n))


def outer_chains(data):
    """仅选择轮廓外有两条清晰界线且平行于图框的原生定位尺寸。"""
    buckets=defaultdict(list)
    for a in data:
        if a['t']!=4 or a['type'] not in (2,11,12) or a['over'] or a['hole'] or not a['text']:continue
        if a['par'] or a['tol']!=0 or len(a['line'])<3: continue
        t=a['text'][0][-1]
        if min(abs(sin(t)),abs(cos(t)))>.001:continue
        axis='h' if abs(sin(t))<.001 else 'v'
        i=1 if axis=='h' else 0
        a1,a2=a['line'][:2]
        if any(abs(r[1-i]-r[3-i])>.0001 for r in (a1,a2)):continue
        delta=[a['p'][i]-r[i] for r in (a1,a2)]
        if delta[0]*delta[1]<=0 or min(map(abs,delta))<4:continue
        side=1 if delta[0]>0 else -1
        row=stations([a],[a['n']],axis,side)[0]
        row['it']=a
        buckets[axis,side].append(row)
    return list(buckets.values())


def no_thread_tolerance(annotation):
    """仅识别明确螺纹、沉孔的加工规格；不碰配合、位置度或理论正确尺寸。"""
    if annotation['t']!=4 or not annotation['hole'] or annotation['tol'] not in (2,4):
        return False
    rendered=''.join(t[0]for t in annotation['text'])
    return bool(re.search(r'(^|[-× ])(?:M\d|Rc\d|G\d)|<HOLE-(?:SPOT|SINK)>|沉孔',rendered))


def through_text(text,bore_through,tap_through,role='hole'):
    """按本序实际功能区别回转轮廓与普通孔，不按直径大小判断。"""
    if role in ('outside_diameter','turned_profile'):
        # These are single axial-profile dimensions, never combined hole notes.
        # The local pocket depth is checked independently on the generating view.
        check(not tap_through,'回转轮廓不能替代螺纹孔标注')
        match=re.fullmatch(r'((?:Φ|Ø|⌀|<MOD-DIAM>)\d+(?:\.\d+)?)(?:[ \t]*(?:贯穿|通孔))?',text)
        check(match is not None,'不能把复合孔、深度或配合并入轮廓直径')
        return match.group(1)
    check(role=='hole','未知的直径标注用途')
    if not (bore_through or tap_through):return text
    def change(m):
        head=m.group(1)
        isthread=head.startswith(('M','G','Rc'))
        if (tap_through if isthread else bore_through) is not True:return m.group()
        return head+(' 攻通' if isthread else ' 通孔')
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if re.search(r'沉孔|锪|<HOLE-(SINK|SPOT)>|台阶',line):continue
        # Never shorten an unknown fine pitch, taper specification or fit.
        lines[i]=re.sub(r'(?<![A-Za-z])((?:M|G|Rc|Φ|Ø|⌀|<MOD-DIAM>)\d+(?:[./]\d+)?)'
                        r'(?:<HOLE-DEPTH>\d+(?:\.\d+)?)?(?:[ \t]*(?:贯穿|通孔|攻通))?'
                        r'(?![\d./×xX±+\-a-zA-Z]|<HOLE-DEPTH>)',change,line)
    return '\r\n'.join(lines)


def finish_location(g,side,allowed,occupied,spacing=1.1,step=.2):
    """从投影线两端搜索外延点，考虑符号本身的留白和现有文字。"""
    def in_rect(rect,p):
        return rect[0]<=p[0]<=rect[2] and rect[1]<=p[1]<=rect[3]
    def intersects(a,b,margin):
        return not (a[2]+margin<b[0] or b[2]+margin<a[0] or a[3]+margin<b[1] or b[3]+margin<a[1])
    best=None
    check(.01<=step<=5 and spacing>=0,"外延搜索步长或间距无效")
    for j in range(ceil(90/step)):
        d=6.+step*j
        for end,(x,y)in enumerate(offset_branch(g,d)):
            if not in_rect(allowed,(x,y)): continue
            if side=='down': rect=x-6.1,y-10.1,x+3.25,y
            elif side=='up':rect=x-3.25,y,x+6.1,y+10.1
            elif side=='left':rect=x-10.1,y-3.25,x,y+6.1
            elif side=='right':rect=x,y-6.1,x+10.1,y+3.25
            else: raise ValueError('无法确定外侧方向')
            if any(intersects(rect,box,spacing) for box in occupied):continue
            if best is None or d<best[0]:best=d,end,x,y,rect
        if best:break
    return best


def bore_exit(cylinder,entrance,neighbours,faces):
    """只确认有两个相反平面开口、整周直筒、无锪口/交叉孔的简单孔。平底盲孔也要排除。"""
    if len(neighbours)!=2 or any(len(t)!=2 or cylinder not in t or min(t)<0 for t in neighbours):return
    planes=[next((i for i in t if i!=cylinder),-1)for t in neighbours]
    if entrance not in planes or len(set(planes))!=2 or min(planes)<0:return
    other=next(i for i in planes if i!=entrance)
    a,b,c=(faces[i] for i in (entrance,other,cylinder))
    if [r['code'][0]for r in (a,b,c)]!=[4001,4001,4002] or not c['rev']:return
    def normal(f):
        return [x*(-1 if f['rev'] else 1)for x in f['props'][:3]]
    n,m=normal(a),normal(b)
    if sum(x*y for x,y in zip(n,m))>-.99999:return
    j=max(range(3),key=lambda j:abs(n[j]))
    if abs(n[j])<.99999 or abs(c['props'][3+j])<999.99:return
    near,far,tube=(f['code'][2] for f in (a,b,c))
    depth=(near[j]-far[j])*n[j]
    if depth<.01 or abs(tube[j+3]-tube[j]-depth)>.005:return
    if abs(min(near[j],far[j])-tube[j])>.005:return
    diameter=2*c['props'][6]
    if abs(c['code'][1]-pi*diameter*depth)>.02:return
    return dict(length=round(depth,5),exit=other,diameter=diameter)


def tap_chain(note,ann,edges,adj,faces,wizards,connections,approved_depths):
    """由代表孔和同一安装面还原整条共线孔系。底孔和螺纹分别判定，不把局部牙深清掉。"""
    if note['t']!=6 or len(note.get('targets',()))!=1 or not note.get('leader'):return
    count,body=normalize_hole(note['s'])
    m=re.match(r'^(M[0-9]+(?:\.[0-9]+)?)(?=<HOLE-DEPTH>|\s|$)',body)
    if count<2 or not m:return
    tag=m.group(1)
    idx=note['targets'][0]
    if type(idx)!=int or idx not in edges or edges[idx][1]!='c':return
    def info(i):
        g=edges[i]
        if g[1]!='c' or abs(g[5]-360)>.001 or abs(g[4]-edges[idx][4])>.001:return
        pair=adj.get(i,())
        if len(pair)!=2 or min(pair)<0:return
        hole,plane=sorted(pair,key=lambda f:faces[f]['code'][0],reverse=True)
        if faces[hole]['code'][0]!=4002 or faces[plane]['code'][0]!=4001:return
        name=faces[hole]['ft']
        data=wizards.get(name)
        if not data or hole not in data.get('codes',[]) or data.get('FastenerSize')!=tag:return
        if abs(data.get('TapDrillDiameter',0.)-g[4])>.001:return
        return plane,hole,name
    ref=info(idx)
    if not ref:return
    runs=[]
    for axis in (2,3):
        group=[]
        for i,g in edges.items():
            if g[1]!='c' or abs(g[axis]-edges[idx][axis])>.002 or abs(g[6]-edges[idx][6])>.002:continue
            v=info(i)
            if v and v[0]==ref[0]:group.append((i,*v))
        if len(group)==count and len({v[2]for v in group})==count:
            runs.append(sorted(group,key=lambda row:edges[row[0]][5-axis]))
    if len(runs)!=1:return
    ordered=runs[0]
    through=[]
    for i,plane,hole,name in ordered:
        ends=connections(i,hole)
        opening=bore_exit(hole,plane,ends,faces)
        if opening is None or abs(opening['diameter']-edges[i][4])>.001:return
        wi=wizards[name]
        depth=approved_depths.get(name,wi.get('ThreadDepth'))
        if depth is None or depth<=0:return
        through.append(dict(i=i,depth=depth,wall=opening['length'],exit=opening['exit'],
                            tapped=depth>=opening['length']-.00001))
    short=[h for h in through if not h['tapped']]
    all_tapped=not short
    local=False
    if len(short)==1:
        local=any(a['t']==6 and a.get('targets')==[short[0]['i']] and len(a.get('leader',()))==1 and
                  re.sub(r'\s+','',a['s'])==f"此孔牙深{short[0]['depth']:g}，其余攻通" for a in ann)
    if not all_tapped and not local and ('攻通' in body or ('贯穿' in body and '底孔' not in body)):
        raise ValueError('通孔牙深与孔特征不符，须先核实局部牙深')
    # 分开记录真实攻通状态和合并标注能否去除通用牙深。
    return dict(holes=through,remove_depth=(True,all_tapped or local),exception=local)


def plain_finish(a,edges,adj,faces,transform):
    """自动去重只采纳可识别的单一加工平面。分区要求和复合符号由工艺登记处理。"""
    if (a['t']!=7 or a.get('kind')!=1 or len(a.get('targets',()))!=1 or
            len(a.get('text',()))!=1 or len(a.get('leader',()))>1):return
    val=a['text'][0][0].strip()
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',val):return
    i=a['targets'][0]
    if type(i)!=int or i not in edges or edges[i][1]!='l':return
    ids=[f for axis in 'hv' for f in projection_faces({i:edges[i]},adj,faces,transform,axis)]
    if len(ids)!=1:return
    leader=a.get('leader')
    length=sum(dist(seg[t:t+2],seg[t+3:t+5])for seg in leader or [] for t in range(0,len(seg)-3,3))
    g=edges[i];p=a['p'][:2]
    exterior=dist(p,g[2:4])+dist(p,g[4:6])>dist(g[2:4],g[4:6])+.01
    return dict(faces=ids,ra=val,length=round(length,6),outside=not leader or exterior,obstructed=False)


def stock_span(a,indices,edges,adj,faces,transform,raw,extent):
    """两端皆为已确认的铸造平面才可省略。保留最大外形、机加工台宽、带公差或引用的尺寸。"""
    if (a['t']!=4 or a.get('type')not in (2,11,12) or a['tol'] or a['over'] or a['par'] or a['hole']
        or len(indices)!=2 or any(type(i)!=int or i not in edges for i in indices)):return
    if not a.get('text') or not re.fullmatch(r'\d+(?:\.\d+)?',a['text'][0][0]):return
    if (set(adj.get(indices[0],())) & set(adj.get(indices[1],()))) - raw:return
    theta=a['text'][0][-1]
    if min(abs(sin(theta)),abs(cos(theta)))>.0001:return
    ix=0 if abs(sin(theta))<.0001 else 1
    normal=[transform[i*3+ix]for i in range(3)]
    j=max(range(3),key=lambda j:abs(normal[j]))
    if abs(normal[j])<.99999 or a['value']>=extent[j]-.001:return
    found=[]
    for i in indices:
        g=edges[i]
        if g[1]!='l' or abs(g[ix+2]-g[ix+4])>.001:return
        good=[f for f in adj.get(i,())if f>=0 and faces[f]['code'][0]==4001 and
              abs(faces[f]['props'][j])>.99999]
        if len(good)!=1 or good[0]not in raw:return
        found.append(good[0])
    v=abs(faces[found[0]]['code'][2][j]-faces[found[1]]['code'][2][j])
    if abs(v-a['value'])<.001:return found
