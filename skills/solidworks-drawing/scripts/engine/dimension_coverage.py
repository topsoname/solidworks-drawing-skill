"""Find a minimum independent subset of supplied nominal dimensions.

Each local axis contributes a translation-free set of stations. An independent
diameter, radius or thickness contributes one scalar. Numeric equality by
itself carries no design meaning. Only confirmed, visible model relations
are permitted to replace a dimension. No actual dimension is removed here.
"""
from fractions import Fraction
from math import isfinite


def _need(test,text):
    if not test:raise ValueError(text)


def _key(k):
    _need(isinstance(k,str) and k.strip()==k and k,'缺少唯一要素或尺寸编号')
    return k


def _value(v):
    _need(type(v) in (float,int) and isfinite(v),'模型坐标及尺寸应为有限数')
    return Fraction(str(v))


def _boolean(row,k):
    x=row.get(k,False)
    _need(type(x) is bool,'标记须明确为真或假')
    return x


def _add(row,src,factor):
    for k,v in src.items():
        a=row.get(k,0)+v*factor
        if a:row[k]=a
        else:row.pop(k,None)


class _Basis:
    """Sparse elimination in exact arithmetic. Return actual dependencies."""
    def __init__(self):
        self.rows={}

    def _reduce(self,coeff):
        row={k:Fraction(v) for k,v in coeff.items() if v}
        why={}
        while row:
            p=min(row)
            if p not in self.rows:break
            other,uses=self.rows[p]
            fac=row[p]
            _add(row,other,-fac)
            _add(why,uses,-fac)
        return row,why

    def express(self,coeff):
        """Signed combination of independent controls, or None if underdetermined."""
        row,why=self._reduce(coeff)
        if row:return None
        return {k:-v for k,v in why.items()}

    def push(self,coeff,key=None,index=0):
        row,why=self._reduce(coeff)
        if row:
            if key is not None:
                p=min(row)
                fac=row[p]
                _add(why,{(key,index):1},1)
                self.rows[p]=({k:x/fac for k,x in row.items()},{k:x/fac for k,x in why.items()})
            return None
        return sorted({k[0] for k in why})


def _relations(rule,ns):
    if rule=='aligned' and len(ns)==2:
        yield dict(zip(ns,(-1,1)))
    elif rule=='midpoint' and len(ns)==3:
        yield dict(zip(ns,(1,-2,1)))
    elif rule=='uniform' and len(ns)>=3:
        for i in range(len(ns)-2):
            yield dict(zip(ns[i:i+3],(1,-2,1)))
    else:raise ValueError('支持同位、对称中点或等距孔列，须按顺序给出要素')


