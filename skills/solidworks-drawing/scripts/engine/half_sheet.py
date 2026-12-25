"""Half sections in aligned views. Never use the envelope alone as proof."""
from projection_frame import AXES
from projection_centers import _span
from section_planes import _objects,_SIDE


def aligned(items,views,partial):
    if not isinstance(items,list):raise ValueError('以清单指定剖视和断面')
    result=set()
    for item in items:
        if not isinstance(item,dict) or item.get('kind')!='half':continue
        v=item.get('view')
        if (not isinstance(v,str) or v not in views or v in result or v in partial):
            raise ValueError('半剖直接占用一个基本视图，不能与另一半剖或局部剖重叠')
        result.add(v)
    return result


def _mirrored(body,i,offset):
    # Equal volumes and apparent outlines can mask an asymmetric recess.
    # Reflection is an involution. An empty one-sided difference suffices
    # for this closed solid and also avoids comparing quadrature results.
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.gp import gp_Ax2,gp_Dir,gp_Pnt,gp_Trsf
    n=[float(k==i) for k in range(3)]
    t=gp_Trsf()
    t.SetMirror(gp_Ax2(gp_Pnt(*(offset*x for x in n)),gp_Dir(*n)))
    mirror=BRepBuilderAPI_Transform(body,t,True).Shape()
    op=BRepAlgoAPI_Cut()
    args,tools=type(op.Arguments())(),type(op.Arguments())()
    args.Append(body)
    tools.Append(mirror)
    op.SetArguments(args)
    op.SetTools(tools)
    op.SetNonDestructive(True)
    op.Build()
    return (op.IsDone() and not op.Shape().IsNull() and
            BRepCheck_Analyzer(op.Shape()).IsValid()
            and not any(True for _ in _objects(op.Shape(),TopAbs_SOLID)))


def guides(row,view,solid,inv,cache,centers):
    axis=_SIDE[row['side']][0]
    normal=AXES[view][axis]
    i=abs(normal)-1
    mid=sum(_span(inv['box'],normal))/2.
    if abs(mid-row['divider'])>1.e-6:
        raise ValueError('半剖分界不在本视图的对称中心')
    if i not in cache:
        cache[i]=(i in inv['planes'] or i in inv['round_planes'] or
                  _mirrored(solid,i,mid if normal>0 else -mid))
    if not cache[i]:
        raise ValueError('未核实两侧镜像，先核对不对称结构的表达或改用局部剖')
    for e in row['linework']['visible']:
        if 'a' in e and all(abs(e[k][axis]-mid)<1.e-6 for k in ('a','b')):
            raise ValueError('轮廓线与半剖分界重合，改用局部剖或另选方向')
    return dict(inv,planes=[i],round_planes=[],features=inv['features'] if centers else [])
