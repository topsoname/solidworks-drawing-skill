"""Recover and reproject small faceted or circular exercise parts, locally.

Reconstruction is conditional. A compatible candidate never authorizes
a design change and cannot establish an unseen manufacturing feature.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from projection_frame import AXES
from view_envelope import candidates,check,prepare,projection


def _recover(job):
    if type(job.get('cross_sections',False))!=bool:raise ValueError('截面试解开关须为布尔值')
    meta,initial=_basic(job)
    automatic=(meta.get('scope')=='observed_stations' and len(job['given'])==2
               and not meta.get('hidden_omitted'))
    if job.get('cross_sections',automatic):
        from cross_section_choices import extend
        return extend(job,meta,initial)
    return meta,initial


def _basic(job):
    from orthogonal_cells import reconstruct,solid
    from step_sight import _encode_edges
    epsilon=job.get('epsilon',.001)
    given=job.get('given')
    if isinstance(given,dict) and any(isinstance(item,dict) and 'radius' in item
            for view in given.values() if isinstance(view,dict) for strokes in view.values()
            if isinstance(strokes,(list,tuple)) for item in strokes):
        from round_sweeps import recover
        return recover(job)
    rows,box=prepare(given,epsilon)
    aligned=all(min(abs(p-q)for p,q in zip(a,b))<=epsilon
                for t in rows.values() for lines in t['lines'].values() for a,b in lines)
    meta=dict(scope='observed_stations' if aligned else 'silhouette_intersection',
              hidden_omitted=[v for v,t in given.items() if 'hidden' not in t])
    if not aligned:
        from corner_profiles import alternatives
        corners=alternatives(rows,box,epsilon)
        if len(corners)>=2:
            return dict(meta,state='ambiguous',scope='corner_profiles',complete=False),corners
        from projection_profiles import ranked
        strips=ranked(rows,box,epsilon)
        if strips:
            meta.update(scope='linear_strips',
                        state='consistent_envelope' if len(strips)==1 else 'ambiguous')
            return meta,strips
        layers=[]
        if all('hidden' in r['lines'] for r in rows.values()):
            from projection_layers import find as layered
            layers=list(layered(rows,epsilon))
            if len(layers)>1:
                return dict(meta,scope='layered_prisms',state='ambiguous',complete=False),layers
            from projection_cross_prisms import find as crossing
            proofs=list(crossing(rows,epsilon))
            if proofs:
                meta.update(scope='crossing_prisms',complete=False,
                            state='consistent_envelope' if len(proofs)==1 else 'ambiguous')
                return meta,proofs
        results,_=candidates(given,epsilon,first=True)
        from projected_pockets import improve
        top=improve(rows,box,results[0],epsilon)
        if top['discrepancy_mm'] and not meta['hidden_omitted'] and layers:
            return dict(meta,scope='layered_prisms',state='consistent_envelope',complete=False),layers
        if top.get('cuts'):meta['scope']='extruded_cuts'
        meta['state']='consistent_envelope' if top['discrepancy_mm']==0 else 'review'
        from projection_witnesses import supplement
        return supplement(meta,[top],rows,epsilon)
    search=reconstruct(rows,epsilon)
    options=search.pop('options')
    meta.update(search)
    proposals=[]
    for boxes in options:
        shape=solid(boxes)
        body=_encode_edges(shape)
        residuals=check(body,rows,epsilon)
        discrepancy=sum(q['length'] for q in residuals.values())
        if discrepancy and meta['state']!='conflict':meta['state']='review'
        proposals.append(dict(boxes=boxes,shape=shape,body=body,checks=residuals,
                              discrepancy_mm=discrepancy))
    if not proposals and meta['state']=='conflict':
        from projected_pockets import omitted
        proposals=omitted(rows,epsilon)
    return meta,proposals


def _examples(folder,models,job,views):
    """Render only independently matching constructions, without choosing a winner."""
    from isometric_study import render as iso
    from study_views import render as ortho
    if 'method' not in job:raise ValueError('绘制备选构形须明确第一或第三角法')
    scale=job.get('scale',1.)
    directions=list(dict.fromkeys(['F',*job['given'],*views]))
    eye=[-1,-1,1]
    for v in list(views)+list(job['given']):
        n=AXES[v][2]
        eye[abs(n)-1]=1 if n>0 else -1
    files={}
    entries=[]
    for i,m in enumerate(models,1):
        if m.get('discrepancy_mm')!=0:continue
        name=str(i).zfill(2)
        if 'corner' in m:name+='-'+m['corner']['type']
        sheet=name+'-views.svg'
        solid=name+'-iso.svg'
        files[sheet],_=ortho(m['shape'],dict(method=job['method'],views=directions,scale=scale))
        files[solid],_=iso(m['shape'],job.get('iso',dict(eye=eye,scale=scale)))
        entries.append(dict(candidate=i,sheet=sheet,isometric=solid))
    if files:
        directory=Path(folder)
        directory.mkdir()
        for name,text in files.items():
            with (directory/name).open('x',encoding='utf8')as stream:stream.write(text)
    return entries


def solve(job,*,isometric=False,orthographic=False,variants=None):
    """Return a JSON-ready report and optionally a separate SVG string."""
    if sum((isometric,orthographic,variants is not None))>1:raise ValueError('单一构形与并列方案分开输出')
    if (not isinstance(job,dict) or set(job)-{'given','epsilon','output','iso','scale','cross_sections','method','drafts','local_variants'}):
        raise ValueError('请给已配准的基本投影及需要补画的方向')
    views=job.get('output',['F','L','U'])
    if (not isinstance(views,list) or not views or any(type(v)!=str or v not in AXES for v in views)
            or len(set(views))!=len(views)):
        raise ValueError('补画方向应为不重复的基本视图')
    if 'method' in job and job['method'] not in ('first','third'):raise ValueError('投影法须为 first 或 third')
    if orthographic and 'method' not in job:raise ValueError('绘制补图须确认投影法 method')
    meta,models=_recover(job)
    from projection_centers import inventory,plan
    report={}
    for i,m in enumerate(models,1):
        row={tag:val for tag,val in m.items() if tag not in ('shape','body')}
        body=m['body']
        inv=inventory(body)
        row['views']={}
        for v in views:
            if 'round_form' in m or 'curved_ramp' in m or m.get('corner',{}).get('type')=='round':
                from ledge_ramps import ink as curved
                ink=curved(body,v)
            else:ink=projection(body,v)
            axes=plan(inv,v,ink,dict(symmetry=True,scale=job.get('scale',1.)))
            row['views'][v]={k:[[e['a'],e['b']] for e in ink if 'a'in e and e['visible']==(k=='visible')]
                             for k in ('visible','hidden')}
            curves=[e for e in ink if 'center'in e]
            if curves:row['views'][v]['curves']=curves
            row['views'][v]['centers']=axes['traces']
        report[str(i)]=row
    meta['candidates']=report
    region=None
    if 'local_variants' in job:
        from projection_region import select
        region=select(job['local_variants'],job['given'],models,job.get('epsilon',.001))
        if 'output' in job and region['direction'] not in views:
            raise ValueError('待补方向应包含在要求的投影中')
        meta['local_variants']=region
    if 'drafts' in job:
        from view_corrections import drafts
        meta['drafts']=drafts(job,meta)
    if len(models)>1:
        from projection_choices import locate
        readings={str(i):m['shape'] for i,m in enumerate(models,1)}
        targets=AXES
        if meta.get('profile_search'):
            from cross_section_choices import missing_views
            targets=missing_views(job) or AXES
        opts={v:dict(hidden=True,scale=job.get('scale',1.)) for v in targets}
        # Point out the decisive stroke on the view the learner has to draw.
        # If that direction can't separate all the solids, consider the rest.
        local={v:opts[v] for v in views if 'output' in job and v in opts and v not in job['given']}
        found=locate(readings,local) if local else None
        if found is None or found['unseparated']:found=locate(readings,opts)
        meta.update(inspect=found['inspect'],unseparated=found['unseparated'])
    ink=None
    if isometric and meta['state'] in ('unique_on_grid','consistent_envelope'):
        from isometric_study import render
        params=job.get('iso',dict(eye=[1,-1,1],scale=job.get('scale',1.)))
        ink,meta['isometric']=render(models[0]['shape'],params)
    if orthographic and region:
        from projection_region import sheet
        ink=sheet(region,job,models)
    elif orthographic and meta['state'] in ('unique_on_grid','consistent_envelope'):
        from study_views import render
        all_views=list(dict.fromkeys(['F',*job['given'],*views]))
        params=dict(views=all_views,method=job['method'],scale=job.get('scale',1.))
        ink,meta['orthographic']=render(models[0]['shape'],params)
    if variants is not None:
        meta['examples']=_examples(variants,models,job,views)
    return meta,ink


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    plot=cli.add_mutually_exclusive_group()
    plot.add_argument('--sheet',type=Path,help='按题目给定投影法绘制相容候选的原视图和补图')
    plot.add_argument('--variants',type=Path,help='在新目录分列各相容构形的正投影和轴测练习图')
    plot.add_argument('--iso',type=Path,help='仅在得到相容候选时新建练习用 SVG')
    compare=cli.add_mutually_exclusive_group()
    compare.add_argument('--axon',action='store_true',help='按真实轴长画正等或斜二轴测图，逐段核对独立草图')
    compare.add_argument('--six',action='store_true',help='按相对方向恢复六面视图及虚线')
    compare.add_argument('--match',action='store_true',help='独立核对三组选项并查找全部一一配对')
    compare.add_argument('--sets',action='store_true',help='独立核对每组选项的三视图，保留反例和多解')
    compare.add_argument('--iso-options',action='store_true',help='比对已知基本投影与裁好的轴测练习图')
    compare.add_argument('--options',action='store_true',help='首答后独立构造备选投影的相容实体')
    cli.add_argument('--sketch',action='store_true',help='对单组基本视图练习图片辨线、配准及反投影')
    cli.add_argument('--method',choices=('first','third'),help='--sketch 的投影法，默认第一角法')
    cli.add_argument('--pair',choices=('FU','FL','FR'),help='配合 --sketch 补第三投影，左右视图须与投影法相符')
    cli.add_argument('--trace-only',action='store_true',help='配合 --sketch 只做辨线和配准')
    cli.add_argument('--hidden-complete',action='store_true',help='确认主俯两图完整表达隐线，核对横孔两侧是否开口')
    opts=cli.parse_args()
    try:
        target=opts.iso or opts.sheet
        if opts.hidden_complete and (not opts.sketch or opts.pair!='FU'):
            raise ValueError('--hidden-complete 仅用于 --sketch --pair FU')
        if opts.variants and any([opts.axon,opts.six,opts.match,opts.sets,opts.sketch,opts.options,opts.iso_options]):
            raise ValueError('并列构形仅适用于给定完整基本视图的题目')
        if opts.method and not opts.sketch:raise ValueError('--method 只用于 --sketch，其他模式在题目中给 method')
        if opts.axon or opts.sets or opts.match or opts.six:
            if opts.iso or opts.sketch or opts.pair or opts.trace_only:
                raise ValueError('成组题的图片和投影法均应填在题目文件内')
            if target and target.suffix.lower()!='.svg':raise ValueError('练习图须为 SVG')
            from projection_sets import solve as check_sets
            job=json.loads(opts.file.read_text('utf-8-sig'))
            if opts.axon:
                from projection_axon import solve as axon
                out,ink=axon(job,_recover,sheet=bool(opts.sheet))
            elif opts.six:
                from projection_six import solve as six
                out,ink=six(job,sheet=bool(opts.sheet))
            elif opts.match:
                from projection_matching import solve as match
                out,ink=match(job,sheet=bool(opts.sheet))
            else:out,ink=check_sets(job,sheet=bool(opts.sheet),folder=opts.file.parent)
            if ink:
                with target.open('x',encoding='utf8')as stream:stream.write(ink)
            print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
            return int(out['state'] not in ('witnessed','conditional'))
        if opts.options or opts.iso_options:
            if target or opts.sketch or opts.pair or opts.trace_only:raise ValueError('方案复核与首答、识图分开运行')
            job=json.loads(opts.file.read_text('utf-8-sig'))
            if opts.iso_options:
                from isometric_options import review
                out=review(job,opts.file.parent,_recover)
                print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
                return int(out['state']=='review')
            from projection_witnesses import options
            out=options(job)
            print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
            return int(bool(out['review']))
        if target and target.suffix.lower()!='.svg':raise ValueError('练习图须为 SVG')
        if opts.pair and not opts.sketch:raise ValueError('--pair 只用于练习图片')
        if opts.trace_only and not opts.sketch:raise ValueError('--trace-only 只用于练习图片')
        if opts.sketch:
            if target:raise ValueError('图片未标定比例，请先确认棱线和实际尺度')
            from sketch_scan import read_image,review
            out=review(read_image(opts.file),None if opts.trace_only else _recover,
                       pair=opts.pair,method=opts.method or 'first',hidden_complete=opts.hidden_complete)
            ink=None
        else:
            job=json.loads(opts.file.read_text('utf-8-sig'))
            out,ink=solve(job,isometric=bool(opts.iso),orthographic=bool(opts.sheet),variants=opts.variants)
        if ink:
            with target.open('x',encoding='utf8') as stream:stream.write(ink)
    except (OSError,ImportError,ValueError,RuntimeError,KeyError,TypeError,OverflowError) as exc:
        cli.error(str(exc))
    print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
    if opts.variants:return int(not out['examples'])
    if 'local_variants' in out and not opts.iso:
        return int(out['local_variants']['state']!='witnessed')
    return int(out['state'] not in ('unique_on_grid','consistent_envelope','traced','candidate'))


if __name__=='__main__':raise SystemExit(main())
