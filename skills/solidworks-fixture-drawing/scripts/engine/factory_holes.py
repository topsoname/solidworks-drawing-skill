"""夹具孔由实体、孔向导和当前配置共同决定。输入不需要同图号的旧工程图。"""
from math import dist, sqrt, isclose
from collections import defaultdict, Counter
import re
import fixture_sheet as fs
from fixture_sheet import require

def scan_fixture(part,call,vector,*,geometry=None):
    """Collect one active configuration. geometry may be the live scan from this same open part."""
    from turret_scan import scan_model
    scan=geometry if geometry is not None else scan_model(part,call,vector)
    def current():
        require(scan.config==part.ConfigurationManager.ActiveConfiguration.Name and
                scan.path==call(part.GetPathName),'模型或配置已切换，重新采集当前工序')
    current()
    owners={v['ft'] for v in entries(scan.faces) if v.get('ft') and v['code'][0]==4002 and v.get('rev')}
    parents={};dims=[];fits=[]
    f=call(part.FirstFeature)
    while f is not None:
        name=call(f.Name)
        if name in owners:
            if call(f.GetTypeName2) in ('CirPattern','LPattern'):
                parents[name]=[call(o.Name) for o in call(f.GetParents) or ()]
            item=call(f.GetFirstDisplayDimension)
            while item is not None:
                d=item.GetDimension2(0)
                if d is not None:
                    tol=d.Tolerance;code=tol.Type
                    if code in (2,7,8,9) and item.Type2!=3:
                        row=[name,call(d.FullName),round(d.SystemValue*1000,6),code,
                             round(call(tol.GetMinValue)*1000,6),round(call(tol.GetMaxValue)*1000,6)]
                        dims.append(row)
                        if code!=2:
                            fits.append(row+[call(tol.GetHoleFitValue),call(tol.GetShaftFitValue)])
                        elif item.Type2==6:
                            fits.append(row+['',''])
                item=f.GetNextDisplayDimension(item)
        f=call(f.GetNextFeature)
    current()
    scan.pattern_parents=parents;scan.native_fits=fits;scan.feature_limits=dims
    return scan

def entries(value):
    return value.values() if isinstance(value,dict) else value

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def delta(a,b):return [x-y for x,y in zip(a,b)]
def unit(x):
    n=sqrt(dot(x,x))
    require(n>1.e-8,'轴向缺失')
    return [i/n for i in x]

def ensure_end(h,w,ff):
    """For interrupted cylinders verify true planar mouths or the coaxial base of a drill tip.
    A drill point breaking out through a thin wall does not extend the full-diameter bore.
    """
    j=h['face'];p=ff[j]['props'];axis=unit(h['axis']);p0=h.get('origin') or h.get('entry');rs=[]
    for rim in ff[j].get('cross_rims',()):
        normal=ff[rim['plane']]['props'][:3]
        offset=delta(rim['center'],p0)
        t=dot(offset,axis);sign=dot(normal,axis)
        if abs(abs(sign)-1)>.00002 or dist(offset,[t*x for x in axis])>.002 or abs(rim['diameter']-p[6]*2)>.002:continue
        rs.append((t,sign,rim['plane'],rim['center']))
    if h.get('entry_face') is None:
        starts=[z for z in rs if z[1]<0 and abs(z[0])<.002]
        require(len(starts)==1,'交叉孔入口不唯一')
        _,_,h['entry_face'],h['entry']=starts[0]
        h['center']=h['entry']
        tails=[z for z in rs if z[1]>0 and z[0]>.001]
        if tails:
            require(len(tails)==1,'存在多个贯通出口')
            h.update(exit_face=tails[0][2],bore_through=True,bore_depth=None)
            return '相交圆柱保留了两个同轴等径外孔口'
    if h.get('bore_through') is not None:
        require(not h.get('issues'),'其他工序或孔层尚有疑义')
        return ''
    require(w and h.get('entry') is not None,'孔向导或实际孔口缺失')
    tips=[ff[i] for i in h.get('physical_faces',[]) if ff[i]['code'][0]==4003 and ff[i]['ft']==ff[j]['ft']]
    require(len(tips)==1,'未找到唯一同轴钻尖')
    tip=tips[0]['props'];d=delta(tip[:3],h['entry']);depth=dot(d,axis)
    target=w.get('TapDrillDepth') or w.get('HoleDepth')
    require(target and depth>.01 and abs(depth-target)<.004 and abs(tip[6]-p[6])<.002 and
            dist(d,[x*depth for x in axis])<.003 and abs(dot(unit(tip[3:6]),axis))>.99999,
            '入口到钻尖根部的实测深度与孔向导不一致')
    h.update(bore_through=False,bore_depth=round(depth,3))
    return '按孔口到同轴钻尖根部量取全径深度'