def solve(item):
    """Check existing controls first. Fill gaps in the nominated order.

    Axes are independent and must be expressed in a single local frame per
    direction. Renamed appearances of a feature must share a station ID.
    Pass only necessary dimensions, without raw stock internals. A reference
    never constrains the result. Missing directions are shown even if no
    candidate can cover them.
    """
    _need(isinstance(item,dict) and not set(item)-{'id','kind','axes','sizes','relations','given','candidates'},
          '未识别的定位核对字段')
    axes=item.get('axes',{})
    sizes=item.get('sizes',{})
    _need(isinstance(axes,dict) and isinstance(sizes,dict) and (axes or sizes),'缺少本件尺寸清单')
    owner={}
    value={}
    roots={}
    for axis,nodes in axes.items():
        _need(isinstance(nodes,dict) and len(nodes)>=2,'每方向至少需要两个站位')
        roots[_key(axis)]=next(iter(nodes))
        for key,x in nodes.items():
            _need(_key(key) not in value,'不同方向须分别命名站位')
            owner[key]=axis
            value[key]=_value(x)
    for key,x in sizes.items():
        _need(_key(key) not in value and _value(x)>0,'独立尺寸编号重复或数值无效')
        value[key]=_value(x)
    def linear(coef):
        return {k:v for k,v in coef.items() if k not in owner or k!=roots[owner[k]]}
    def measured(coef):
        return sum(value[k]*v for k,v in coef.items())
    seen=set()
    def records(group,fields):
        rows=item.get(group,[])
        _need(isinstance(rows,list),'请按优先次序给出尺寸项')
        for row in rows:
            _need(isinstance(row,dict) and not set(row)-({'id','nodes'}|fields),'未识别的尺寸或关系字段')
            name=_key(row['id'])
            _need(name not in seen,'尺寸或关系编号重复')
            seen.add(name)
            nodes=row['nodes']
            _need(isinstance(nodes,list) and all(_key(k) in value for k in nodes)
                  and len(set(nodes))==len(nodes),'要素缺失、重复或不在本件清单中')
            yield name,nodes,row
    def direction(nodes):
        _need(all(k in owner for k in nodes) and len({owner[k] for k in nodes})==1,
              '不可跨测量方向或用独立尺寸作定位端点')
    basis=_Basis()
    issues=[]
    findings=[]
    def flag(what,key,**fields):
        if what not in issues:issues.append(what)
        findings.append(dict(status=what,id=key,**fields))
    for key,nodes,r in records('relations',{'rule','confirmed','shown'}):
        direction(nodes)
        eqs=list(_relations(r['rule'],nodes))
        valid=_boolean(r,'confirmed')
        shown=_boolean(r,'shown')
        # Equal pitches must also be nonzero. Do not let accumulated model
        # noise authorize suppression of a control.
        if any(measured(e) for e in eqs) or (r['rule']!='aligned' and value[nodes[0]]==value[nodes[1]]):
            flag('geometry_conflict',key)
        elif not valid or not shown:
            flag('unproven_relation',key)
        else:
            for j,e in enumerate(eqs):basis.push(linear(e),key,j)
    n=len(value)-len(axes)-len(basis.rows)
    def expression(ns):
        if len(ns)==1 and ns[0] in sizes:return {ns[0]:1}
        direction(ns)
        _need(len(ns)==2,'尺寸需指定一个独立量或同向两端')
        return dict(zip(ns,(-1,1)))
    refs=[]
    controls=[]
    for key,ns,r in records('given',{'value','reference','protected'}):
        e=expression(ns)
        v=abs(measured(e))
        ref=_boolean(r,'reference')
        must=_boolean(r,'protected')
        _need(not (ref and must),'参考尺寸不能同时作为控制尺寸')
        if not v or v!=_value(r['value']):
            flag('model_mismatch',key,expected=float(v))
            continue
        if ref:refs.append((key,linear(e)))
        else:controls.append((key,linear(e),must))
    for key,e,must in sorted(controls,key=lambda row:not row[2]):
        via=basis.push(e,key)
        if via is not None:flag('dependent_control' if must else 'redundant_dimension',key,via=via)
    missing=len(value)-len(axes)-len(basis.rows)
    add=[]
    skipped=[]
    for key,ns,r in records('candidates',set()):
        e=expression(ns)
        v=abs(measured(e))
        if not v:
            flag('zero_span',key)
            continue
        via=basis.push(linear(e),key)
        if via is None:add.append(dict(id=key,nodes=ns,value=float(v)))
        else:skipped.append(dict(id=key,via=via))
    for key,e in refs:
        if basis.push(e) is None:flag('unconnected_reference',key)
    gaps=[]
    for k in value:
        if k in owner and roots[owner[k]]==k:continue
        if basis.push({k:1}) is None:
            if k in owner:gaps.append(dict(axis=owner[k],origin=roots[owner[k]],station=k))
            else:gaps.append(dict(size=k))
    remaining=missing-len(add)
    if remaining:issues.append('incomplete_dimensions')
    return dict(required=n,missing_before=missing,proposed=add,skipped=skipped,remaining=remaining,
                unresolved=gaps,findings=findings,issues=issues)
