"""原生孔尺寸、尺寸偏差字号以及加工面的尺寸归属。输入和位置均为本件工程图毫米。"""
import re
from math import dist
from association_guard import require,confirm
from native_holes import DIA,DEPTH

NUM=r'\d+(?:\.\d+)?'
HOLE=re.compile(r'^(?:(\d+)\s*[-×xX]\s*)?(?:M\d|G\d|R[cp]\d|\d+(?:/\d+)?\s*NPT|(?:<MOD-DIAM>|[ΦØ⌀])\d)|^此孔牙深\d')
from thread_specs import THREAD, normalized, wizard_thread, pipe_field
CIRCLE=re.compile(r'^(?:(\d+)-)?<MOD-DIAM>('+NUM+r')(?:<HOLE-DEPTH>('+NUM+r'))?')


def normalize(s):
    return re.sub(r'\s+','',re.sub(r'[ΦØ⌀]',DIA,s))


def displayed(tokens):
    return normalize(''.join(tokens))


def is_hole(row):
    return row['t']==6 and bool(row.get('targets')) and bool(HOLE.match(row['s'].lstrip()))


def equal_height(text):
    return bool(text) and (len(text)>1 or '±' in text[0][0]) and text[0][4]>0 and all(abs(t[4]-text[0][4])<.005 for t in text)


def tolerance_default(batch):
    """在有尺寸和基准关联之前设好，避免切换字高时 SOLIDWORKS 把基准翻入尺寸内。"""
    ext=batch.m.Extension
    if not ext.GetUserPreferenceToggle(157,0):
        ext.SetUserPreferenceToggle(157,0,True)
        require(ext.GetUserPreferenceToggle(157,0),'偏差字体文档选项未生效')
        batch.record('tolerance_default','-','157',True)


def tolerance_fonts(batch):
    """核实偏差字高跟随主尺寸，保留数值、配合及显示精度。"""
    tolerance_default(batch)
    for k,table in batch.ob.items():
        for name,obj in table.items():
            if obj.GetType!=4:continue
            di=obj.GetSpecificAnnotation
            dm=di.GetDimension2(0)
            t=dm.Tolerance
            if t.Type not in (2,4,8):continue
            def snapshot():
                from size_limits import read_fit
                return (t.Type,t.GetMinValue,t.GetMaxValue,dm.SystemValue,di.GetPrimaryPrecision2,
                        read_fit(t) if t.Type==8 else None,
                        displayed(batch.api['ddtext'](obj)))
            def height():
                return batch.api['anno4'](batch.b,k,obj,True)['text']
            current=height()
            if t.GetFontUseDimension and equal_height(current):continue
            before=snapshot()
            t.SetFont(True,True,1.)
            require(t.GetFontUseDimension and equal_height(height()),f'{k}/{name} 偏差字高不同于主尺寸')
            require(snapshot()==before,f'{k}/{name} 偏差数值、精度或配合变化')
            batch.record('tolerance_font',k,name,current[0][4])


def dimension_targets(data,supports):
    """仅认实际附着边，不把引线经过、相邻或直径碰巧相同的要素当成尺寸对象。"""
    result={}
    for k,rows in data.items():
        for a in rows:
            if a['t']!=4 or a.get('ref') or a.get('over'):continue
            for i in supports.get(k,{}).get(a['n'],[]):
                if type(i)==int:result.setdefault((k,i),set()).add(a['n'])
    return result


def finish_choice(current,faces,candidates,dimensions):
    """先排除歧义或遮挡，再选实际注出尺寸的轮廓。条件相同则保留原标注。"""
    valid=[c for c in candidates if c.get('clear',True) and c['face'] in faces
           and not c.get('corner') and (c['view'],c['edge']) in dimensions
           and (not c.get('dimension') or c['dimension'] in dimensions[c['view'],c['edge']])]
    if not valid:return None
    return min(valid,key=lambda c:(not c.get('outside',True),
               (c['view'],c['edge'])!=current,not c.get('direct',False),c.get('length',0)))