def infer(scan):
    """Return one operation per surviving full circle. Keep both sheet sides for a symmetric opening."""
    from turret_physical_bores import build_holes
    raw=scan if isinstance(scan,dict)else vars(scan)
    ff={f['j']:f for f in entries(raw['faces'])}
    wizards=list(entries(raw['wizards']))
    owner={i:w for w in wizards for i in w.get('codes',()) if i in ff and ff[i]['ft']==w['feature']}
    model=build_holes(raw)
    holes=[];issues=[];steps=Counter();used=set()
    def doubt(j,why):
        issues.append(dict(code='layer',faces=[j],problem=str(why),feature=ff[j]['ft']))
    def add(h,source):
        j=h['face'];w=owner.get(j,{})
        why=ensure_end(h,w,ff)
        if why:steps[why]+=1
        through=h['bore_through'];cb=h.get('counterbore') or {}
        require(through is not None and (through or (h.get('bore_depth')or 0)>0),'实体底孔终止条件不明')
        if through and w and w.get('EndCondition')==0:steps['定深钻孔的全径段已穿透实际板厚']+=1
        if cb:kind='cb' if through else 'blind_cb'
        else:kind='diameter' if through else 'blind'
        thread=None;thread_depth=None
        if w.get('ThreadDiameter',0)>0:
            thread=w.get('FastenerSize')
            require(thread and re.fullmatch(r'M\d+(?:\.\d+)?(?:[xX×]\d+(?:\.\d+)?)?',thread) and not cb,'非普通公制螺纹或复合螺纹结构')
            require(w['ThreadDiameter']>h['diameter']>0,'螺纹底径与大径矛盾')
            if w.get('ThreadEndCondition')==1 and through:kind='mt'
            else:
                thread_depth=h.get('thread_depth') or w.get('ThreadDepth')
                require(thread_depth and thread_depth>0 and w.get('ThreadEndCondition')==0,'螺纹终止条件不明')
                require(through or thread_depth<=h['bore_depth']+.002,'螺纹深度超过全径深度')
                kind='partial' if through else 'tap'
            if source=='profile':steps['贯穿螺纹按原生向导与成品两端孔口确认']+=1
        elif h['kind']=='thread' or (not through and source=='profile'):
            raise ValueError('缺少工艺来源，不能作为普通光孔')
        if kind in ('tap','blind','partial','cb','blind_cb'):require(bool(w),'深度无原生孔向导来源')
        if w:
            depth=w.get('TapDrillDepth') or w.get('HoleDepth') or w.get('ThruHoleDepth')
            if not through:require(depth and abs(h['bore_depth']-depth)<.004,'底孔深度与向导不符，禁止直接引用')
            if cb:require(abs(cb['diameter']-w['CounterBoreDiameter'])<.003 and abs(cb['depth']-w['CounterBoreDepth'])<.003,'沉孔与实体不一致')
        physical=sorted(j0 for j0 in h.get('physical_faces',[j]) if ff[j0]['code'][0]==4002)
        require(not used.intersection(physical) and physical,'实体孔重复')
        used.update(physical)
        holes.append(dict(id=j,faces=physical,feature=ff[j]['ft'],wizard=bool(w),kind=kind,source=source,
                 d=h['diameter'],pilot=h.get('bore_depth') if not through else None,through=through,
                 thread=thread,thread_depth=thread_depth,cb=cb.get('diameter'),cb_depth=cb.get('depth'),
                 entry=h['entry_face'],exit=h.get('exit_face'),mouth=h.get('mouth_diameter') or h['diameter'],
                 depth_axis=h.get('axis'),xyz=h['entry']))
    for old in model['holes']:
        try:add(dict(old),'wizard')
        except ValueError as e:doubt(old['face'],e)
    from factory_pattern import repeated_counterbores
    repeated=repeated_counterbores(raw,ff,holes,used)
    if repeated:
        holes.extend(repeated)
        steps['实测复核通过的阵列沉孔副本']+=len(repeated)
    for h in model['solid_profiles']:
        j=h['faces'][0]
        if j in used:continue
        try:
            require(len(h['faces'])==1 and h['kind']=='through' and h['through'],'非向导复合结构须按截面确认')
            a,b=h['entry'],h['other']
            require(abs(a['diameter']-b['diameter'])<.002 and a['plane']!=b['plane'],'通径不一致')
            add(dict(face=j,kind='plain',entry=a['center'],entry_face=a['plane'],exit_face=b['plane'],
                     diameter=a['diameter'],bore_depth=None,bore_through=True,axis=unit(delta(b['center'],a['center']))),'profile')
        except ValueError as e:doubt(j,e)
    from factory_pattern import paired_plain_holes
    copied=paired_plain_holes(raw,ff,holes)
    if copied:steps['复核父特征与实体两端的阵列光孔']+=copied
    blocked={j for e in issues for j in e['faces']}
    for seg in model['segments']:
        j=seg['face']
        if j in used or j in blocked or seg['role'] in ('external','fillet'):continue
        if ff[j]['rev']:doubt(j,'尚未覆盖的内圆柱，应核实开槽、孔或局部结构')
    steps['当前加工配置无实体的向导特征']=sum(1 for w in wizards if not w.get('codes'))
    return dict(config=raw.get('config'),operations=holes,issues=issues,auto=dict(steps))

