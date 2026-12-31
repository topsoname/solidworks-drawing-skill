"""Fixture-only evidence. Never edit the submitted part or select its drawing as a source."""
from pathlib import Path
from contextlib import contextmanager
import hashlib
import json
import os
import sys

from drawing_delivery import ensure
from drawing_copies import digest
from worker_tasks import read_only

ROOT=Path(__file__).resolve().parents[1]/'frozen/fixture'


@contextmanager
def fixture_scope():
    # A CAD job owns its interpreter while running. Restore the roughing
    # imports and environment before returning control to the broker.
    engine=ROOT/'scripts/engine'
    search=[engine,engine/'common']
    names={p.stem for folder in search for p in folder.glob('*.py')}
    previous={name:sys.modules.pop(name) for name in names if name in sys.modules}
    paths=sys.path[:]
    old=os.environ.get('SW_FIXTURE_HOME')
    try:
        sys.path[:0]=[str(p) for p in search]+[str(ROOT/'scripts')]
        os.environ['SW_FIXTURE_HOME']=str(ROOT)
        yield
    finally:
        for name in names:
            sys.modules.pop(name,None)
        sys.modules.update(previous)
        sys.path[:]=paths
        if old is None:
            os.environ.pop('SW_FIXTURE_HOME',None)
        else:
            os.environ['SW_FIXTURE_HOME']=old


def load_fixture():
    import factory_profile
    return factory_profile


def select(model,name):
    if name!=model.ConfigurationManager.ActiveConfiguration.Name:
        ensure(model.ShowConfiguration2(name),'无法激活所选加工配置')
    ensure(model.ConfigurationManager.ActiveConfiguration.Name==name,'所选加工配置与实际配置不一致')
    ensure(model.ForceRebuild3(False),'加工配置无法重建，请检查模型和外部引用')


