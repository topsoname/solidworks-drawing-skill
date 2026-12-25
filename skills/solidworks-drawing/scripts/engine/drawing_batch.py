"""给 SOLIDWORKS 独立桌面的可复用出图步骤。只允许在调用方指定的工作副本内执行。"""
import re
from math import dist, hypot
from collections import defaultdict,Counter
from pathlib import Path

import drawing_rules as dr
from sheet_layout import Layout
from association_guard import require, confirm, leader_segment
from auto_associate import Binder,mm


class DrawingBatch:
    """api 由工程图宿主提供。模型几何、加工分区和设计参数一律来自本次零件。"""
    def __init__(self, b, api, *, adjacent=None, faces=None):
        self.b=b
        self.m=b.m
        self.api=api
        self.api['require_copy'](self.m)
        self.adj=adjacent if adjacent is not None else dr.metadata_adjacent(api['rload'],b.E)
        self.faces=faces if faces is not None else api['ff']
        self.read()
        self.log=[]
        self.moved=[]

    def drag(self,moves):
        """同一轮不重新激活文档、不重建。最终统一核实真实尺寸与目标位置。"""
        from turret_moves import drag
        self.api['require_copy'](self.m)
        changed=drag(self.m,self.b.V,moves,self.api['call'],expected=self.ob)
        self.moved.extend(changed)
        return changed

    def read(self):
        self.ob={k:{a.GetName:a for a in self.b.V[k].GetAnnotations or () if a.GetType in (2,4,5,6,7)} for k in self.b.E}
        self.b.ob.update(self.ob)

    def data(self):
        def info(k,a):
            r=self.api['anno4'](self.b,k,a,True)
            if r['t']==4:
                r['type']=a.GetSpecificAnnotation.Type2
            return r
        return {k:[info(k,a) for a in group.values()] for k,group in self.ob.items()}

    def verify_edge(self,k,i):
        require(i in self.b.E[k] and i in self.adj[k],f'{k} 缺少目标边')
        e=self.b.E[k][i]
        old=sorted(v for v in self.adj[k][i] if v>=0)
        now=sorted(v for v in self.api['adj'](e) if v>=0)
        require(old==now, f'{k} 相邻加工面有变化')
        return e

    def record(self,action,k,n,detail):
        self.log.append([action,k,n,detail])

    def process_plans(self,data,*,stock,wizards,depths,through,finish,leaders):
        """从当次视图找出无需再次点名的加工要求，显式工艺登记优先。"""
        ends={}
        cuts=[]
        plain=[]
        protected={tuple(t['id'])for t in finish or ()}|set(leaders or {})
        reserved={f for t in finish or () for f in t.get('faces',())}
        limits=dict(through or {})
        for k,aa in data.items():
            transform=self.b.V[k].ModelToViewTransform.ArrayData
            args=self.b.G[k],self.adj[k],self.faces
            def contacts(i,j):
                if j in ends:return ends[j]
                edge=self.verify_edge(k,i)
                surfaces=self.api['call'](edge.GetTwoAdjacentFaces2)
                candidates=[f for f in surfaces if self.api['matchf'](f)==j]
                require(len(candidates)==1,f'{k} 孔壁不唯一')
                ends[j]=[self.api['adj'](e)for e in self.api['call'](candidates[0].GetEdges)]
                return ends[j]
            for a in aa:
                ident=(k,a['n'])
                if a['t']==6 and wizards and ident not in limits:
                    proof=dr.tap_chain(a,aa,*args,wizards,contacts,depths or {})
                    if proof:limits[ident]=proof['remove_depth']
                if a['t']==7 and ident not in protected:
                    info=dr.plain_finish(a,*args,transform)
                    from surface_process import capture,ra_value
                    if (info and not reserved.intersection(info['faces'])
                            and ra_value(info['ra'],capture(self.ob[k][a['n']].GetSpecificAnnotation))):
                        plain.append(dict(info,id=ident))
                if stock and a['t']==4 and ident not in stock.get('keep',()):
                    obj=self.ob[k][a['n']]
                    indices=self.api['annSupport'](self.b,k,obj)
                    faces=dr.stock_span(a,indices,*args,transform,stock['raw'],stock['extent'])
                    if not faces:continue
                    d=obj.GetSpecificAnnotation
                    if d.GetText(1) or d.GetText(2) or any(d in (other.GetAttachedEntities3 or ())
                            for other in self.ob[k].values() if other.GetType in (2,5,6,7)):continue
                    for i in indices:self.verify_edge(k,i)
                    cuts.append(('stock',*ident,faces))
        # 重复面可跨视图出现。仅在重复时读取尺寸目标，优先保留与加工尺寸共用投影的符号。
        seen=Counter(tuple(sorted(a['faces']))for a in plain)
        duplicate=[a for a in plain if seen[tuple(sorted(a['faces']))]>1]
        if duplicate:
            from smart_dimensions import dimension_targets
            keys={a['id'][0]for a in duplicate}
            supports={k:{r['n']:self.api['annSupport'](self.b,k,self.ob[k][r['n']])
                         for r in data[k] if r['t']==4} for k in keys}
            targets=dimension_targets(data,supports)
            for item in duplicate:
                k,n=item['id']
                row=next(r for r in data[k] if r['n']==n)
                item['dimensioned']=any((k,i)in targets for i in row['targets'])
        repeats=set(dr.finish_groups(plain))
        if repeats:
            for desc in plain:
                k,n=desc['id']
                if (k,n) not in repeats:continue
                row=next(a for a in data[k] if a['n']==n)
                self.verify_edge(k,row['targets'][0])
                cuts.append(('same_finish',k,n,desc['faces']))
        return limits,cuts

    def scan(self,data, *, lanes=None,through=None,finish=None,details=None,leaders=None,
             stock=None,wizards=None,depths=None):
        # 同一批次先完成所有目标计算，启动修改前可重复调用。
        through,plans=self.process_plans(data,stock=stock,wizards=wizards,depths=depths,through=through,
                                         finish=finish,leaders=leaders)
        if plans:
            skip={(k,n) for _,k,n,_ in plans}
            data={k:[a for a in aa if (k,a['n']) not in skip]for k,aa in data.items()}
        scene=Layout(data,self.b.G,{k:self.b.V[k].ScaleDecimal for k in self.b.G},details=details)
        for k,aa in data.items():
            families=dr.hole_families(k,self.b.G[k],self.adj[k],self.faces,aa)
            dr.self_check_family(families)
            owned=set()
            for f in families:
                if not f['change']:continue
                for i in f['members']:self.verify_edge(k,i)
                depths_set={through.get((k,n)) for n in f['sources']}
                require(len(depths_set)==1,'同一孔系存在不同的深度处理意图')
                if None not in depths_set:f['text']=dr.through_text(f['text'],*next(iter(depths_set)))
                owned.update(f['sources'])
                plans.append(('family',k,f['name'],f))
            if lanes is None:
                sets=dr.outer_chains(aa)
            else:
                sets=[dr.stations(aa,names,axis,side) for view,names,axis,side in lanes if k==view]
            for rows in sets:
                for row in rows:
                    if 'it' not in row:row['it']=next(a for a in aa if a['n']==row['id'])
                for n,x,y in scene.select(k,rows,dr.layout_lanes(rows)):
                    plans.append(('lane',k,n,[x,y]))
            for r in aa:
                n=r['n']
                if n in owned:continue
                if dr.no_thread_tolerance(r):
                    plans.append(('hole_tolerance',k,n,None))
                if r['t']==6 and (k,n) in (through or {}):
                    opts=through[k,n]
                    text=dr.through_text(r['s'],*opts)
                    if text!=r['s']:plans.append(('through',k,n,text))
                if r['t']==5 and self.ob[k][n].GetLeaderCount==1:
                    obj=self.ob[k][n]
                    tgt=self.api['annSupport'](self.b,k,obj)
                    if len(tgt)!=1 or type(tgt[0])!=int:continue
                    g=self.b.G[k][tgt[0]]
                    dx,dy=dr.orient_last(leader_segment(obj),g)
                    if hypot(dx,dy)>.02:plans.append(('normal',k,n,[r['p'][0]+dx,r['p'][1]+dy,tgt[0]]))
        if finish:
            redundant=set(dr.finish_groups(finish))
            for step in finish:
                k,n=step['id']
                obj=self.ob[k][n]
                from surface_process import capture,ra_value
                require(obj.GetType==7 and self.api['ddtext'](obj)==[step['ra']]
                        and ra_value(step['ra'],capture(obj.GetSpecificAnnotation)),'表面加工要求不一致')
                if (k,n) in redundant:
                    plans.append(('same_finish',k,n,step['faces']))
                    continue
                if 'exterior' not in step:continue
                site=step['exterior']
                dest=site.get('view',k)
                i=site['edge']
                e=self.verify_edge(dest,i)
                require(set(step['faces']) & set(self.api['adj'](e)),'目标投影不是该加工面')
                p=dr.finish_location(self.b.G[dest][i],site['side'],site['allowed'],site.get('occupied',()))
                if p is None:continue
                _,_,x,y,_=p
                if k==dest and not obj.GetLeaderCount and list(obj.GetAttachedEntities3 or ())==[e]:
                    if dist(mm(obj.GetPosition)[:2],(x,y))>=.01:
                        plans.append(('direct_finish',k,n,[x,y]))
                    continue
                plans.append(('extension',k,n,[dest,step['faces'],i,x,y,step['ra']]))
        if leaders:
            # 只在调用者认定的空白区内选位。不得跨图、换面，或移动引线末端。
            for (k,n),params in leaders.items():
                a=next(t for t in data[k] if t['n']==n)
                pt=scene.arrange_finish(k,a,**params)
                require(pt is not None, f'{k}/{n} 无合适外侧位置')
                if dist(pt,a['p'][:2])>.01:
                    plans.append(('leader',k,n,[*pt,a['leader'][0][-3:-1]]))
        return plans

    def run(self, **options):
        todo=self.scan(self.data(),**options)
        seen=set()
        moves=[]
        for typ,k,n,v in todo:
            require((k,n) not in seen, f'{k}/{n} 收到两条相冲突的操作')
            seen.add((k,n))
            if typ in ('lane','leader','normal','direct_finish'):
                moves.append(dict(view=k,name=n,xy=v[:2]))
        self.drag(moves)
        for typ,k,n,v in todo:
            a=self.ob[k][n]
            vi=self.b.V[k]
            if typ=='family':
                f=a.GetTextFormat(0)
                i=v['target']
                new=self.api['renew14'](self.b,k,[i],v['text'],*v['pos'],f.CharHeight*1000,
                                         f.WidthFactor,f.TypeFaceName,[v['foot']])
                confirm(vi,new,[self.b.E[k][i]],True)
                require(new.GetSpecificAnnotation.GetText==v['text'],'合标文字或深度有变化')
                for old in v['sources']:
                    require(self.api['remove'](self.m,self.ob[k][old]),'无法移除已被替代的孔标注')
                self.record(typ,k,n,[new.GetName,i,len(v['members'])])
                continue
            if typ in ('lane','direct_finish'):
                require(dist(mm(a.GetPosition)[:2],v)<.04,'标注未移至目标位置')
            elif typ=='leader':
                x,y,pt=v
                confirm(vi,a,list(a.GetAttachedEntities3 or ()),True)
                require(dist(mm(a.GetPosition)[:2],(x,y))<.03 and a.GetLeaderCount==1 and
                        dist(mm(a.GetLeaderPointsAtIndex(0)[-3:-1]),pt)<.04,'符号落点或引线末端变化')
            elif typ=='normal':
                x,y,i=v
                confirm(vi,a,[self.b.E[k][i]])
                line=leader_segment(a)
                require(hypot(*dr.orient_last(line,self.b.G[k][i]))<.02,'公差末段无法转正')
            elif typ=='through':
                require(a.GetSpecificAnnotation.SetText(v) and a.GetSpecificAnnotation.GetText==v,'通孔标注未更新')
                confirm(vi,a)
            elif typ=='hole_tolerance':
                d=a.GetSpecificAnnotation.GetDimension2(0)
                d.Tolerance.Type=0
                require(d.Tolerance.Type==0,'无法移除不适用的孔尺寸公差')
            elif typ=='extension':
                dest,fs,i,x,y,value=v
                new=self.api['rsym'](self.b,dest,fs,i,x,y,value)
                confirm(self.b.V[dest],new,[self.b.E[dest][i]])
                from surface_process import capture
                require(not new.GetLeaderCount and dist(mm(new.GetPosition)[:2],(x,y))<.03,'符号未能投影外延')
                require(capture(new.GetSpecificAnnotation)==capture(a.GetSpecificAnnotation)
                        and self.api['ddtext'](new)==[value],'投影外延后表面结构发生变化')
                require(self.api['remove'](self.m,a),'原符号未移除')
            elif typ=='stock':
                require(self.api['remove'](self.m,a),'纯毛坯内尺寸未移除')
            elif typ=='same_finish':
                require(self.api['remove'](self.m,a),'重复符号未移除')
            else:raise RuntimeError(typ)
            self.record(typ,k,n,v)
        self.read()
        return self.log

    def reconcile(self,reference,aliases=None,complete=True):
        out,summary=Binder(self.b,self.api).apply(reference,aliases,complete=complete)
        self.read()
        self.log.extend(summary['repaired'])
        return out, summary

    def center_holes(self, trusted=None):
        """修定位的切边误选。显式标明的轮廓尺寸、半圆槽或几何证据不足时不改。"""
        binder=Binder(self.b,self.api)
        jobs=[]
        for (k,n),a in binder.annotations.items():
            if a.GetType!=4:continue
            di=a.GetSpecificAnnotation
            if di.Type2 not in (2,11,12) or di.IsHoleCallout or di.GetOverride:continue
            dm=di.GetDimension2(0)
            arc=[dm.GetArcEndCondition(j) for j in (1,2)]
            if not any(m in (2,3) for m in arc):continue
            r=binder.record(k,a)
            if r.get('axis') not in ('h','v') or len(r['targets'])!=2:continue
            if trusted and (k,n) in trusted:
                use=trusted[k,n]
                if use=='profile':continue
            else:use=None
            i=2 if r['axis']=='h' else 3
            coords=[];circular=0;drilled=0;radius=[]
            for desc in r['targets']:
                if desc[0]!='edge':break
                ids=binder.idx[k][desc[1]]
                if len(ids)!=1:break
                idx=ids[0];g=self.b.G[k][idx]
                if g[1]=='l':
                    if abs(g[i]-g[i+2])>.001:break
                    coords.append(g[i])
                elif g[1]=='c' and abs(g[5]-360.)<.002:
                    if abs(dist(g[2:4],g[7][:2])-g[4]*self.b.V[k].ScaleDecimal/2)>.005:break
                    circular+=1
                    radius.append(g[4]/2)
                    if any(f>=0 and re.search('螺纹孔|直径孔|孔向导|柱形沉头孔|钻孔',self.faces[f]['ft']) for f in desc[2]):drilled+=1
                    coords.append(g[i])
            if len(coords)!=2 or not circular:continue
            nominal=abs(coords[1]-coords[0])/self.b.V[k].ScaleDecimal
            if use is not None:
                require(abs(use-nominal)<.0005, f'{k}/{n} 提供的孔位尺寸与实际几何不符')
            elif (drilled!=circular or sum(m in (1,2,3) for m in arc)!=circular
                  or di.GetText(1) or di.GetText(2) or r['tol'] not in (0,1) or nominal<=sum(radius)):
                continue
            if not abs(dm.SystemValue*1000-nominal)>.0001:continue
            jobs.append((k,n,a,dm,arc,nominal))
        for k,n,a,dm,arc,nominal in jobs:
            saved=a.GetAttachedEntities3
            for j,mode in enumerate(arc,1):
                if mode in (2,3):dm.SetArcEndCondition(j,1)
            require(abs(dm.SystemValue*1000-nominal)<.0005 and
                    all(dm.GetArcEndCondition(j) in (0,1) for j in (1,2)), f'{k}/{n} 孔中心复核失败')
            confirm(self.b.V[k],a,list(saved))
            self.record('center',k,n,round(nominal,5))
        return len(jobs)

    def before_rebuild(self, *, reference=None, aliases=None, trusted=None, **options):
        """在首次重建前执行。已有登记则按图纸意图修错，未登记的新图按加工特征执行。"""
        if reference is not None:
            self.reconcile(reference,aliases)
        self.center_holes(trusted)
        from native_holes import process
        native=options.pop('hole_plan',{})
        process(self,wizards=options.get('wizards'),details=options.get('details'),**native)
        from smart_dimensions import tolerance_fonts,convert,place_finishes
        smart=options.pop('smart',{})
        self.run(**options)
        tolerance_fonts(self)
        convert(self,options.get('wizards'),smart.get('holes'))
        place_finishes(self,smart.get('finishes'))
        if smart.get('zones'):
            from smart_dimensions import align_dimensions
            align_dimensions(self,smart['zones'],options.get('details'))
        if smart.get('face_frames'):
            from turret_witness import apply_plans
            apply_plans(self,smart['face_frames'])
        self.m.ClearSelection2(True)
        self.m.ActivateView('')
        binder=Binder(self.b,self.api)
        verified=binder.snapshot()
        for r in verified['records']:
            k,n=r['view'],r['name']
            a=binder.annotations[k,n]
            require(not r['detached'] and r['targets'] and all(t[0]!='missing' for t in r['targets']),
                    f'{k}/{n} 没有可靠目标')
            if r['kind']==4:
                require(not r['override'], f'{k}/{n} 尺寸被覆盖')
            if r['kind'] in (6,7) and all(t[0]=='edge' for t in r['targets']):
                targets=[binder.resolve(k,t) for t in r['targets']]
                confirm(binder.v[k],a,targets,bool(r['tips']))
            if r['kind'] in (2,5):
                for t in r['targets']:
                    if t[0]=='dim':
                        require(binder.resolve(k,t) in a.GetAttachedEntities3, f'{k}/{n} 关联公差未引用正确尺寸')
        return verified


def apply_verified(b,api,**options):
    """工作副本的统一入口。宿主在保存与重开时另调用 compare_verified。"""
    worker=DrawingBatch(b,api)
    approved=worker.before_rebuild(**options)
    return approved,worker.log


def compare_verified(b,api,approved):
    checker=Binder(b,api)
    todo,n=checker.prepare(approved)
    require(not todo and n==len(approved['records']),f'重建后有 {len(todo)} 项关联变化，暂停提交该副本')
    return n