def place_finishes(batch,plans):
    if not plans:return
    from surface_process import capture,plain
    b=batch.b
    info=batch.data()
    supports={k:{a['n']:batch.api['annSupport'](b,k,batch.ob[k][a['n']])
               for a in info[k] if a['t']==4}for k in info}
    dimensions=dimension_targets(info,supports)
    assigned=set()
    for p in plans:
        k,n=p['source']
        valid=[]
        for t in p['sites']:
            x,j=t['view'],t['edge']
            if t['face'] in batch.adj[x][j]:valid.append(t)
        faces=set(p['faces'])
        require(faces and not (faces&assigned),'同一加工面重复申请粗糙度')
        assigned.update(faces)
        current=(k,p['edge'])
        site=finish_choice(current,faces,valid,dimensions)
        require(site is not None,'粗糙度目标缺少直接的加工尺寸或邻面依据')
        x,j=site['view'],site['edge']
        dest=batch.verify_edge(x,j)
        if n not in batch.ob[k]:
            same=[o for o in batch.ob[x].values() if o.GetType==7 and dest in (o.GetAttachedEntities3 or ())
                  and batch.api['ddtext'](o)==[p['ra']] and plain(capture(o.GetSpecificAnnotation))]
            require(len(same)==1,'原粗糙度已变，缺少唯一等效标注')
            confirm(b.V[x],same[0],[dest],bool(same[0].GetLeaderCount))
            continue
        old=batch.ob[k][n]
        require(old.GetType==7 and old.GetSpecificAnnotation.GetSymbolType==1 and
                batch.api['ddtext'](old)==[p['ra']],'粗糙度值或加工符号改变')
        original=capture(old.GetSpecificAnnotation)
        require(plain(original),'复合表面要求须保留完整原生符号')
        source=batch.verify_edge(*current)
        confirm(b.V[k],old,[source])
        require(site['face'] in batch.adj[k][p['edge']],'不能从相邻台阶借用投影')
        if current==(x,j):
            if not old.GetLeaderCount and site.get('point') is None and site.get('xy'):
                step=dict(view=k,name=n,xy=site['xy'])
                if 'angle' in site:step['angle']=site['angle']
                if batch.drag([step]):batch.record('finish_position',k,n,step)
            continue
        args=site.get('point',(None,None))
        new=batch.api['rsym'](b,x,p['faces'],j,*site['xy'],p['ra'],'',*args,
                              **({'ang':site['angle']} if 'angle' in site else {}))
        confirm(b.V[x],new,[dest],args[0] is not None)
        require(batch.api['ddtext'](new)==[p['ra']] and
                capture(new.GetSpecificAnnotation)==original and
                dist([v*1000 for v in new.GetPosition][:2],site['xy'])<.04,'粗糙度位置或数值异常')
        require(batch.api['remove'](b.m,old),'原视图粗糙度移除失败')
        batch.record('finish_by_dimension',k,n,[x,j,new.GetName,site['dimension']])
    batch.read()

def callout_position(row):
    # 注释位置为上边起点，智能尺寸的位置是文字中心所在的尺寸线。
    parts=[t for t in row.get('text',()) if t[0].strip()]
    if not parts:return row['p'][:2]
    from sheet_layout import bounds
    rr=[bounds(t,6,pad=0.)for t in parts]
    return (round((min(r[0]for r in rr)+max(r[2]for r in rr))*.5,3),
            round(max(t[2]for t in parts)+(1.55 if len(row['s'].splitlines())==1 else 0.),3))


