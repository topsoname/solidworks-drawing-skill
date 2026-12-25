"""Recover a complete native bore axis when a window truncates one generator."""
from math import dist
from association_guard import require
from turret_mount_holes import _coaxial,_tube
from slot_features import _annotations,_trim,_cylinder,_project,same_cylinder
import turret_sw_centers as native


def request(data,k,profile):
    a=profile['entry']
    b=profile['other']
    mat=data.views[k]['mat']
    q=[_project(mat,p['center']) for p in (a,b)]
    require(abs(q[0][2]-q[1][2])<.001 and dist(*q)>.05,'未显示相贯孔的真实轴向区间')
    return dict(source=a['face'],plane=a['plane'],ends=[a['center'],b['center']],
                normal=a['normal'],axis=[p[:2] for p in q])


def _allowed(job,f,d):
    """The CAD kernel can merge coaxial marks into the surrounding boss."""
    p,q=job['ends']
    n=job['normal']
    if f['code'][0]!=4002 or not _coaxial(f,p,n):return False
    if f['j']==job['source']:
        return f.get('rev') is True and abs(2*f['props'][6]-d)<.001
    if f.get('rev') is not False or 2*f['props'][6]<=d+.001:return False
    tube=_tube(f)
    return (min(dist(p,tube[j]) for j in ('start','stop'))<.001
            and dist(tube['start'],q)+dist(tube['stop'],q)<=tube['length']+.002)


def stack_requests(data,k,h,ff):
    """Recover a connected chain of measured axial intervals, one face per step."""
    if h.get('kind')!='stepped_through' or not ('intersection' in h or 'intersections' in h):
        return {}
    a=h['entry']
    stages=h['stages']
    out={}
    for j,t in enumerate(stages):
        fid=t['face']
        v,w=[[x-s*n for x,n in zip(a['center'],a['normal'])] for s in (t['from_mm'],t['to_mm'])]
        ax=request(data,k,dict(entry=dict(a,face=fid,center=v),other=dict(center=w)))
        require(_allowed(ax,ff[fid],t['diameter']),'台阶内壁未与对应的实际加工层共轴')
        if j:require(dist(v,out[stages[j-1]['face']]['ends'][1])<.002,'主孔相邻台阶的位置不连续')
        ax.update(stack=list(h['faces']),joints=[p for i,p in enumerate(ax['axis']) if 0<j+i<len(stages)])
        out[fid]=ax
    require(len(out)==len(h['faces']) and list(out)==h['faces'] and
            dist(w,h['other']['center'])<.002,'主孔中心线未覆盖全部台阶')
    return out


def reference(scan,job,fid,ff,d):
    if fid not in ff or not _allowed(job,ff[fid],d):return
    if fid!=job['source']:
        # Projection coincidence or a nearby tube is insufficient.
        if not any(set(scan.adj(e))=={fid,job['plane']}
                   for e in scan.face_at(fid).GetEdges or ()):return
    return _cylinder(ff[fid])


def _covers(spec,line):
    if not native.axis_covers(spec['axis'],line):return False
    return all(min(dist(q,p) for p in line)<.004 for q in spec.get('interrupted',{}).get('joints',()))


def insert(batch,scan,spec):
    return insert_set(batch,scan,[spec])


def insert_set(batch,scan,specs):
    """One native insertion for a stack. Keep every real stage, discard only new extras."""
    b=batch.b
    k=specs[0]['k']
    doc,v=b.m,b.V[k]
    ff={f['j']:f for f in scan.faces}
    selection=specs[0]['interrupted']['source']
    expected={}
    for spec in specs:
        job=spec['interrupted']
        src=job['source']
        require(k==spec['k'] and src not in expected and reference(scan,job,src,ff,spec['diameter']),
                '剖视图、台阶或相贯孔实壁与本轮轴线不符')
        expected[src]=spec
    before={name:native.line_display(a.GetSpecificAnnotation) for name,a in _annotations(v,15).items()}
    try:
        doc.ClearSelection2(True)
        try:
            require(doc.ActivateView(v.GetName2),'相贯孔剖视图无法激活')
            sm=doc.SelectionManager
            sd=sm.CreateSelectData
            sd.View=v
            require(scan.face_at(selection).Select4(False,sd) and sm.GetSelectedObjectCount2(-1)==1,
                    '无法选中原相贯孔壁')
            owner=sm.GetSelectedObjectsDrawingView2(1,-1)
            require(owner and owner.GetName2==v.GetName2 and scan.matchf(sm.GetSelectedObject6(1,-1))==selection,
                    '选中孔壁或剖视图已改变')
            native.value(doc.InsertCenterLine2)
        finally:
            doc.ClearSelection2(True)
        candidates={}
        for name,ann in _annotations(v,15).items():
            if name in before or ann.IsDangling:continue
            refs=ann.GetAttachedEntities3 or ()
            if len(refs)!=1 or not hasattr(refs[0],'GetSurface'):continue
            fid=scan.matchf(refs[0])
            spec=expected.get(fid)
            if spec is None:
                if len(specs)>1 or 'stack' in specs[0]['interrupted']:continue
                spec=specs[0]
            job=spec['interrupted']
            src=job['source']
            target=reference(scan,job,fid,ff,spec['diameter'])
            if not target:continue
            line=native.line_display(ann.GetSpecificAnnotation)
            if _covers(spec,(line[:2],line[2:])):
                require(src not in candidates,'相贯孔有多条覆盖同一孔段的原生轴线')
                candidates[src]=(name,line,target)
        require(candidates.keys()==expected.keys(),'相贯孔轴线未覆盖实测孔深或未在台肩接续')
        lines={name:line for name,line,_ in candidates.values()}
        _trim(batch,v,15,set(before)|set(lines))
        after=_annotations(v,15)
        require(all(dist(native.line_display(after[key].GetSpecificAnnotation),old)<.003
                    for key,old in [*before.items(),*lines.items()]),'清理附带项后原有轴线改变')
        for src,(name,line,target) in candidates.items():
            expected[src].update(name=name,line=line,cylinder=target)
    except Exception:
        _trim(batch,v,15,before)
        raise


def verify(record,spec):
    targets=record['targets']
    require(len(targets)==1 and same_cylinder(targets[0],spec['cylinder']) and record.get('visible',1)!=0
            and _covers(spec,record['native_center']['axis']),
            '相贯孔的原生中心线改挂、隐藏或未覆盖实际孔段')