def point_exits(ff,raw,scene,ops):
    """Find the true rear rim of a truncated drill cone. Never count this rim as an additional hole."""
    from math import tan
    by_cone={}
    for h in ops:
        if not h['pilot']:continue
        for pair in raw.get('bores',{}).get(str(h['id']),raw.get('bores',{}).get(h['id'],[])):
            for face in pair:
                if face in ff and ff[face]['code'][0]==4003 and ff[face]['ft']==h['feature']:
                    by_cone[face]=h
    verified={}
    for k,edge_set in scene['A'].items():
        for label,adj in edge_set.items():
            cone=next((i for i in adj if i in by_cone),None)
            if cone is None:continue
            plane=next((i for i in adj if i in ff and ff[i]['code'][0]==4001),None)
            if plane is None:continue
            h=by_cone[cone];r=scene['G'].get(k,{}).get(label)
            if not r or r[1]!='c' or r[5]<359.999 or 'projected' in r:continue
            if dot(ff[plane]['props'][:3],h['depth_axis'])<.99999:continue
            v=delta(r[9],h['xyz']);wall=dot(v,h['depth_axis'])
            if wall<=h['pilot'] or dist(v,[z*wall for z in h['depth_axis']])>.003:continue
            a=ff[cone]['props'][7]/1000
            predicted=h['d']-2*(wall-h['pilot'])*tan(a)
            if not (.001<r[4]<h['d']-.002 and abs(predicted-r[4])<.012):continue
            verified[h['id']]=dict(id=h['id'],view=k,back=int(label),cone=cone,plane=plane,wall=round(wall,3),
                                   full=h['d'],depth=h['pilot'],exit=round(r[4],4),angle=round(a*360/3.141592653589793,2))
    return list(verified.values())