def blueprint(k,row,edges,adj,features,settings=None):
    """同一孔口上选择能驱动实际尺寸的边。非孔口、直径不符或多解都不删除原项。"""
    settings=settings or {}
    if not is_hole(row):return
    require(len(row['targets'])==1,f"{k}/{row['n']} 需要先合并同一孔系")
    i=row['targets'][0]
    g=edges.get(i)
    def mouth(t):
        # 交叉槽切断的孔口可能只剩两段短弧，须有对应的圆柱孔特征。
        if not t or t[1]!='c':return False
        if abs(t[5]-360)<.005:return True
        return t[5]>1 and any(abs(w.get('HoleDiameter',0)-t[4])<.0001 and
                    set(w['codes']) & set(adj[t[0]])for w in features.values())
    require(mouth(g),f'{k} 原引线未落在可辨认的孔口')
    s=row['s'].strip()
    match=THREAD.match(s)
    ring=CIRCLE.match(s)
    txt=normalize(s)
    desc=f"{k}/{row['n']}"
    candidate=settings.get('edge',i)
    j=edges.get(candidate)
    require(mouth(j) and dist(j[2:4],g[2:4])<.001,
            desc+' 不能把尺寸移到异轴孔上')
    fts=[w for w in features.values() if set(w['codes']) & set(adj[candidate])]
    d=j[4]
    xy=settings.get('xy',callout_position(row))
    item=dict(src=i,edge=candidate,xy=xy,expected=txt,rows=s.splitlines(),name=row['n'],value=d,view=k)
    if settings.get('nested'):
        require('template' in settings and (any(w['HoleDiameter'] and abs(w['HoleDiameter']-d)<.0001 and
                DIA+f"{d:g}"+DEPTH+f"{w['HoleDepth']:g}" in txt for w in fts) or
                (settings.get('entry') and any(w['feature']==settings['entry'] for w in fts))),desc+' 复合孔钻深或同轴边不符')
        item.update(kind='hole')
    elif ring:
        require(abs(float(ring[2])-d)<.0001,desc+' 孔径和实际孔口不符')
        depths=[w['HoleDepth']for w in fts if abs(w['HoleDiameter']-d)<.0001 and w['HoleDepth']>0]
        if ring[3] and depths:
            require(all(abs(float(ring[3])-depth)<.0001 for depth in depths),desc+' 盲孔深度不符')
        if depths and ring[3] and abs(j[5]-360)<.005:
            item.update(kind='hole',drilled=True,count=ring[1])
        else:item.update(kind='diameter',prefix=((ring[1]+'-') if ring[1]else '')+DIA,
                    suffix=s.splitlines()[0][ring.end(2):],below='\r\n'.join(s.splitlines()[1:]),
                    precision=len(ring[2].partition('.')[2]))
    elif match or s.startswith('此孔牙深'):
        if match:
            spec=normalized(match[2])
            depths=[w for w in fts if w.get('ThreadDepth') and wizard_thread(w)==spec]
            require(bool(depths),desc+' 孔口关联的螺纹制式、螺距、等级或旋向不符')
            if spec.startswith('Rc') or spec.endswith('NPT'):
                fields={w.get('FastenerSize') for w in depths}
                field=pipe_field(spec)
                if fields=={spec}:field='<hw-fstsze>'
                require(len(fields)==1 and field.replace('<hw-fstsze>',next(iter(fields)))==spec,
                        desc+' 管螺纹尺寸变量不一致')
                item['thread_field']=field
            if match[3]:
                require(all(abs(w['ThreadDepth']-float(match[3]))<.0001 for w in depths),
                        desc+' 牙深与钻孔或螺纹特征不对应')
        else:
            local=re.fullmatch(r'此孔牙深('+NUM+r')，其余攻通',s)
            require(local and len(fts)==1 and abs(fts[0]['ThreadDepth']-float(local[1]))<.0001,desc+' 例外牙深缺少螺纹依据')
        item.update(kind='hole')
    else:raise ValueError(desc+' 孔标注无法安全识别')
    if 'template' in settings:
        item.update(template=settings['template'],kind='hole')
    if 'text' in settings:item.update(expected=normalize(settings['text']))
    return item


def make_hole_text(item,di):
    """按孔向导已解析的数量、牙型和深度构造显示字段。分组数量可以小于特征总孔数。"""
    if 'template'in item:return item['template']
    s='\r\n'.join(item['rows'])
    if s.startswith('此孔牙深'):
        return ('','此孔牙深<hw-threaddepth>，其余攻通')
    if item.get('drilled'):
        qty=item.get('count')
        prefix=qty+'-' if qty else ''
        if qty and '<NUM_INST>' in di.GetText(5) and re.match(qty+r'(?![0-9])',di.GetText(1)):
            prefix='<NUM_INST>-'
        top=prefix+DIA+'<hw-diam>'+DEPTH+'<hw-depth>'
        if len(item['rows'])==1:return '',top
        return top,'\r\n'.join(item['rows'][1:])
    m=THREAD.match(s)
    require(m is not None,'螺纹参数格式有误')
    count,spec,depth=m.groups()
    # 数量只在完全一致时随向导联动。一个向导特征跨多处孔系时使用该尺寸链的数量。
    number=''
    if count:
        number=count+'-'
        if any('<NUM_INST>' in (di.GetText(j+4) or '') and
               re.match(r'^'+count+r'(?![0-9])',(di.GetText(j)or'').strip()) for j in (1,3)):
            number='<NUM_INST>-'
    top=number+item.get('thread_field','<hw-threaddesc>')+(DEPTH+'<hw-threaddepth>'if depth else '')
    excess=s[m.end():]
    if '\n' in excess:
        other,bot=excess.split('\n',1)
        top+=other.strip('\r')
        if re.fullmatch(DIA+NUM+DEPTH+NUM,bot):
            bot=DIA+'<hw-tapdrldia>'+DEPTH+'<hw-tapdrldepth>'
        return top,bot
    if '底孔' in excess:
        return top,'底孔'+DIA+'<hw-tapdrldia>贯穿'
    return '',top+excess


