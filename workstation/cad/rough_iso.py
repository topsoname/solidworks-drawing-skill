"""Add ONE optional operator pictorial to an existing rough-turning drawing.

For the station's own draw.py only. Takes a completed local rough pair and writes
verified sibling copies in a fresh work directory. Never edits the supplied pair.
"""
from pathlib import Path
import json, re, shutil, hashlib, time
from uuid import uuid4

from drawing_delivery import ensure
from worker_tasks import read_only
from process_rough_template import native_form
from process_rough_scale import print_widths
from process_paper_views import prepare_display
from process_rough_picture import after_layout, finish, check_result, _state
import turret_proof as proof

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def dump(path,data):
    with path.open('x',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)

def views(doc):
    first=doc.GetFirstView
    v=first.GetNextView
    while v:
        yield v
        v=v.GetNextView

def reserve_form(doc,ops,formats=None):
    """Read the actual sheet sketch, visible linked fields, table and note bounds."""
    sheet=doc.GetCurrentSheet
    name=Path(sheet.GetTemplateName).name.casefold()
    if formats:
        papers={f.casefold():'A'+str(i) for i,f in enumerate(formats)}
        ensure(name in papers,'Requires the configured process sheet format')
        paper=papers[name]
    else:
        m=re.fullmatch(r'(A[0-4]).*\.slddrt',name,re.I)
        ensure(m,'Requires a loaded process sheet format')
        paper=m.group(1).upper()
    props=dict(number='$PRP:"图号"',name='$PRP:"名称"',scale='$PRP:"比例"',category='$PRP:"图类"')
    pen=print_widths(doc.Extension)['line_mm']
    form=native_form(doc,paper,api=ops,margin_mm=2*pen,property_keys=props)
    args=dict(stage='rough_turning',units='mm',templates=[form])
    plan=dict(paper=paper)
    return dict(form=form,space=after_layout(args,plan,doc=doc,api=ops))

def _copy_pair(paths,folder):
    folder.mkdir()
    out=[]
    for p in paths:
        dest=folder/p.name
        with p.open('rb') as src,dest.open('xb') as dst:
            shutil.copyfileobj(src,dst)
        ensure(sha(p)==sha(dest),'Binary mismatch in scratch pair')
        out.append(dest)
    return out

