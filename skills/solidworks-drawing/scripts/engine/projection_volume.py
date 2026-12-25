"""Test a registered rectangular window across multiple orthographic views.

A point ray can miss a web. Check entire finite cells by boolean operations
on copies in model space. Results apply only to the specified windows.
"""
from math import isfinite, prod
from projection_intervals import number
from step_sight import AXES


def _ranges(view,item):
    if not isinstance(item,dict) or set(item)!={'id','window','from_view','spans'}:
        raise ValueError('须指定核对区域、给出深度的相邻视图及各层范围')
    window=item['window']
    if not isinstance(window,(list,tuple)) or len(window)!=4:
        raise ValueError('按投影坐标给出窗口左下角和右上角')
    x,y,X,Y=map(number,window)
    if min(X-x,Y-y)<=.0001:
        raise ValueError('核对窗口必须有正的宽度和高度')
    source=item['from_view']
    if (not isinstance(source,str) or source not in AXES
            or abs(AXES[source][2])==abs(AXES[view][2])):
        raise ValueError('用含视深方向的正交视图提供深度')
    axis=next(i for i in AXES[source][:2] if abs(i)==abs(AXES[view][2]))
    spans=item['spans']
    if not isinstance(spans,list) or not spans:
        raise ValueError('缺少核对深度区间')
    prev=None
    for span in spans:
        if not isinstance(span,(list,tuple)) or len(span)!=3 or span[2] not in ('solid','clear'):
            raise ValueError('每段深度应标明材料或空隙')
        a,b=map(number,span[:2])
        if b-a<=.0001 or prev is not None and a<prev:
            raise ValueError('用相邻视图中递增且不重叠的深度区间')
        prev=b
        dims=[None]*3
        for d,i,j in zip((*AXES[view][:2],axis),(x,y,a),(X,Y,b)):
            dims[abs(d)-1]=(i,j) if d>0 else (-j,-i)
        lo,hi=zip(*dims)
        volume=number(prod(t-s for s,t in dims))
        yield dict(span=[a,b],expect=span[2],bounds=[list(lo),list(hi)],volume_mm3=volume)


def _check(shape,cell):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.gp import gp_Pnt
    window=BRepPrimAPI_MakeBox(*(gp_Pnt(*p) for p in cell['bounds'])).Shape()
    op=BRepAlgoAPI_Common() if cell['expect']=='clear' else BRepAlgoAPI_Cut()
    args,tools=type(op.Arguments())(),type(op.Arguments())()
    args.Append(window)
    tools.Append(shape)
    op.SetNonDestructive(True)
    op.SetArguments(args)
    op.SetTools(tools)
    op.Build()
    if not op.IsDone() or op.Shape().IsNull() or not BRepCheck_Analyzer(op.Shape()).IsValid():
        raise RuntimeError('区域求交未得到有效结果')
    it=TopExp_Explorer(op.Shape(),TopAbs_SOLID)
    volume=0.
    while it.More():
        props=GProp_GProps()
        BRepGProp.VolumeProperties_s(it.Current(),props)
        amount=props.Mass()
        if not isfinite(amount) or amount<=1.e-10:
            raise RuntimeError('有退化或反向体，核对相切处和几何精度')
        volume+=amount
        it.Next()
    if volume>cell['volume_mm3']*(1.+1.e-6):
        raise RuntimeError('材料体积异常，核实重叠实体和单位')
    if 0<volume<1.e-7:
        raise RuntimeError('差集体积过小，复查边界')
    cell['conflict_mm3']=volume
    cell['status']='disagrees' if volume else 'agrees'
    if volume:
        cell['reason']='unexpected_material' if cell['expect']=='clear' else 'missing_material'


def layers(shape,view,checks):
    if not isinstance(checks,list) or not isinstance(view,str) or view not in AXES:
        raise ValueError('用基本视图和分层核对列表')
    out=[]
    ids=set()
    for item in checks:
        rows=list(_ranges(view,item))
        key=item['id']
        if not isinstance(key,str) or not key.strip() or key in ids:raise ValueError('区域编号重复或为空')
        ids.add(key)
        for row in rows:
            try:_check(shape,row)
            except RuntimeError as err:row.update(status='unresolved',reason=str(err))
        states={r['status'] for r in rows}
        status=next(t for t in ('disagrees','unresolved','agrees') if t in states)
        out.append(dict(id=key,kind='layers',status=status,window=item['window'],
                        from_view=item['from_view'],cells=rows))
    return out


def distinguish(candidates,plan):
    """Select within proposed reconstructions, never edit or certify a model.

    A missing comparison, ambiguous curve or extra surviving candidate
    prevents a decision. Directly contradicted candidates can be eliminated.
    """
    from step_sight import review
    if (not isinstance(candidates,dict) or len(candidates)<2 or
            any(not isinstance(k,str) or not k.strip() for k in candidates)):
        raise ValueError('至少提供两个有名称的备选实体')
    if (not isinstance(plan,dict) or not plan or any(not isinstance(v,dict) or
            set(v)-{'checks','layers'} or not (v.get('checks') or v.get('layers')) for v in plan.values())):
        raise ValueError('用已登记的投影线型或材料分层约束选择备选项')
    readings={};possible=[]
    for name,solid in candidates.items():
        result=review(solid,{view:dict(spec,scan=False) for view,spec in plan.items()})
        checks=[(v,r) for v,d in result.items() for r in d['checks']+d.get('layers',[])]
        states={r['status'] for _,r in checks}
        status=next(t for t in ('disagrees','unresolved','agrees') if t in states)
        readings[name]=dict(status=status,exceptions=[[v,r] for v,r in checks if r['status']!='agrees'])
        if status!='disagrees':possible.append(name)
    chosen=possible[0] if len(possible)==1 and readings[possible[0]]['status']=='agrees' else None
    return dict(selected=chosen,candidates=readings)