def template_record(di,display):
    return dict(fields=[di.GetText(j)or'' for j in (range(5,9) if di.IsHoleCallout else range(1,5))],
                text=displayed(display),precision=di.GetPrimaryPrecision2,
                solid=bool(di.SolidLeader),side=di.ArrowSide)


def native_result(batch,k,a,target,expected,value,hole):
    """必须是实际测得的直径或孔向导尺寸，不能靠覆盖值或附加文字伪造直径。"""
    confirm(batch.b.V[k],a,[target])
    di=a.GetSpecificAnnotation
    dm=di.GetDimension2(0)
    require(a.GetType==4 and di.Type2==6 and bool(di.IsHoleCallout)==hole and
            not di.GetOverride and not a.IsDangling and dm.Tolerance.Type==0 and
            abs(dm.SystemValue*1000-value)<.0001,f'{k}/{a.GetName} 不是对应的原生孔径尺寸')
    actual=displayed(batch.api['ddtext'](a))
    require(actual==expected,f'{k}/{a.GetName} 生成的孔信息与工艺不符 {actual} / {expected}')
    if hole:
        fields=''.join(di.GetText(i)or'' for i in range(5,9))
        require('<hw-' in fields.lower(),f'{k}/{a.GetName} 未关联孔向导变量')
    else:
        require(DIA+f'{value:g}' in actual,f'{k}/{a.GetName} 实际孔径未显示')
    return di


def build(batch,item):
    b=batch.b
    api=batch.api
    k=item['view']
    n=item['name']
    x,y=item['xy']
    j=item['edge']
    edge=batch.verify_edge(k,j)
    hole=item['kind']=='hole'
    if n is not None:
        old=batch.ob[k][n]
        confirm(b.V[k],old,[batch.verify_edge(k,item['src'])],True)
    else:
        source=b.G[k][item['src']];chosen=b.G[k][j]
        require(source[1]==chosen[1]=='c' and dist(source[2:4],chosen[2:4])<.001 and
                abs(chosen[4]-item['value'])<.0001 and item.get('members') and item['src'] in item['members'],
                f'{k}/{j} 未核实同轴孔口或加工组')
    nominal=item['value']
    quantity=api['dn'](b,k,[j],x,y,'hole' if hole else 'd',nominal if hole else None,
                        prec=None if hole else item['precision'])
    require(quantity is not None,f'{k}/{n} 智能尺寸创建失败')
    a=b.ob[k][b.hist[-1][2]]
    di=a.GetSpecificAnnotation
    require(bool(di.IsHoleCallout)==hole and a.GetType==4,f'{k}/{n} 尺寸类型不符')
    if not hole:
        if di.Type2==5:di.Diametric=True
        di.SetText(1,item['prefix'])
        di.SetText(2,item['suffix'])
        if item['below']:
            di.SetText(4,item['below'])
    else:
        above,line=make_hole_text(item,di)
        di.SetText(3,above)
        di.SetText(1,line)
    di.SolidLeader=False
    di.SetSecondArrow(False,False)
    di.CenterText=False
    api['move'](a,x,y)
    if not hole and item['below'] and displayed(api['ddtext'](a))!=item['expected']:
        # 某些文档样式的附行随尺寸方向互换。根据实测的上下行次序决定字段。
        di.SetText(4,'')
        di.SetText(3,item['below'])
    native_result(batch,k,a,edge,item['expected'],nominal,hole)
    require(dist([v*1000 for v in a.GetPosition][:2],(x,y))<.04,f'{k}/{n} 位置发生偏移')
    return a