def center_datum(scene,view,ff,located):
    """A round plate datum must be a through bore and share a face and axis with the true outside."""
    edges=scene['G'][view];adj=scene['A'][view]
    circles={int(j):e for j,e in edges.items() if e[1]=='c' and abs(e[5]-360.)<.001 and 'projected' not in e}
    def neighbours(j):return adj.get(str(j),adj.get(j,()))
    outside=[j for j in circles if any(t in ff and ff[t]['code'][0]==4002 and not ff[t]['rev'] for t in neighbours(j))]
    matches=[]
    for h in located:
        if not (h['view']==view and h['table'] and h['through'] and h['kind'] in ('diameter','sleeve')
                and h['entry']!=h['exit'] and h['exit'] is not None and not h['thread'] and not h['cb']):continue
        e=circles.get(h['rim'])
        if e and any(h['plane'] in neighbours(j) and circles[j][4]>e[4]+.002 and
                     dist(circles[j][9],e[9])<.002 and dist(circles[j][2:4],e[2:4])<.002 for j in outside):
            matches.append(h)
    require(len(matches)==1,'未找到唯一的同面同轴贯通中心孔，需核实孔表原点')
    h=matches[0]
    h.update(table=False,kind='sleeve',datum=True,unclassified=False)
    return dict(rim=h['rim'],view=view,center=circles[h['rim']][2:4],diameter=h['d'])

def visible(scan,scene,*,table=None,preferred=(),roles=None,excluded=(),table_origin='LL'):
    """Match physically created holes to true perpendicular views using adjacency, not the order of edges.
    A through-hole shown on two sides is owned by one view. Never combine opposite machining faces.
    """
    raw=scan if isinstance(scan,dict)else vars(scan);ff={f['j']:f for f in entries(raw['faces'])}
    result=infer(raw);ops=result['operations'];index={f:h for h in ops for f in h['faces']}
    candidates=defaultdict(list);votes=defaultdict(set)
    face_role=roles or {}
    for k,edges in scene['G'].items():
        if k in excluded or k=='I':continue
        v=scene['ex'][k]['mat'][2:9:3]
        for key,rim in edges.items():
            if rim[1]!='c' or abs(rim[5]-360)>.001 or 'projected' in rim:continue
            adj=scene['A'][k].get(key,())
            hits=[i for i in adj if i in index]
            if len(hits)!=1:continue
            h=index[hits[0]];j=h['id'];side=next((i for i in adj if i!=hits[0]),None)
            if abs(dot(v,h['depth_axis']))<.99999:continue
            front=side in (h['entry'],h['exit']) and side is not None and dot(ff[side]['props'][:3],v)>.99999
            opposite=dot(h['depth_axis'],v)>.99999
            hidden=(not h['through'] and opposite and side in ff and ff[side]['code'][0]==4003
                    and ff[side]['ft']==h['feature'] and not h['cb'])
            if not front and not hidden:continue
            p=delta(rim[9],h['xyz']);z=dot(p,h['depth_axis'])
            if dist(p,[x*z for x in h['depth_axis']])>.005:continue
            if hidden and abs(z-h['pilot'])>.004:continue
            if front and side==h['entry'] and (abs(z)>.005 or abs(rim[4]-h['mouth'])>.003):continue
            if front and side==h['exit'] and (z<=.002 or abs(rim[4]-h['d'])>.003):continue
            ref=h['entry'] if hidden else side
            reverse=bool(hidden or (h['cb'] and side!=h['entry']) or (h['kind']=='partial'and opposite))
            if reverse and h['kind']=='partial':continue
            candidates[j].append(dict(view=k,rim=int(key),plane=ref,reverse=reverse,back=hidden,table=k==table))
            votes[k,ref].add(j)
    completed=[];counts=Counter()
    for h in ops:
        j=h['id']
        def order(c):
            k,f=c['view'],c['plane']
            return (not c['table'],c['back'],c['reverse'],-len(votes[k,f]),preferred.index(k) if k in preferred else len(preferred))
        possible=sorted(candidates[j],key=order)
        if not possible or len(possible)>1 and order(possible[0])==order(possible[1]):
            result['issues'].append(dict(code='projection',faces=h['faces'],feature=h['feature'],
                  problem='没有可唯一识别的孔口投影',choices=possible))
            continue
        target=possible[0]
        final=dict(h,**target)
        if len(possible)>1:counts['同一孔两面可见，仅保留一个标注面']+=1
        if target['reverse']:counts['识别到反向入口或反面沉孔']+=1
        role=face_role.get(str(j),face_role.get(j))
        if role=='contour' and h['kind']=='diameter':final['kind']='sleeve'
        if h['source']=='profile' and not h['wizard'] and not target['table'] and not role:
            # No global size threshold. A structural cut and a drilled hole can have identical diameters.
            final['unclassified']=True
        completed.append(final)
    require(table_origin in ('LL','center'),'未核实孔表基准')
    if table_origin=='center':
        require(table in scene['G'],'圆形底板缺少孔表视图')
        result['datum']=center_datum(scene,table,ff,completed)
    packs=defaultdict(list)
    for q in completed:
        owner=(q['view'],q['plane'],q['table'],q['reverse'],q['kind'],q['thread'],q['thread_depth'],
               q['d'],q['pilot'],q['cb'],q['cb_depth'],q['wizard'],bool(q.get('unclassified')))
        # Distinct features without a confirmed common operation remain separate, even if the holes look alike.
        purpose=face_role.get('process',{}).get(str(q['id']),q['feature'] if q['wizard'] else 'cut:'+str(q['source']))
        packs[owner,purpose].append(q)
    groups=[]
    for hs in packs.values():
        h=hs[0];rims=sorted(q['rim']for q in hs)
        pack={f:h[f]for f in ('view','plane','kind','table','reverse','thread','thread_depth','d','pilot','cb','cb_depth','wizard')}
        pack.update(ids=sorted(q['id']for q in hs),rims=rims,count=len(hs))
        if h.get('unclassified'):
            result['issues'].append(dict(code='purpose',view=h['view'],faces=pack['ids'],rims=rims,
                problem='非向导切除的贯通结构，确认轮廓开口还是普通钻孔',choices=['contour','drill']))
        groups.append(pack)
    tips=point_exits(ff,raw,scene,ops)
    if tips:counts['背面仅钻尖露出，保留全径段深度且不增加孔数']=len(tips)
    result.update(located=completed,groups=groups,point_exits=tips)
    result['auto'].update(counts)
    return attach_model_fits(result,raw.get('native_fits',()))