def repair(api,station,source,*,exercise_no_space=False):
    station=Path(station).resolve(strict=True)
    source=Path(source).resolve(strict=True)
    ensure(source.is_relative_to(station) and source!=station and not api.docs(),'Own staged local pair and blank leased session required')
    with (station/'order.json').open('r',encoding='utf-8-sig') as f: order=json.load(f)
    ensure(order['confirmedBySubmitter'] is True and order['authoringScope']=='only-current-drawing'
           and order.get('confirmed',{}).get('type') in ('turn','disc','shaft'),'Rough-turning order only')
    paths=[]
    for ext in ('.sldprt','.slddrw'):
        candidates=[p for p in source.iterdir() if p.suffix.lower()==ext]
        ensure(len(candidates)==1,'Require exactly one rough model and drawing')
        p=candidates[0]
        ensure(p.is_file() and p.resolve(strict=True)==p and p.stem==order['outputStem'],'Order stem or owned path mismatch')
        paths.append(p)
    initial=[sha(p) for p in paths]
    work=station/'work'
    ensure(work.resolve(strict=True)==work,'The job work directory cannot be linked')
    dest=work/('iso-'+uuid4().hex[:12])
    dest.mkdir()
    print('ISO CHECK',str(dest),flush=True)
    call=api.call
    def guard():
        deadline=json.loads((station/'control.json').read_text('utf8'))['deadline']
        ensure(not (station/'STOP').exists() and time.time()*1000<deadline,'Stopped before CAD use or save')
    def owned(doc):
        ensure(doc==m and Path(doc.GetPathName)==drawing and drawing.parent.is_relative_to(dest)
               and drawing.parent==model.parent,'Only the current scratch drawing may change')
    def refresh(doc):
        owned(doc);guard()
        doc.ClearSelection2(True);doc.ActivateView('')
        if doc.ActiveView:doc.ActiveView.EnableGraphicsUpdate=True
        ensure(doc.ForceRebuild3(False),'Drawing did not rebuild')
        call(doc.ViewZoomtofit2);call(doc.GraphicsRedraw2)
    def open_pair(readonly):
        guard()
        ensure(not api.docs(),'Previous pair still loaded')
        refs=api.sw.GetDocumentDependencies2(str(drawing),False,False,False) or ()
        names={Path(str(v)).name.casefold()for v in refs if Path(str(v)).suffix.lower()in ('.sldprt','.sldasm')}
        ensure(names=={model.name.casefold()},'Unexpected stored reference')
        part=read_only(api,model,1)
        er,wr=api.v(),api.v()
        doc=read_only(api,drawing,3)if readonly else api.sw.OpenDoc6(str(drawing),3,1,'',er,wr)
        ensure(doc and not er.value and bool(doc.IsOpenedReadOnly)==readonly and not doc.IsOpenedViewOnly
            and Path(doc.GetPathName)==drawing and part.IsOpenedReadOnly and not part.IsOpenedViewOnly,'Cannot resolve staged pair')
        ensure(len(api.docs())==2 and all(v.ReferencedDocument and Path(v.ReferencedDocument.GetPathName)==model
            and Path(v.GetReferencedModelName)==model for v in views(doc)),'Unexpected model reference')
        for d in (doc,part):
            manager=d.Extension.CustomPropertyManager('')
            ensure(manager.Get('图类')=='粗加图','Only process rough drawings and models')
        return doc,part
    def close_pair():
        while api.docs():
            docs=api.docs()
            d=max(docs,key=lambda t:t.GetType)
            ensure(Path(d.GetPathName) in (drawing,model),'Unregistered drawing or part')
            api.sw.CloseDoc(d.GetTitle)
            ensure(len(api.docs())<len(docs),'Could not close isolated documents')
    ops=dict(require_copy=owned,call=call,blank=views,vec=api.vec)
    def snapshot(tag):
        camera=prepare_display(m,api=ops,zoom=.824)
        refresh(m)
        ensure(not m.Extension.NeedsRebuild2,'Rebuild pending')
        m.ActiveView.ZoomByFactor(.74);call(m.GraphicsRedraw2)
        bmp=dest/(tag+'.bmp')
        ensure(not bmp.exists() and m.SaveBMP(str(bmp),3750,2756),'Native sheet bitmap missing')
        call(m.ViewZoomtofit2);m.ActiveView.ZoomByFactor(.824);call(m.GraphicsRedraw2)
        current=proof.take(m,model,call)
        dump(dest/(tag+'-proof.json'),current)
        dump(dest/(tag+'-camera.json'),camera)
        return current

    model,drawing=_copy_pair(paths,dest/'candidate')
    m,part=open_pair(False)
    try:
        facts,others,pictures=_state(m,part,ops)
        if pictures:
            return dict(status='existing',written=0,reason='No duplicate allowed')
        ensure(len(others)==1,'Require single ordinary view for automatic repair')
        refresh(m)
        form=reserve_form(m,ops,order.get('sheet',{}).get('formats'))
        dump(dest/'space.json',form)
        baseline=snapshot('before')
        original=dest/'before.bmp'
        args=dict(**form['space'],api=ops,refresh=refresh,before=original)
        frame=args['frame']
        if exercise_no_space:
            unchanged=bool(m.GetSaveFlag)
            try:finish(m,part,**dict(args,fixed=[*args['fixed'],frame]))
            except ValueError as e:
                ensure('保留二维排版' in str(e),'Unrelated preflight error '+str(e))
            else:raise ValueError('Occupied sheet allowed a new view')
            ensure(unchanged==bool(m.GetSaveFlag) and _state(m,part,ops)[0]==facts,'No-space test changed drawing')
            proof.compare(baseline,snapshot('blocked'))
            ensure(sha(original)==sha(dest/'blocked.bmp'),'No-space test modified pixels')
            dump(dest/'blocked.json',dict(changed=False,original=sha(original)))
        guard()
        result=finish(m,part,**args)
        ensure(result['written']==1,'Expected exactly one new view')
        dump(dest/'fit.json',result)
        expected=result['view']
        def audit(tag):
            state=finish(m,part,expected=expected,**args)
            ensure(state['written']==0,'Repeated call changed document')
            now=snapshot(tag)
            check=check_result(original,dest/(tag+'.bmp'),frame,state['view'],baseline,now,proof.compare)
            ensure(check['changed_outside']==0 and check['added_pixels']>0,'Unexpected ink change')
            dump(dest/(tag+'-ink.json'),check)
            return now,check
        current,ink=audit('after')
        guard();owned(m)
        er,wr=api.v(),api.v()
        ensure(m.Save3(1,er,wr) and not er.value and not wr.value and Path(m.GetPathName)==drawing,'Save failed or returned warnings')
        close_pair()
        saved=sha(drawing)
        ensure(saved!=initial[1] and sha(model)==initial[0],'Unexpected output digest')
        for tag in ('reopen','portable'):
            if tag=='portable':
                model,drawing=_copy_pair([model,drawing],dest/'portable')
            m,part=open_pair(True)
            refresh(m)
            state,check=audit(tag)
            proof.compare(current,state)
            ensure(check==ink,'Ink differs after reopening')
            close_pair()
            ensure(sha(model)==initial[0] and sha(drawing)==saved,'Reopening modified pair')
        guard()
        report=dict(status='candidate',written=1,portable=str(drawing.parent),fit=result['fit'],view=expected,
            original=initial,model=sha(model),drawing=saved,unchangedRecords=len(current['records']),
            ink=ink,reopened=True,relocated=True)
        dump(dest/'pass.json',report)
        return report
    finally:
        close_pair()
        ensure(initial==[sha(p)for p in paths],'Staged originals changed')
