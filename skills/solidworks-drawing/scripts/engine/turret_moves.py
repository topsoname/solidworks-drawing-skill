"""在已打开的工程图工作副本上原位排版。这里只动标注本身，不改模型和附着对象。"""
from collections import defaultdict
from contextlib import contextmanager
from math import cos, dist, isfinite

from association_guard import require, same_entities, shape
from turret_proof import _Geometry, _annotation, _targets, _rotation
from turret_verify import _dimension, _key


@contextmanager
def quiet_view(doc):
    """只暂停屏幕绘制。模型引用、尺寸求解与撤销设置不变。"""
    view = doc.ActiveView
    enabled = view is not None and view.EnableGraphicsUpdate
    try:
        if enabled:
            view.EnableGraphicsUpdate = False
        yield
    finally:
        if enabled:
            view.EnableGraphicsUpdate = True


def _xy(a):
    return [1000*x for x in a.GetPosition[:2]]


def _locked(row):
    """重建不能改变的项目。尺寸文字位置和尺寸箭头方向可以按排版方案变动。"""
    keys = ('kind', 'targets', 'symbol', 'angle', 'style', 'witness', 'linked')
    data = {key:row[key] for key in keys if key in row}
    if row['kind'] == 4:
        dim = row['dimension']
        data['dimension'] = {k:v for k,v in dim.items() if k not in ('side','witness')}
    else:
        data['text'] = row['text']
        # 保存真实深度，区别不同投影层。箭头指向模型的点不随文字移动。
        data['tips'] = sorted([list(line[-3:]) for line in row.get('leaders',())])
    return data


def _read(a, name, geom):
    if a.GetType != 4:
        return _annotation(a, name, geom)
    # 不读字形与全部显示线。三次正式凭证仍按完整内容核对。
    d = a.GetSpecificAnnotation
    if d.Type2 == 10:
        return _annotation(a, name, geom)
    actual = _targets(a, geom)
    dim = _dimension(d, geom.call(a.GetDisplayData) if d.Type2 == 2 else None,
                     scale=geom.scale,anchor=_xy(a))
    if len(actual) == 2:
        dim['arc'] = [c for _,c in sorted(zip(actual,dim['arc']),key=lambda z:_key(z[0]))]
    return dict(view=geom.view, name=name, kind=4, targets=sorted(actual,key=_key), dimension=dim)


def verify_moves(proof, plan):
    """用本次已有凭证检查保存前、原目录及迁移后的实际位置和原始关联。"""
    if not plan:
        return 0
    rows = {(a['view'],a['name']):a for a in proof['records']}
    for change in plan:
        key = change['view'], change['name']
        row = rows.get(key)
        require(row is not None and _locked(row) == change['locked'], f'{key} 排版后关联、落点或工艺改变')
        require(dist(change['xy'],row['position']) <= .04, f'{key} 排版后位置回弹')
        if 'side' in change:
            require(row['dimension'].get('side') == change['side'], f'{key} 尺寸箭头方向改变')
    return len(plan)


def _geometry(vw, call):
    geom = _Geometry(vw.GetName2, call)
    geom.owner = vw
    geom.scale = vw.ScaleDecimal
    return geom