def specification(g):
    """SOLIDWORKS owns all numerals displayed by the dimension and its linked hole variables."""
    if g['table']:return None
    kind=g['kind'];n=g['count'];reverse=g['reverse']
    q=fs.hole_text(kind,n,wizard=g['wizard'],reverse=reverse)
    if g.get('fit') and kind in ('diameter','sleeve'):
        bounds=g['fit']
        q.update(limits=(bounds['low'],bounds['high']))
        if bounds['code']:q['fit']=bounds['code']
        else:q['tol']=2
    if reverse and kind not in ('cb','blind_cb'):
        require('schema'in q,'反向投影只能标注已明确的进刀侧')
        a,b=q['schema']
        q['schema']=('反面 '+a,b) if a else (a,'反面 '+b)
    return q

def emit(draft,pack,*,allow=None):
    """The row/column, leader and tolerance choices are separate from measured size and count.
    Return an idempotent native writer for a new draft. Existing items are audited, never duplicated.
    """
    by_rim={(g['view'],i):g for g in pack['groups'] for i in g['rims']}
    blocked={j for issue in pack['issues']for j in issue.get('faces',())}
    def write(view,rim,x,y):
        g=by_rim[view,rim]
        require(not g['table'] and not blocked.intersection(g['ids']),'孔表已覆盖或工艺未确定')
        existing=[p for p in draft.done if p['k']==view and p['kind'] in ('hole','d') and p['ref'][0] in g['rims']]
        require(len(existing)<=1,'同孔系重复标注')
        if existing:return existing[0]
        if allow is not None:require(allow(g),'当前对象不可写')
        spec=specification(g)
        kind='d' if g['kind'] in ('diameter','sleeve') else 'hole'
        value=draft.key(view,rim)[4]
        an=draft.push(view,kind,[rim],x,y,value,**spec)
        if an is not None and g.get('fit') and g['kind']=='blind':
            di=an.GetSpecificAnnotation
            for cv in di.GetHoleCalloutVariables or ():
                if cv.VariableName=='hw-diam':
                    cv.UseTextScale=True;cv.TextScale=1.
                    cv.FitUseTextScale=True;cv.FitTextScale=1.
        require(draft.done and draft.done[-1]['k']==view and draft.done[-1]['ref']==[rim],'原生孔尺寸未写入')
        return draft.done[-1]
    return write

