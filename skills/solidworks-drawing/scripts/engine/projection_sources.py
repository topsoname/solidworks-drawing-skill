"""Read only the actually supplied area of an aligned principal view."""
from projection_frame import AXES,register
from projection_intervals import number,compare

_SIDES={'first':{'left':'R','right':'L','above':'D','below':'U'},
        'third':{'left':'L','right':'R','above':'U','below':'D'}}


def crop(edges,w):
    if w is None:return edges
    from section_linework import _clip
    x,y,X,Y=w
    return [piece for e in edges for strip in _clip(e,(0,x,X)) for piece in _clip(strip,(1,y,Y))]


def check(view,spec):
    if 'placement' in spec:
        if not isinstance(view,str) or not view.strip() or view in AXES or 'frame' in spec:
            raise ValueError('未知方向的基本视图须用单独名称，不能兼作斜视图')
        side=spec['placement']
        if not isinstance(side,str) or side not in _SIDES['first']:
            raise ValueError('请说明图在主视图左、右、上、下的哪一侧')
    if 'window' not in spec:return
    w=spec['window']
    if not isinstance(w,(list,tuple)) or len(w)!=4:
        raise ValueError('仅给出已知图线的矩形区间，按左下角和右上角填写')
    x,y,X,Y=map(number,w)
    if X-x<1.e-4 or Y-y<1.e-4:raise ValueError('可辨范围过小或顺序有误')
    from section_linework import _form
    for q in spec.get('checks',()):
        piece,=_form([q])
        actual,=compare([dict(q,expect='visible')],crop([piece],w))
        if actual['status']!='agrees':
            raise ValueError('观测越过给图范围，待补画区不能当作无此线')


def plans(views,method):
    if method is not None and method not in ('first','third'):
        raise ValueError('需给第一角、第三角，未知时省略')
    partial={v:s['placement'] for v,s in views.items() if 'placement' in s}
    registered={v:register(v,s) for v,s in views.items() if v not in partial}
    if any(info and info.get('status')=='disagrees' for camera,info in registered.values()):
        raise ValueError('先解决辅助视图转角差异，再比较候选')
    fixed={v:a for v,(a,info) in registered.items()}
    frames={v:info for v,(_,info) in registered.items() if info}
    if not partial:return {None:fixed},frames
    return {k:{**fixed,**{v:m[p] for v,p in partial.items()}}
            for k,m in _SIDES.items() if method in (None,k)},frames
