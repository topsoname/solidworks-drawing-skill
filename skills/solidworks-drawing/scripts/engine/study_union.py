"""Conservation checks for local, independent CAD construction exercises.

The underlying solver can return a valid solid that contains only one
operand. Preserve both inputs, verify the envelope and material, and
retry the commutative operation in the other order without changing a
dimension, tolerance or the source solids.
"""
from math import isfinite
from section_planes import _bounds


def volume(shape):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    p=GProp_GProps()
    BRepGProp.VolumeProperties_s(shape,p,True)
    v=p.Mass()
    if not isfinite(v) or v<=0:raise ValueError('合并对象应有正的闭合体积')
    return v


def _limits(a,b,disjoint):
    left,right=_bounds(a),_bounds(b)
    lo,hi=(list(map(fn,left[d],right[d])) for d,fn in enumerate((min,max)))
    p,q=volume(a),volume(b)
    return lo,hi,p+q if disjoint else max(p,q),p+q


def _confirm(result,limits):
    from OCP.BRepCheck import BRepCheck_Analyzer
    if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise ValueError('合并后实体无效')
    lo,hi,minimum,maximum=limits
    a,b=_bounds(result)
    if max(abs(x-y) for x,y in zip((*lo,*hi),(*a,*b)))>1.e-5:
        raise ValueError('合并后外形范围与原件不符')
    val=volume(result)
    eps=max(1.e-8,maximum*1.e-7)
    if not minimum-eps<=val<=maximum+eps:raise ValueError('合并前后体积不守恒')


def _join(a,b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    op=BRepAlgoAPI_Fuse()
    op.SetNonDestructive(True)
    left,right=type(op.Arguments())(),type(op.Arguments())()
    left.Append(a)
    right.Append(b)
    op.SetArguments(left)
    op.SetTools(right)
    op.Build()
    if not op.IsDone():raise ValueError('实体合并未完成')
    return op.Shape()


def fused(a,b,*,disjoint=False):
    """disjoint means that adjoining zones have no common volume."""
    from OCP.Standard import Standard_Failure
    limits=_limits(a,b,disjoint)
    for left,right in ((a,b),(b,a)):
        try:
            result=_join(left,right)
            _confirm(result,limits)
            return result
        except (Standard_Failure,RuntimeError,ValueError) as exc:
            last=exc
    raise ValueError('两种合并顺序均未通过实体核对，保留原件') from last


def simplified_section(op):
    """Return only an equivalent valid simplification, or the raw cut."""
    from OCP.Standard import Standard_Failure
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.BRepCheck import BRepCheck_Analyzer
    from section_planes import _objects
    if not op.IsDone():raise ValueError('未切出剖视结构')
    raw=op.Shape()
    if raw.IsNull() or not BRepCheck_Analyzer(raw).IsValid():
        raise ValueError('剖切结果无效')
    count=sum(1 for _ in _objects(raw,TopAbs_SOLID))
    if not count:raise ValueError('剖切后无实体')
    vol=volume(raw)
    limits=(*_bounds(raw),vol,vol)
    try:
        op.SimplifyResult()
        slim=op.Shape()
        _confirm(slim,limits)
        if count==sum(1 for _ in _objects(slim,TopAbs_SOLID)):return slim
    except (Standard_Failure,RuntimeError,ValueError):
        pass
    return raw