def normalized(text):
    return re.sub(r'\s+','',text).replace('完全贯穿','通孔').replace('贯穿','通孔').replace('Φ','<MOD-DIAM>').replace('Ø','<MOD-DIAM>')

def measure(text):
    return [float(t)for t in re.findall(r'\d+(?:\.\d+)?',text)]

def attach_model_fits(result,dimensions):
    """Use only feature-owned bounds. Same-size clearances can have a different process."""
    features=defaultdict(set)
    for row in dimensions:
        if len(row)<6 or row[3] not in (2,7,8,9):continue
        name,ident,nominal,code,low,high=row[:6]
        fit=row[6] if len(row)>6 else ''
        if code!=2 and not fit:continue
        if code!=2 and len(row)>7 and row[7]:continue
        if not fit and not (low or high):continue
        features[name].add((float(nominal),str(fit),float(low),float(high)))
    byid={p['id']:p['feature'] for p in result['located']}
    for g in result['groups']:
        if g.get('thread'):continue
        same=[{f for f in features[byid[j]] if abs(f[0]-g['d'])<.0001}for j in g['ids']]
        if not any(same):continue
        if len(same[0])!=1 or any(s!=same[0] for s in same):
            result['issues'].append(dict(code='fit',view=g['view'],faces=g['ids'],rims=g['rims'],
                         problem='同组孔配合依据不唯一，按实际加工特征拆分'))
        else:
            d,code,lo,hi=next(iter(same[0]))
            g['fit']=dict(code=code,low=lo,high=hi)
    return result

def fit_suffix(g,s):
    """Consume exactly the displayed fit. Never delete unrelated numerals from a callout."""
    fit=g['fit']
    require(fit['low']<=fit['high'],'模型孔公差上下限')
    def number(v):
        if not v:return '0'
        return format(v,'+.9f').rstrip('0').rstrip('.')
    upper=number(fit['high']);lower=number(fit['low'])
    head=re.match(r'^<MOD-DIAM>(\d+(?:\.\d+)?)',s)
    require(head and abs(float(head[1])-g['d'])<.0001,'配合孔直径')
    tail=s[head.end():]
    if tail.startswith('<STACK'):
        rows=['','']
        while tail.startswith('<STACK'):
            found=re.match(r'<STACK[^>]*>([^<]*)<OVER>([^<]*)</STACK>',tail)
            require(found,'孔表上下偏差格式')
            rows[0]+=found[1];rows[1]+=found[2]
            tail=tail[found.end():]
        require(rows==[fit['code']+upper,lower],'孔表配合代号或上下偏差不符')
    else:
        expected=fit['code']+upper+lower
        require(tail.startswith(expected),'孔配合代号或偏差不符')
        tail=tail[len(expected):]
    require(not re.match(r'^[+\-0-9.]',tail),'配合偏差出现多余数值')
    return head[0]+tail

