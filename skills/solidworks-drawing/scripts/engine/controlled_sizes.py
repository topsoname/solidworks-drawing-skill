"""Match approved size controls against native records, including after reopen."""
from decimal import Decimal
from math import isfinite
from association_guard import require
from size_limits import specification


def limits(item):
    """Record only explicit controls. Moving a dimension does not assign one."""
    spec=item.get('spec',{})
    if not any(s in spec for s in ('tol','fit','reference')):return
    typ={'d':6,'r':5,'v':12,'h':11,'a':2}[item['axis']]
    tc,lo,hi,fit,_=specification(spec,typ)
    active=('tol' in spec or 'fit' in spec)
    result=dict(nominal_mm=item['value'],axis=item['axis'])
    if active:
        result['type']=tc
        if tc in (2,4,8):result.update(low=lo,high=hi,fit=list(fit) if fit else None)
    if 'reference' in spec:result['par']=spec['reference']
    elif tc:result['par']=False
    return result


def register(entries,request,view,name):
    if entries is None or not request:return
    link=dict(request,binding=[view,name])
    existing=next((i for i in entries if i['binding']==link['binding']),None)
    require(existing is None or existing==link,'同一尺寸的受控要求不一致')
    if not existing:entries.append(link)


def member_for(proof,faces):
    """A diameter through a section can be either a shaft or a bore."""
    role=proof['role']
    require(role in ('journal','diameter','section_diameter','through'),
            '被测要素不是已核实的内孔或轴径')
    ids=proof['faces'] if role=='section_diameter' else [proof['face']]
    require(ids and all(i in faces and faces[i]['code'][0]==4002 and
                        type(faces[i].get('rev')) is bool for i in ids),
            '实体要求缺少真实圆柱面')
    sides={faces[i]['rev'] for i in ids}
    require(len(sides)==1,'剖视图直径的内外圆归属不一致')
    inner=sides.pop()
    require(role=='section_diameter' or inner==(role!='journal'),'孔轴加工要素与柱面朝向不符')
    return 'hole' if inner else 'shaft'


def boundaries(item,member,rows):
    """The same diameter can own several separate material conditions."""
    from material_limits import evaluate
    from geometric_frames import material_field
    spec=limits(item)
    require(member in ('shaft','hole') and spec and spec.get('type') in (2,4,8),
            '受控轴线缺少孔轴归属或直径上下偏差')
    nominal=Decimal(str(round(item['value'],8)))
    pair=[float(nominal+Decimal(str(spec[k]))) for k in ('low','high')]
    results=[]
    for i,(code,value,datums) in enumerate(rows):
        if not material_field(value)[1]:continue
        opts=dict(member=member,frame=[code,value,list(datums)],size_range=pair)
        calc=evaluate(opts)
        results.append(dict(row=i+1,framespec=opts['frame'],member=member,size_range=pair,
                            condition=calc['condition'],expected=calc['expected']))
    return results


def verify(records,entries):
    """Compare SI storage against dimension millimetres without trusting display text."""
    for q in entries:
        key=tuple(q['binding'])
        row=records.get(key)
        tag='/'.join(key)
        require(row and row.get('kind')==4,'原生受控尺寸丢失 '+tag)
        dim=row['dimension']
        factor=1000.
        typ={'d':6,'r':5,'v':2,'h':2,'a':2}[q['axis']]
        if typ==6 and dim['type']==5 and dim.get('diametric'): # SW can return a diametric display of an arc radius
            typ=5
            factor=2000.
        require(dim['type']==typ and not dim.get('hole') and
                abs(dim['value']*factor-q['nominal_mm'])<.001,'受控尺寸的类型或标称值改变 '+tag)
        if q['axis']=='r':require(not dim.get('diametric'),'半径被改作直径 '+tag)
        if 'par' in q:require(dim.get('par')==q['par'],'参考尺寸状态改变 '+tag)
        if 'type' not in q:continue
        tol=dim['tolerance']
        require(tol['type']==q['type'],'尺寸公差类型改变 '+tag)
        if q['type'] not in (2,4,8):continue
        require(tol.get('follow') and tol.get('fit')==q['fit'],'公差带、孔轴归属或字号改变 '+tag)
        for k in ('low','high'):
            if k=='low' and q['type']==4:continue
            x=tol.get(k)
            require(type(x) in (float,int) and isfinite(x) and abs(x*1000.-q[k])<.00001,
                    '尺寸偏差值或方向改变 '+tag)
