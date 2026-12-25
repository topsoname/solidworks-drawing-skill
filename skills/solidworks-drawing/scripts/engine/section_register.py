"""Identify a directly aligned view and match a full section to its row.

Coordinates are on one drawing or one registered scan. Only unchanged
landmarks along the common projection axis are allowed. The proposed
section arrows and row never select between candidates.
"""
from math import hypot
from projection_intervals import xy,number
import projection_method
from step_sight import AXES


def _tag(x):
    if not isinstance(x,str) or not x.strip():raise ValueError('须给视图、标志或候选名称')
    return x


def _marks(row):
    if not isinstance(row,dict) or not row:raise ValueError('须给沿公共投影方向的同名标志坐标')
    return {_tag(k):number(x) for k,x in row.items()}


def _projection(spec):
    if not set(spec)&{'symbol','method'}:raise ValueError('先查投影标记或给出已确认制式')
    declared=spec.get('method')
    if 'method' in spec and declared not in ('first','third'):
        raise ValueError('未知投影制式')
    if 'symbol' not in spec:return declared,[]
    row=projection_method.evaluate({k:spec[k] for k in ('method','symbol','resolution') if k in spec})
    return row.get('method'),row['issues']


def _inputs(item):
    if set(item)-{'id','kind','front','parent','method','symbol','y_down','resolution',
                  'section','rows','shown'}:
        raise ValueError('未识别的剖切配准条件')
    p=xy(item['front'])
    q=xy(item['parent'])
    eps=number(item.get('resolution',1.e-5))
    down=item.get('y_down',False)
    if eps<=0 or type(down)!=bool:raise ValueError('须给出坐标方向和有效分辨率')
    spec=item.get('shown',{})
    if not isinstance(spec,dict) or set(spec)-{'view','at','arrows'}:
        raise ValueError('只核对视图名、剖切位置与两端箭头')
    if 'view' in spec and spec['view'] not in ('U','D','L','R'):
        raise ValueError('请使用基本视图代号')
    if 'section' not in item and ('rows' in item or set(spec)-{'view'}):
        raise ValueError('先登记剖视图实际位置标志')
    if 'at' in spec:number(spec['at'])
    arrows=spec.get('arrows')
    if 'arrows' in spec:
        if not isinstance(arrows,list) or len(arrows)!=2:
            raise ValueError('须有两个实测箭头方向')
        for v in arrows:
            if hypot(*xy(v))<1.e-10:raise ValueError('箭头须有方向')
    return p,q,eps,down,spec


def evaluate(item):
    p,q,eps,down,shown=_inputs(item)
    method,errors=_projection(item)
    row=dict(issues=errors)
    if not method:return row
    row['method']=method
    d=[q[0]-p[0],(p[1]-q[1] if down else q[1]-p[1])]
    along=[i for i,v in enumerate(d) if abs(v)>eps]
    if len(along)!=1 or abs(d[along[0]])<=2*eps:
        errors.append('parent_not_aligned')
        return row
    i=along[0]
    forward=(d[i]>0)==(method=='third')
    name=(('R','L'),('U','D'))[i][not forward]
    row['view']=name
    if 'view' in shown and shown['view']!=name:errors.append('wrong_parent')
    if 'section' not in item:return row
    desired=_marks(item['section'])
    choices=item.get('rows')
    if not isinstance(choices,list) or not choices:raise ValueError('缺少可行剖切位置')
    tags=set()
    hits=[]
    pending=[]
    rejected=[]
    for data in choices:
        if not isinstance(data,dict) or set(data)!={'id','at','marks'}:
            raise ValueError('候选行需要身份、站位和标志')
        tag=_tag(data['id'])
        if tag in tags:raise ValueError('重复候选行')
        tags.add(tag)
        at=number(data['at'])
        obs=_marks(data['marks']) if data['marks']!={} else {}
        missing=sorted(set(desired)-set(obs))
        bad=sorted(k for k,x in desired.items() if k in obs and abs(obs[k]-x)>eps)
        if bad:rejected.append(dict(id=tag,mismatched=bad))
        elif missing:pending.append(dict(id=tag,missing=missing))
        else:hits.append((tag,at))
    row.update(possible=[k for k,_ in hits],unchecked=pending,excluded=rejected)
    if pending or len(hits)!=1:
        errors.append('cut_row_ambiguous' if pending or hits else 'cut_row_missing')
        return row
    tag,at=hits[0]
    v=[0,0]
    # The front projection looks toward +Y. Map it onto the parent sheet.
    v[i]=(1 if AXES[name][i]>0 else -1)*(-1 if down and i==1 else 1)
    row['cut']=dict(id=tag,at=at,axis='xy'[i],arrow=v)
    if 'at' in shown and abs(shown['at']-at)>eps:errors.append('cut_location')
    for j,vec in enumerate(shown.get('arrows',[])):
        if vec[i]*v[i]<=0 or abs(vec[1-i])>1.e-5*hypot(*vec):
            errors.append('cut_arrow_'+str(j+1))
    return row