def convert(batch,wizards,options=None):
    """先处理同组、终止条件、油孔和分布圆，再将剩余孔注一次转成带测量值的尺寸。"""
    options=options or {}
    data=batch.data()
    work=[]
    for k,aa in data.items():
        for row in aa:
            if not is_hole(row):continue
            i=row['targets'][0]
            plan=blueprint(k,row,batch.b.G[k],batch.adj[k],wizards or {},options.get((k,i)))
            work.append(plan)
    if not work:return
    pending=[]
    existing={(k,n)for k,table in batch.ob.items()for n in table}
    try:
        for plan in work:
            a=build(batch,plan)
            pending.append((plan,a))
        for p,a in pending:
            k=p['view']
            native_result(batch,k,a,batch.b.E[k][p['edge']],p['expected'],p['value'],p['kind']=='hole')
    except Exception:
        # 仅撤销在本次转换中新建的半成品尺寸，尚未删除任何原孔注。
        added=[a for k in batch.b.E for a in batch.b.V[k].GetAnnotations or ()
               if a.GetType==4 and (k,a.GetName)not in existing]
        for a in added:
            require(batch.api['remove'](batch.m,a),'未通过的孔尺寸无法撤销，请放弃本副本')
        batch.read()
        raise
    for p,a in pending:
        k=p['view'];n=p['name']
        require(batch.api['remove'](batch.m,batch.ob[k][n]),f'{k}/{n} 旧孔注删除失败')
        batch.record('native_hole_dimension',k,n,[p['src'],p['edge'],a.GetName,p['expected']])
    batch.read()
    require(not any(is_hole(a)for aa in batch.data().values()for a in aa),'存在未处理的孔注释')

def restore_diameter(b,api,k,want,target):
    """错误关联只允许在同图的有据副本修正，实测值与完整字段都须和已确认记录一致。"""
    p=want['diameter']
    x,y=want['pos']
    mode='hole' if want['hole'] else 'd'
    precision=p['precision']
    idx=api['dn'](b,k,[target],x,y,mode,want['value']*1000,
                  prec=precision if precision>=0 else None)
    require(idx is not None,'原生直径无法重建')
    a=b.ob[k][b.hist[-1][2]]
    di=a.GetSpecificAnnotation
    require(di.Type2==6 and bool(di.IsHoleCallout)==want['hole'],'孔径类型改变')
    prev=template_record(di,api['ddtext'](a))
    for i in (3,1,2,4):
        value=p['fields'][i-1]
        if prev['fields'][i-1]!=value:di.SetText(i,value)
    di.SolidLeader=p['solid']
    di.ArrowSide=p['side']
    if not p['solid']:di.SetSecondArrow(False,False)
    di.CenterText=False
    api['move'](a,x,y)
    confirm(b.V[k],a,[target])
    require(template_record(di,api['ddtext'](a))==p,'孔数、深度或分布直径未正确还原')
    return a

def align_dimensions(batch,zones,details=None):
    """按已生成的原生尺寸实测文字尺寸、折点和箭头找留白。位置以本件的图框与分区为界。"""
    if not zones:return
    from sheet_layout import Layout
    b=batch.b
    data=batch.data()
    scales={k:b.V[k].ScaleDecimal for k in b.G}
    scene=Layout(data,b.G,scales,details=details)
    for (k,n),area in zones.items():
        obj=batch.ob[k][n]
        require(obj.GetType==4 and obj.GetSpecificAnnotation.Type2==6,'孔径整理只接受原生直径尺寸')
        di=obj.GetSpecificAnnotation
        require(not di.GetOverride and di.GetDimension2(0).Tolerance.Type==0,'不移动带配合或覆盖值的直径')
        references=batch.api['annSupport'](b,k,obj)
        require(len(references)==1 and type(references[0])==int,'必须有单一的实际孔口')
        i=references[0]
        g=b.G[k][i]
        edge=batch.verify_edge(k,i)
        require(g[1]=='c' and abs(g[5]-360)<.001,'非整圆需另行核对可见弧段')
        row=next(a for a in data[k] if a['n']==n)
        point=scene.choose_diameter(k,row,g[2:4],scales[k]*g[4]/2,area)
        if point is None or dist(point,row['p'][:2])<.01:continue
        original=template_record(di,batch.api['ddtext'](obj))
        value=di.GetDimension2(0).SystemValue
        batch.drag([dict(view=k,name=n,xy=point)])
        confirm(b.V[k],obj,[edge])
        require(template_record(di,batch.api['ddtext'](obj))==original and
                abs(di.GetDimension2(0).SystemValue-value)<1e-9 and
                dist([p*1000 for p in obj.GetPosition][:2],point)<.03,'孔径移动后发生变化')
        after=batch.api['anno4'](b,k,obj,True)
        after['type']=6
        row.update(after)
        scene=Layout(data,b.G,scales,details=details)
        batch.record('diameter_layout',k,n,point)