def content(g,text):
    """Read exact fields in order. Do not accept a substring of another number, e.g. 32 in 3222."""
    s=normalized(text);table=g['table'];n=g['count'];k=g['kind']
    if table:
        if g.get('cb'):
            from factory_table_size import validate_size
            validate_size(text,rear=g['reverse'])
            s=s.replace('背面','')
        if not g.get('fit'):s=re.sub(r'<STACK[^>]*>.*?</STACK>','',s,flags=re.I)
        s=re.sub(r'-\d+[Hh](?![A-Za-z])','',s)
    else:
        require(('反面'in s)==g['reverse'],'进刀面方向不符')
        s=s.replace('反面','')
        count=re.match(r'^(\d+)[×xX-]',s)
        require((int(count[1]) if count else 1)==n,'孔组数量不符')
        if count:s=s[count.end():]
    if g.get('fit'):s=fit_suffix(g,s)
    marker='<HOLE-DEPTH>'
    target=[]
    if g['thread']:
        require(s.startswith(g['thread']) and not re.match(r'^\d',s[len(g['thread']):]),'螺纹规格不符')
        s=s[len(g['thread']):]
        if g['thread_depth']:target.append(g['thread_depth'])
        if k!='mt' or '<MOD-DIAM>'in s:target.append(g['d'])
    else:
        require(s.startswith('<MOD-DIAM>'),'缺少直径符号')
        target.append(g['d'])
    if g['pilot']:target.append(g['pilot'])
    if g['cb']:target.extend([g['cb'],g['cb_depth']])
    require(('通孔'in s)==(k in ('mt','diameter','cb','partial')),'通孔或大圆轮廓表达不符')
    require(s.count(marker)==sum(t is not None for t in (g['thread_depth'],g['pilot'],g['cb_depth'])),'加工层深度不全或多标')
    require(('<HOLE-SPOT>'in s)==bool(g['cb']),'沉孔标识不符')
    actual=measure(s)
    require(len(actual)==len(target) and all(abs(a-b)<.002 for a,b in zip(actual,target)),'孔径、牙深、钻深或沉孔深错误')
    return True

def audit(pack,plan,table=None):
    rows={(k,r['n']):r for k,recs in plan['rows'].items() for r in recs}
    owners={};done=set();checks=[];issues=list(pack['issues'])
    for g in pack['groups']:
        k=g['view'];keys={(k,j)for j in g['rims']}
        try:
            if g['table']:
                require(table and table.get('by') and table.get('content'),'缺少原生孔位表')
                mapped={t[0]:t[-1]for t in table['content'][1:]}
                require(len(mapped)==len(table['content'])-1,'孔表标签重复')
                anchors=table.get('anchors',{})
                for tag,r in table['by'].items():
                    if (k,r)in keys:
                        require((k,r) not in done and tag in mapped,'孔表重复或标签缺失')
                        primary=anchors.get(tag,tag)
                        require(primary in mapped and table['by'][primary] in g['rims'],'合并单元格跨越不同加工组')
                        content(g,mapped[primary]);done.add((k,r))
                require(keys<=done,'表内漏孔')
                name='table'
            else:
                matches=[e for e in plan['done'] if e['kind']in('d','hole')and e['k']==k and e['ref'][0] in g['rims']]
                require(len(matches)==1,'同组孔应只标一处，实际 '+str(len(matches)))
                mark=matches[0];name=mark['n'];r=rows[k,name]
                require(not r.get('over') and not r.get('ref') and r['t']==4,'孔标注失效或数值被覆盖')
                require(bool(r['hole'])==(g['kind']not in ('diameter','sleeve')),'孔应使用对应的原生智能尺寸或孔标注')
                content(g,''.join(t[0]for t in r['text']))
                done.update(keys)
            owners.update({q:g for q in keys})
            checks.append([k,name,len(keys)])
        except (ValueError,KeyError) as err:
            issues.append(dict(code='callout',view=k,faces=g['ids'],rims=g['rims'],problem=str(err),expected=specification(g)))
    for e in plan['done']:
        if e['kind'] not in ('d','hole'):continue
        key=e['k'],e['ref'][0]
        g=owners.get(key)
        if (g and g['table']) or (e['kind']=='hole' and not g and not any(key[0]==a.get('view') and key[1] in a.get('rims',()) for a in issues)):
            issues.append(dict(code='extra',view=e['k'],rims=[key[1]],problem='孔表重复引出或无对应工序'))
    return dict(verified=len(done),groups=checks,issues=issues)
