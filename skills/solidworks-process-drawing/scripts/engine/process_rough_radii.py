"""Rough turning only. Plan from a native blank view, verify using native witnesses."""
from hashlib import sha256
from math import isfinite
from pathlib import Path

from process_chain import fields, require
from process_compare import geometry_signature
from process_radius_candidates import candidates
from process_radius_check import check_native
from process_radius_space import distribute
from process_sheet_space import Paper


def fingerprint(path):
    h=sha256()
    with Path(path).open('rb') as src:
        for block in iter(lambda:src.read(1048576),b''):
            h.update(block)
    return h.hexdigest()


def _basis(job):
    fields(job,('stage','units','view','report','scene'),
           ('specs','metrics','frame','usable','bitmap_sha256','proof','display','expected'))
    require(job['stage']=='rough_turning' and job['units']=='mm',
            '仅用于粗车阶段的回转件，输入单位 mm')
    report,scene,key=job['report'],job['scene'],job['view']
    view=scene['layout'][key]
    digest=report['model_digest']
    require(isinstance(digest,str) and len(digest)==64 and
            all(c in '0123456789abcdef' for c in digest),'缺少当前工序模型标识')
    require(report['config'] and view['configuration']==report['config'] and
            view['name'] and set(scene['layout'])==set(scene['annotations']),
            '视图配置或原生标注清单不全')
    require({f['j']:geometry_signature([f]) for f in report['faces']}==
            {f['j']:geometry_signature([f]) for f in scene['faces']} and
            len(report['faces'])==len(scene['faces']),'视图和实体扫描不一致')
    spec={}
    require(isinstance(job.get('specs',[]),list),'请逐个实体面列出圆角要求')
    for row in job.get('specs',[]):
        fields(row,('face','requirement'))
        require(type(row['face']) is int and isinstance(row['requirement'],str) and
                row['requirement'].strip(),'附加要求须对应有效的实体面和非空要求')
        require(row['face'] not in spec,'同一处圆角附加要求重复')
        spec[row['face']]=row['requirement']
    metrics=job.get('metrics')
    if metrics is not None:
        fields(metrics,('advance','height','arrow','arrow_width','shelf','tail'))
        require(all(type(v) in (float,int) and isfinite(v) and v>0 for v in metrics.values()),
                '原生尺寸样式实测无效')
    return report,scene,key,candidates(report,scene,key,specs=spec,metrics=metrics)


def _plan(job,bitmap,report,scene,key,data):
    require(bitmap is not None and Path(bitmap).suffix.lower()=='.bmp' and
            fingerprint(bitmap)==job.get('bitmap_sha256'),'需要本张待标图的原生 BMP 和匹配的文件标识')
    rows=[d for labels in scene['annotations'].values() for d in labels]
    if any(r.get('type')==5 for r in rows):
        return dict(complete=False,checkpoints=[dict(reason='radius_exists',
                    detail='已有原生半径，请先读回目标，避免重复创建')],placements=[])
    require(not any(r.get('override') or r.get('dangling') for r in rows),
            '先恢复已覆盖或悬空的原生标注')
    ink=Paper.open(bitmap,job['frame'],job['usable'],rows)
    result=distribute(data,scene,key,ink)
    lookup={r['face']:r for r in data['roots']}
    for row in result['placements']:
        face=row['face']
        opt,=[v for v in data['options'][face] if v['side']==row['side']]
        root=lookup[face]
        row.update(radius=root['radius'],prefix=row['display'].split('R')[0],
                   station=root['station'],arc=opt,
                   member_stations=[lookup[i]['station'] for i in row['members']])
    result['pixels_per_mm']=round(ink.scale,5)
    return result


def evaluate(job,bitmap=None):
    """Read-only. No release, CAD writes, implicit design defaults or PDF export."""
    try:
        report,scene,key,data=_basis(job)
        view=scene['layout'][key]
        if 'proof' in job or 'display' in job:
            require(bitmap is None,'复开核对与选位分开进行')
            result=check_native(report,view,data,job['proof'],job['display'],
                                expected=job.get('expected'))
            action='recheck'
        else:
            require('expected' not in job,'预期落点只用于复核')
            result=_plan(job,bitmap,report,scene,key,data)
            action='plan'
        return dict(status='review_only' if result['complete'] else 'hold',action=action,
                    released=False,approved=False,model_digest=report['model_digest'],
                    config=report['config'],view=view['name'],section=data['section'],
                    groups=[{k:v for k,v in g.items() if k not in ('cost','distances')}
                            for g in data['groups']],**result)
    except (KeyError,TypeError,AttributeError,IndexError,ZeroDivisionError,OverflowError) as exc:
        raise ValueError('缺少完整的实体、纵向视图或原生读回数据') from exc