def drag(doc, views, moves, call, *, expected=None):
    """每项为 view / name / xy，可选 side 或粗糙度 angle。只对已确定的工作副本执行。

    按视图建立一次索引，先读全批关联，再逐项原位移动。返回可直接交给 verify_moves 的计划。
    无法保留同一模型引用或同一箭头时拒绝该副本，另由有工艺依据的修复流程处理。
    """
    if not moves:
        return []
    require(not doc.IsOpenedReadOnly, '不可在只读图上排版')
    groups = defaultdict(dict)
    for item in moves:
        k, name, xy = item['view'], item['name'], item['xy']
        require(k in views and name and len(xy)==2 and all(isfinite(t) for t in xy), '无效视图或位置')
        require(name not in groups[k], f'{k}/{name} 同批重复移动')
        groups[k][name] = item
    jobs = []
    for k, items in groups.items():
        vw = views[k]
        geom = _geometry(vw,call)
        native = {}
        for ann in vw.GetAnnotations or ():
            if ann.GetType not in (2,4,5,6,7):
                continue
            name = ann.GetName
            if name in items:
                require(name not in native, f'{k}/{name} 有多重同名标注')
                native[name] = ann
        for name, item in items.items():
            a = native.get(name)
            tag = f'{k}/{name}'
            require(a is not None and not a.IsDangling, tag+' 标注不在原视图或已悬空')
            if expected is not None:
                require(expected[k][name] == a, tag+' 标注对象已替换')
            kind = a.GetType
            xy = list(item['xy'])
            refs = list(a.GetAttachedEntities3 or ())
            require(refs and all(t is not None for t in refs), tag+' 没有可靠的原生引用')
            dim = a.GetSpecificAnnotation if kind == 4 else None
            if 'side' in item:
                require(dim is not None and dim.Type2 in (2,3,6,11,12), tag+' 不能调整箭头方向')
            if 'angle' in item:
                require(kind==7 and isfinite(item['angle']), tag+' 旋转仅用于粗糙度')
            changed = (dist(_xy(a),xy) > .01 or ('side' in item and dim.ArrowSide != item['side'])
                       or ('angle' in item and 1.-cos(a.GetSpecificAnnotation.GetAngle-item['angle'])>1.e-7))
            if not changed:
                continue
            row = _read(a,name,geom)
            lock = _locked(row)
            if kind in (2,5):
                require(not any(t[0]=='dimension' for t in row['targets']),tag+' 联动标注应移动所属尺寸')
            if kind == 7 and not a.GetLeaderCount:
                marker = shape(vw,refs[0]) if len(refs)==1 else None
                require(marker and marker[0]=='line',tag+' 缺少粗糙度直标的原投影线')
                p,q = marker[1:]
                require(abs((xy[0]-p[0])*(q[1]-p[1])-(xy[1]-p[1])*(q[0]-p[0]))
                        <= .02*dist(p,q),tag+' 粗糙度离开原投影线')
            if 'angle' in item:
                lock['angle'] = _rotation(item['angle'])
            goal = dict(view=geom.view,name=name,xy=xy,locked=lock)
            if 'side' in item:
                goal['side'] = item['side']
            jobs.append((tag,a,refs,dim,item,goal))
    if not jobs:
        return []
    with quiet_view(doc):
        doc.ClearSelection2(True)
        for tag,a,refs,dim,item,goal in jobs:
            x,y = goal['xy']
            if dim is not None:
                if dim.CenterText:
                    dim.CenterText = False
                if 'side' in item and dim.ArrowSide!=item['side']:
                    dim.ArrowSide = item['side']
            if 'angle' in item:
                a.GetSpecificAnnotation.SetAngle(item['angle'])
            a.SetPosition2(x*.001,y*.001,0.)
            require(dist(_xy(a),(x,y))<=.04 and not a.IsDangling, tag+' 位置未到达或原引用失效')
            require(same_entities(refs,a.GetAttachedEntities3 or ()),tag+' 移动改变附着对象')
            if dim is not None:
                dm = dim.GetDimension2(0)
                require(not dim.GetOverride and abs(dm.SystemValue-goal['locked']['dimension']['value'])<1.e-9,
                        tag+' 移动改变实测值')
            else:
                tips = sorted([list(a.GetLeaderPointsAtIndex(j)[-3:]) for j in range(a.GetLeaderCount)])
                wanted = goal['locked']['tips']
                require(len(tips)==len(wanted) and all(dist(p,q)<.00002 for p,q in zip(tips,wanted)),
                        tag+' 引线落点改变')
                if 'angle' in item:
                    require(1.-cos(a.GetSpecificAnnotation.GetAngle-item['angle'])<1.e-7,
                            tag+' 粗糙度角度未生效')
    return [job[-1] for job in jobs]
