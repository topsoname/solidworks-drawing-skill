"""按目标视图、模型几何和标注意图批量修正 SW2021 工程图副本。
读写在同一调度会话中执行，失败时由调用方丢弃未通过的副本。"""
import json
from collections import Counter, defaultdict
from math import cos, dist
from pathlib import Path

from association_guard import AssociationError, require, confirm, shape, nearest


def mm(p):
    return [round(t*1000, 5) for t in p]


def edge_key(g):
    # 不使用投影边在枚举中的序号。投影深度可区分同位孔的上下孔口。
    def pt(p):
        return tuple(round(x, 4) for x in p)
    if g[1] == 'l':
        return ('l', *sorted([pt(g[8]), pt(g[9])]))
    return ('c', pt(g[9]), round(g[4], 4), round(g[5], 3),
            *(sorted([pt(g[7]), pt(g[8])]) if g[5] < 359.999 else ()))


def key(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('-0.0,','0.0,').replace('-0.0]','0.0]')


def arc_order(want,actual):
    """按真实引用配对弧端模式，再按 SW 本次附着次序返回。"""
    before,after=want['targets'],actual['targets']
    require(Counter(map(key,before))==Counter(map(key,after)),'量取对象发生改变')
    if len(before)!=2 or len(after)!=2:return list(want['arc'])
    if key(before[0])==key(before[1]):
        require(want['arc'][0]==want['arc'][1],'同一对象的两种弧端条件无法区分')
    modes={key(edge):mode for edge,mode in zip(before,want['arc'])}
    return [modes[key(edge)] for edge in after]


def segment_key(seg):
    def xyz(p):
        return mm((p.X, p.Y, p.Z))
    a, b = sorted([xyz(seg.GetStartPoint2), xyz(seg.GetEndPoint2)])
    extra = [xyz(seg.GetCenterPoint2),round(seg.GetRadius*1000,5)] if seg.GetType==1 else []
    return ['sk', int(seg.GetType), bool(seg.ConstructionGeometry), a, b, *extra]


def _binding(view, a, k, objects, ids, adj, match_face, call=None):
    out = []
    types = (a.GetAttachedEntityTypes or ()) if call and a.GetType==4 and a.GetSpecificAnnotation.Type2==10 else ()
    for ix,e in enumerate(a.GetAttachedEntities3 or ()):
        if e is None:
            out.append(['missing'])
            continue
        i = next((j for j, obj in objects.items() if e == obj), None)
        if i is not None:
            faces = sorted(f for f in adj(e) if f >= 0)
            out.append(['edge', ids[i], faces])
            continue
        if ix<len(types) and types[ix]==46:
            # A revolved chamfer can reference a native silhouette in the axial projection.
            # It is not interchangeable with the adjacent circular edge, even at a common tip.
            from turret_proof import _point
            owner=call(e.GetView)
            require(owner and owner.GetName2==view.GetName2 and call(e.GetCurve).Identity==3001,
                    '倒角的轮廓边或所在视图不一致')
            points=sorted(_point(call(x),call)for x in (e.GetStartPoint,e.GetEndPoint))
            face=match_face(call(e.GetFace))
            require(face>=0 and points[0]!=points[1],'倒角缺少实际支承面或端点')
            out.append(['silhouette',points,face])
            continue
        # 中心线、基准所指的尺寸及剖切顶点分别登记。
        try:
            out.append(segment_key(e))
            continue
        except Exception:
            pass
        try:
            out.append(['dim', e.GetAnnotation.GetName])
            continue
        except Exception:
            pass
        try:
            point = mm(e.GetPoint)
            if len(point)==3:
                out.append(['vertex', point])
                continue
        except Exception:
            pass
        face = match_face(e)
        out.append(['face', face] if face >= 0 else ['missing'])
    return out


class Binder:
    """绑定参照取自本零件的标注意图或已确认的同图，不跨型号复制加工参数。"""
    def __init__(self, b, api):
        self.b, self.api = b, api
        self.v = {k: b.V[k] for k in b.E}
        self.ids = {k:{i: key(edge_key(g)) for i,g in gg.items()} for k,gg in b.G.items()}
        self.idx = defaultdict(lambda:defaultdict(list))
        self.virtual = {}
        self.centers = Counter()
        self.pivot = {k:mm(v.Position) for k,v in self.v.items()}
        self.annotations = {}
        self.views = {}
        for k, v in self.v.items():
            ar = v.ModelToViewTransform.ArrayData
            self.views[k] = [v.GetName2, Path(v.ReferencedDocument.GetPathName).name,
                             v.ReferencedConfiguration, [round(x,8) for x in ar[:13]]]
            for i, s in self.ids[k].items():
                self.idx[k][s].append(i)
        self.refresh()

    def refresh(self):
        self.annotations = {}
        for k,v in self.v.items():
            for a in v.GetAnnotations or ():
                if a.GetType not in (2,4,5,6,7,8):
                    continue
                n = a.GetName
                require((k,n) not in self.annotations, f'{k} 重名标注 {n}')
                self.annotations[k,n] = a

    def supports(self, k, a):
        raw = _binding(self.v[k],a,k,self.b.E[k],self.ids[k],self.api['adj'],self.api['matchf'],self.api.get('call'))
        for j,d in enumerate(raw):
            if d[0]!='sk' or d[1]!=0 or d[2]:
                continue
            if a.GetType==5:
                # 面公差的外伸短线不可按中点回配孔。通过共线与端点约束找回原模型边。
                from turret_witness import source
                edge,_,_=source(self.v[k],a,self.api['call'])
                matches=[i for i,obj in self.b.E[k].items() if obj==edge]
                require(len(matches)==1, f'{k} 面公差缺少唯一的模型边')
                faces=sorted(f for f in self.api['adj'](edge) if f>=0)
                raw[j]=['edge',self.ids[k][matches[0]],faces]
                continue
            # SW 对有中心符号的孔会返回其内部线段。以中点和孔口深度反查实体。
            x,y=self.pivot[k][:2]
            scale=self.views[k][3][12]
            xyz=[o+scale*(p+q)*.5 for p,q,o in zip(d[3],d[4],(x,y,0.))]
            match=[i for i,g in self.b.G[k].items() if g[1]=='c' and
                   dist(xyz,[g[2],g[3],g[6]]) < .002]
            self.centers[len(match)] += 1
            if len(match)==1:
                i=match[0]
                faces=sorted(f for f in self.api['adj'](self.b.E[k][i]) if f>=0)
                raw[j]=['edge',self.ids[k][i],faces]
        return raw

    def resolve(self,k,descriptor):
        """只接受在目标视图中唯一、可选的实体。"""
        what, *p = descriptor
        if what=='edge':
            possible = self.idx[k][p[0]]
            if p[1]:
                possible=[j for j in possible if sorted(t for t in self.api['adj'](self.b.E[k][j]) if t>=0)==p[1]]
            require(len(possible)==1, f'{k} 目标边或邻面不唯一，匹配 {len(possible)} 项')
            return self.b.E[k][possible[0]]
        if what=='sk':
            if k not in self.virtual:
                result=defaultdict(list)
                for sg in self.v[k].GetSketch.GetSketchSegments or ():
                    if sg.GetType in (0,1):
                        result[key(segment_key(sg))].append(sg)
                self.virtual[k]=result
            matches=self.virtual[k][key(descriptor)]
            require(len(matches)==1, f'{k} 中心线匹配 {len(matches)} 项')
            return matches[0]
        if what=='dim':
            other=self.annotations.get((k,p[0]))
            require(other is not None and other.GetType==4 and not other.IsDangling, f'{k} 原尺寸无法定位')
            return other.GetSpecificAnnotation
        raise AssociationError(f'{k} 无可靠方式修正 {what}')

    def record(self,k,a):
        t=a.GetType
        rec=dict(view=k, name=a.GetName, kind=t, pos=mm(a.GetPosition)[:2],
                 targets=self.supports(k,a), detached=bool(a.IsDangling))
        if t in (2,5,6,7,8):
            rec['style']=a.GetLeaderStyle
            rec['tips']=[mm(a.GetLeaderPointsAtIndex(j)[-3:-1]) for j in range(a.GetLeaderCount)]
            if t==8:
                from native_weld import capture
                rec['weld']=capture(a,self.api['call'])
                return rec
            if t in (2,5):
                rec['text']=self.api['ddtext'](a)
                return rec
            if t==7:
                rec['text']=self.api['ddtext'](a)
                from surface_process import capture
                symbol=a.GetSpecificAnnotation
                rec['process']=capture(symbol)
                rec['symbol']=rec['process']['symbol']
                rec['angle']=round(symbol.GetAngle,8)
            else:
                rec['text']=a.GetSpecificAnnotation.GetText
        elif t==4:
            di=a.GetSpecificAnnotation
            d=di.GetDimension2(0)
            type_id=di.Type2
            tol=d.Tolerance
            if tol.Type>=2:
                rec['deviations']=[round(tol.GetMinValue,10),round(tol.GetMaxValue,10)]
            if di.IsHoleCallout:
                rec['variables']=sorted([v.VariableName,int(v.VariableType)]for v in (di.GetHoleCalloutVariables or ()))
                rec['hole_fields']=[di.GetText(i)or''for i in range(1,9)]
            if type_id in (2,11,12) and not di.IsHoleCallout:
                if type_id==2:
                    from turret_verify import _linear_axis
                    axis=_linear_axis(self.api['call'](a.GetDisplayData),
                                      self.views[k][3][12]*1000*d.SystemValue,rec['pos'])
                    if axis in ('h','v'):rec['axis']=axis
                # SW exposes newly added horizontal/vertical dimensions as 11 / 12; 2 after reopen.
                if type_id in (11,12):
                    rec['axis']='h' if type_id==11 else 'v'
                    type_id=2
                rec['prefix'],rec['suffix']=di.GetText(1),di.GetText(2)
                rec['precision']=di.GetPrimaryPrecision2
                rec['side']=di.ArrowSide
            if type_id==6:
                from smart_dimensions import template_record
                rec['diameter']=template_record(di,self.api['ddtext'](a))
            rec.update(value=round(d.SystemValue,9), arc=[d.GetArcEndCondition(1),d.GetArcEndCondition(2)],
                       dimtype=type_id, tol=d.Tolerance.Type, par=bool(di.ShowParenthesis),
                       hole=bool(di.IsHoleCallout), override=bool(di.GetOverride))
        return rec

    def snapshot(self):
        data=[]
        for (k,n),a in self.annotations.items():
            if a.GetType==6 and not a.GetAttachedEntityCount3 and not a.GetLeaderCount:
                continue  # 图名
            data.append(self.record(k,a))
        return dict(version=1, views=self.views, records=data)

    @staticmethod
    def same_targets(a,b):
        return Counter(map(key,a)) == Counter(map(key,b))

    def in_place(self,k,a,plan):
        # 即使实体和视图正确，箭头偏离目标或掉到短台阶端点也要修正。
        if 'tips' not in plan:
            return True
        if a.GetLeaderCount != len(plan['tips']):
            return False
        tips=sorted(mm(a.GetLeaderPointsAtIndex(j)[-3:-1]) for j in range(a.GetLeaderCount))
        return all(dist(pt,actual)<.04 for pt,actual in zip(sorted(plan['tips']),tips))

    def prepare(self, reference, aliases=None, *, complete=True):
        """先规划整批。发现多解、模型变化或非许可的修改时整批不写入。"""
        require(reference['version']==1 and reference['views']==self.views, '视图、配置或投影已更改')
        aliases=aliases or {}
        items, jobs, bad, already = set(),[],[],0
        for want in reference['records']:
            k,n,t = want['view'], want['name'], want['kind']
            try:
                require(not want['detached'] and want['targets'] and all(d[0]!='missing' for d in want['targets']),
                        '参照缺少有效目标')
                source = tuple(aliases.get((k,n),(k,n)))
                if source not in self.annotations and t in (6,7) and (k,n) not in aliases:
                    # 靠唯一的对象名和内容找回被 SW 移到别的视图的原符号。
                    named = [v for v,a in self.annotations.items() if v[1]==n and a.GetType==t]
                    require(len(named)==1, '原标注缺失或不唯一')
                    source=named[0]
                require(source in self.annotations and source not in items,'标注不存在或被重复使用')
                items.add(source)
                a=self.annotations[source]
                require(a.GetType==t,'对象类型变化')
                cur=self.record(source[0],a)
                if t==8:
                    require(cur['weld']==want['weld'] and cur['style']==want['style'],'焊缝形式、位置或尾注改变')
                    require(self.same_targets(cur['targets'],want['targets']) and self.in_place(k,a,want),
                            '焊缝所指接头或箭头改变，须重新按实体接头落点')
                if t in (6,7,5,2):
                    require(cur['text']==want['text'], '标注内容有改动，保留现有内容')
                    if 'symbol' in want:require(cur['symbol']==want['symbol'],'粗糙度加工要求改变')
                    if t==7 and 'process' in want:
                        require(cur['process']==want['process'],'表面结构的工艺、纹理或参数发生变化')
                    if want.get('tips') and 'style' in want:require(cur['style']==want['style'],'引线样式已变')
                elif t==4:
                    require(not want['override'] and not cur['override'], '尺寸文字被覆盖')
                    require(all(cur[f]==want[f] for f in ('dimtype','tol','par','hole')), '尺寸类型或公差有变')
                    for f in ('deviations','variables','hole_fields','precision','prefix','suffix','axis'):
                        if f in want:require(cur.get(f)==want[f], '偏差、精度或孔向导字段改变')
                bound=source[0]==k and not cur['detached'] and self.same_targets(want['targets'],cur['targets'])
                if bound and self.in_place(k,a,want):
                    modes=arc_order(want,cur) if t==4 else None
                    if t==4 and cur['arc']!=modes:
                        require(all(u==v or (u in (1,2,3) and v==1) for u,v in zip(cur['arc'],modes)),
                                '没有明确的孔中心定位依据')
                        jobs.append(('center',source,a,want,modes))
                    else:
                        if t==4:
                            if 'diameter' in want:
                                require(cur.get('diameter')==want['diameter'],'孔向导字段、孔数、精度或直径文字有变化')
                            require(cur['value']==want['value'],'尺寸实测值与计划不符')
                        if ('pos' in want and dist(cur['pos'],want['pos'])>.04 or
                            'side' in want and cur['side']!=want['side'] or
                            'angle' in want and 1.-cos(want['angle']-cur['angle'])>1.e-7):
                            # 挂在尺寸上的框由所属尺寸带动，不能对框重复施加位移。
                            links=[q[1] for q in cur['targets'] if q[0]=='dim']
                            if links:
                                require(len(links)==1,'联动标注引用了多个尺寸')
                                parent=next((r for r in reference['records'] if r['view']==k and
                                             r['name']==links[0] and r['kind']==4),None)
                                require(parent is not None and (k,parent['name']) in self.annotations and
                                        dist(mm(self.annotations[k,parent['name']].GetPosition)[:2],parent['pos'])>.04,
                                        '联动公差与尺寸的相对位置变化')
                                already+=1
                            else:
                                jobs.append(('drag',source,a,want,[]))
                        else:already+=1
                    continue
                targets=[self.resolve(k,d) for d in want['targets']]
                if t in (6,7):
                    require(len(targets)==1 and want['targets'][0][0]=='edge','需要明确单一目标')
                    if t==7:
                        from surface_process import ra_value
                        require(want['symbol']==1 and len(want['text'])==1 and cur['symbol']==1
                                and ra_value(want['text'][0],cur['process']),'保留特殊表面符号')
                        want.setdefault('process',cur['process'])
                    require(len(want['tips'])<=1,'未规划分支')
                    g=shape(self.v[k],targets[0])
                    require(g is not None,'缺少有效投影轮廓')
                    if want['tips']:
                        point=want['tips'][0]
                        _,err,gap=nearest(g, point)
                        require(err < .06 and (t!=7 or gap>.10),'目标落在交角或轮廓以外')
                    jobs.append(('finish' if t==7 else 'note',source,a,want,targets))
                elif t==4:
                    if (want['dimtype']==6 and 'diameter' in want and want['tol']==0
                        and not want['par'] and len(targets)==1 and want['targets'][0][0] in ('edge','sk')):
                        require(not any(['dim',n] in r['targets'] and r['view']==k for r in reference['records']),
                                '关联公差框的孔径需连同公差框处理')
                        require(cur.get('diameter',{}).get('fields')==want['diameter']['fields'],
                                '保留已改过工艺的原生孔尺寸')
                        jobs.append(('diameter',source,a,want,targets))
                        continue
                    require(want['dimtype']==2 and not want['hole'] and want['tol'] in (0,1)
                            and len(targets)==2 and 'axis' in want,'该尺寸需明确方向、加工要求和引用关系')
                    require(not any(['dim',n] in r['targets'] and r['view']==k for r in reference['records']),
                            '尺寸有关联公差框，需连同公差框处理')
                    jobs.append(('linear',source,a,want,targets))
                else:
                    raise AssociationError('基准或公差目标变更，需要明确设计依据')
            except (AssociationError, KeyError, ValueError) as ex:
                bad.append(f'{k}/{n} {ex}')
        if complete:
            extra=[pair for pair,a in self.annotations.items() if pair not in items and
                   (a.GetType!=6 or a.GetAttachedEntityCount3 or a.GetLeaderCount)]
            if extra: bad.append(f'存在额外标注 {extra[:5]}')
        require(not bad, f'{len(bad)} 项无法唯一确定，未写入 '+str(bad[:5]))
        return jobs,already

    def _replace(self, how, old, want, targets):
        k=want['view']
        v=self.v[k]
        x,y=want['pos']
        if how=='diameter':
            from smart_dimensions import restore_diameter
            return restore_diameter(self.b,self.api,k,want,targets[0])
        if how=='linear':
            return self.api['make_linear'](self.b,k,old,want,targets)
        pt=want['tips'][0] if want['tips'] else nearest(shape(v,targets[0]),(x,y),.85)[0]
        if how=='finish':
            new=self.api['rough'](self.b.m,v,targets[0],x,y,want['text'][0],pt,want['style'],
                                  angle=want.get('angle'))
        else:
            f=old.GetTextFormat(0)
            # 保留原注释及格式，不替换孔向导原生尺寸。
            m=self.b.m
            self.api['attach'](m,v,targets[0],pt)
            try:
                z=m.InsertNote(want['text'])
            finally:
                m.ClearSelection2(True)
            require(z is not None,'孔注释重建失败')
            new=z.GetAnnotation
            self.api['fmt'](new,f.CharHeight*1000,f.TypeFaceName,f.WidthFactor)
            self.api['textlead'](new,want['style'])
            self.api['move'](new,x,y)
        confirm(v,new,targets,bool(want['tips']))
        return new

    def apply(self,reference,aliases=None,*,complete=True):
        """在副本上执行，先验证新对象再删除旧对象，复核整个批次。返回更新后的标注标识。"""
        from copy import deepcopy
        self.api['require_copy'](self.b.m)
        out=deepcopy(reference)
        jobs,already=self.prepare(out,aliases,complete=complete)
        pending, edits = [],[]
        # 端点修正会改变实测值和自动放置位置。先确认量取，再和其他位置变化一批提交。
        moves=[]
        for how,src,old,want,targets in jobs:
            if how=='center':
                dm=old.GetSpecificAnnotation.GetDimension2(0)
                for j,mode in enumerate(targets,1):
                    if dm.GetArcEndCondition(j)!=mode:dm.SetArcEndCondition(j,mode)
                cur=self.record(src[0],old)
                require(not cur['detached'] and cur['arc']==arc_order(want,cur) and
                        cur['value']==want['value'],'孔心修正后原附着或实测值不符')
            if how in ('drag','center') and 'pos' in want:
                moves.append(dict(view=src[0],name=src[1],xy=want['pos'],
                                  **{k:want[k] for k in ('angle','side') if k in want}))
        if moves:
            from turret_moves import drag
            expected=defaultdict(dict)
            for (k,n),a in self.annotations.items():expected[k][n]=a
            drag(self.b.m,self.v,moves,self.api['call'],expected=expected)
        for how,src,old,want,targets in jobs:
            k,n = want['view'],want['name']
            if how in ('drag','center'):
                new=old
            else:
                new=self._replace(how,old,want,targets)
                require(new is not None and new!=old, '未创建独立的替代标注')
                pending.append(old)
            record=self.record(k,new)
            require(not record['detached'] and self.same_targets(record['targets'],want['targets']),
                    f'{k}/{n} 实际关联有误')
            if want['kind']==4:
                require(record['arc']==arc_order(want,record) and
                        all(record[q]==want[q] for q in ('value','tol','par','hole','dimtype','override')),
                        f'{k}/{n} 测量或尺寸属性变化')
                if 'diameter'in want:require(record.get('diameter')==want['diameter'],f'{k}/{n} 孔尺寸定义有误')
                for fld in ('axis','side','deviations','variables','hole_fields','precision','prefix','suffix'):
                    if fld in want:require(record.get(fld)==want[fld],f'{k}/{n} 尺寸方向、偏差或孔定义未保持')
            else:
                require(record['text']==want['text'] and self.in_place(k,new,want), f'{k}/{n} 符号或落点变化')
                if 'angle' in want:require(1.-cos(record['angle']-want['angle'])<1.e-7,'符号方向改变')
                if 'process' in want:require(record.get('process')==want['process'],'表面要求发生改变')
            if 'pos' in want:require(dist(record['pos'],want['pos'])<=.04,f'{k}/{n} 未到达目标位置')
            want['name']=new.GetName
            edits.append(dict(action=how,source=src,destination=[k,want['name']],reference=n))
        for old in pending:
            require(self.api['remove'](self.b.m,old), '旧标注无法安全移除')
        if jobs:
            self.refresh()
            remaining,matched=self.prepare(out,complete=complete)
            require(not remaining and matched==len(out['records']), '修改后仍有残留错绑')
        return out, dict(retained=already, repaired=edits)