def logical_key(row):
    # Configuration labels and the order of faces do not imply different cuts.
    def sort(records):
        return sorted(json.dumps(x,sort_keys=True,ensure_ascii=False)for x in records)
    faces=sort([[f[k] for k in ('code','props','rev')] for f in row['faces']])
    holes=sort([{k:v for k,v in w.items() if k not in ('codes','feature')} for w in row['wizards']])
    key=[faces,holes,row['native_fits'],row['material'],row['partProps'],row['feature_limits']]
    if row.get('technicalProperties'):
        key.append(row['technicalProperties'])
    return hashlib.sha256(json.dumps(key,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def capture(api,part,model,out):
    from portal_worker import geometry,props
    from fixture_technical import properties
    from turret_scan import scan_model
    import factory_holes
    base=scan_model(model,api.call,api.vector)
    scan=factory_holes.scan_fixture(model,api.call,api.vector,geometry=base)
    evidence=geometry(api,model,out,fixture=True,scan=scan)
    evidence.update({k:getattr(scan,k) for k in ('config','span','wizards','features','bores',
                                              'pattern_parents','native_fits','feature_limits')})
    mass=list(api.call(model.GetMassProperties) or ())
    evidence.update(partProps=props(model,api.call),material=str(model.MaterialIdName or ''),
                    bodies=len(model.GetBodies2(0,False) or ()),massKg=mass[5] if len(mass)>5 else None)
    try:
        evidence['technicalProperties']=properties(model,api.call,['',scan.config])
    except Exception:
        evidence['technicalProperties']=[]
    try:
        evidence['holes']=factory_holes.infer(scan)
    except (ValueError,RuntimeError,AssertionError) as exc:
        # A custom non-wizard feature can require direct edge inspection.
        evidence['holes']={'operations':[],'issues':[dict(code='native-review',problem=str(exc)[:140])]}
    evidence['geometryKey']=logical_key(evidence)
    ensure(evidence['triangles']>0,'无法读取此加工配置的实体面')
    return evidence


def inspect(api,job):
    profile=load_fixture()
    part=Path(job['part']).resolve(strict=True)
    out=Path(job['out']).resolve(strict=True)
    ensure(part.suffix.lower()=='.sldprt' and not job.get('drawing'),'夹具只需选一个三维零件')
    before=digest(part)
    model=read_only(api,part,1)
    ensure(model.IsOpenedReadOnly and not model.IsOpenedViewOnly,'夹具模型未以原生只读方式打开')
    original=str(model.ConfigurationManager.ActiveConfiguration.Name)
    names=list(api.call(model.GetConfigurationNames) or ())
    ensure(original in names,'无法确认模型加工配置')
    names=[original]+[v for v in names if v!=original]
    choices=[]
    for i,name in enumerate(names):
        dest=out/('cfg-'+str(i))
        dest.mkdir(exist_ok=False)
        try:
            select(model,name)
            row=capture(api,part,model,dest)
            (dest/'scan.json').write_text(json.dumps(row,ensure_ascii=False,allow_nan=False),encoding='utf8')
            choices.append(dict(index=i,name=name,material=row['material'],bounds=row['bounds'],
                                count=len(row['faces']),holes=len(row['holes']['operations']),
                                key=row['geometryKey']))
        except Exception as exc:
            import traceback
            (dest/'diagnostic.txt').write_text(traceback.format_exc(),encoding='utf8')
            choices.append(dict(index=i,name=name,error='本配置无法重建或未能读取实体，请核对模型和外部引用'))
    ensure(digest(part)==before,'预检期间原模型发生变化')
    ensure(any('key' in c for c in choices),'没有可用的加工配置，请核对模型、外部引用及重建状态')
    return dict(ok=True,fixture=True,original=original,configurations=choices,model=dict(model_digest=before),
                template=template_name(profile))


def template_name(profile):
    # Geometry preflight and shape recognition do not use a sheet template.
    # Only native *authoring* requires the full, verified local template family.
    try:
        return profile.menu(4).template.name
    except (OSError,ValueError,RuntimeError,AssertionError,KeyError):
        return None


def table_records(doc):
    values=[]
    for tb in doc.GetFirstView.GetTableAnnotations or ():
        if tb.HoleTable is None:
            continue
        header=[]
        for i in range(tb.RowCount):
            header.append([str(tb.Text2(i,j,False) or '') for j in range(tb.ColumnCount)])
        from factory_table_pm import _read
        _,anchors,_,_=_read(tb)
        types=[tb.GetColumnType(k) for k in range(tb.ColumnCount)]
        values.append(dict(columns=tb.ColumnCount,rows=tb.RowCount,types=types,anchors=anchors,
                           combined=bool(tb.HoleTable.CombineSameSize),content=header))
    return values


def _hole_circles(ann,geometry):
    # Keep the actual model circle. The proof reader normalizes the axis
    # sign, so the opening side must come from the adjacent planar face.
    from turret_proof import _targets
    edges=_targets(ann,geometry)
    circles=[]
    for edge in edges:
        if edge[0]!='edge' or edge[1][0]!='circle':
            continue
        _,center,axis,radius,sweep=edge[1][:5]
        normals=[f[4] for f in edge[2] if f[0]=='face' and f[1]==4001]
        circles.append(dict(center=center,radius=radius,axis=axis,sweep=sweep,
                            normal=normals[0] if len(normals)==1 else None))
    return circles


def _hole_evidence(doc,drawing,call):
    """Associate independently reopened native hole annotations with their edges."""
    from drawing_review import _active,_activate,_sheet_views
    from turret_proof import _Geometry,_numbers
    current=_active(doc)
    pages=list(call(doc.GetSheetNames))
    views={(v['sheet'],v['name']):v for v in drawing['views']}
    ensure(len(views)==len(drawing['views']),'同一图纸页中存在重名视图')
    pending={}
    for mark in drawing['marks']:
        if not mark.get('hole_callout'):
            continue
        key=(mark['sheet'],mark['view'],mark['name'])
        ensure(all(key) and key not in pending,'原生孔标缺少图纸页、视图或唯一名称')
        pending[key]=mark
    updates=[]
    try:
        for sheet in pages:
            _activate(doc,sheet)
            # A hole table on any sheet takes the existing table-only route.
            # Leave its rows, labels and acceptance rules completely untouched.
            if any(tb.HoleTable is not None for tb in doc.GetFirstView.GetTableAnnotations or ()):
                return False
            for name,view in _sheet_views(doc,sheet).items():
                record=views.pop((sheet,name),None)
                ensure(record is not None,'工程图复核时视图与原生视图清单不符')
                transform=view.ModelToViewTransform.ArrayData
                ensure(len(transform)>=13 and transform[12]>0,'孔标所在视图缺少有效的变换矩阵')
                matrix=_numbers(transform[:13],8)
                normal=[matrix[i] for i in (2,5,8)]
                updates.append((record,dict(viewNormal=normal)))
                if not any((s,v)==(sheet,name) for s,v,_ in pending):
                    continue
                geom=_Geometry(name,call)
                geom.owner=view
                geom.matrix=matrix
                geom.scale=geom.matrix[12]
                for ann in call(view.GetAnnotations) or ():
                    if ann.GetType!=4 or not ann.GetSpecificAnnotation.IsHoleCallout:
                        continue
                    key=(sheet,name,ann.GetName)
                    mark=pending.pop(key,None)
                    ensure(mark is not None,'原生孔标名称或所属视图在复核时发生变化')
                    updates.append((mark,dict(viewNormal=normal,circles=_hole_circles(ann,geom))))
        ensure(not views and not pending and pages==list(call(doc.GetSheetNames)),'未能逐页核对原生孔标的视图及挂接位置')
    finally:
        _activate(doc,current)
    for record,values in updates:
        record.update(values)
    return True


def verify(api,job,model,part,doc):
    from process_source import _drawing,summarize
    load_fixture()
    name=job['config']
    ensure(model.ConfigurationManager.ActiveConfiguration.Name==name,'出图配置已变化，请核对投影视图')
    drawing=_drawing(doc,part,name,api.call)
    # _drawing checks the underlying source and the configuration on every view.
    evidence=summarize(dict(config=name,model_digest=digest(part),
                            material=str(model.MaterialIdName or '')),drawing)
    evidence['fixture']=True
    evidence['tables']=table_records(doc)
    if not evidence['tables'] and _hole_evidence(doc,drawing,api.call):
        evidence['fixtureHoleEvidence']=1
    return evidence
