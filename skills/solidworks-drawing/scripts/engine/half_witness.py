"""Single-arrow dimensions on a confirmed partial symmetric projection.

A printed size between two arrowheads ending at a centre is still an
ordinary location. A tail has no arrow and must cross the centre or
break. GB/T 4458.4-2003 §4.2.5. Use no length measured on the image.
"""
from fractions import Fraction
from dimension_coverage import _Basis
from projection_intervals import xy


def register(frame, positions, eps, issues):
    if (not isinstance(frame,dict) or set(frame)!={'center','pairs'}
            or not isinstance(frame['center'],str) or frame['center'] not in positions
            or not isinstance(frame['pairs'],list) or not frame['pairs']):
        raise ValueError('半图须确认对称轴和同一方向的实际成对站位')
    c=frame['center']
    partners={}
    spans=[]
    for pair in frame['pairs']:
        if (not isinstance(pair,(list,tuple)) or len(pair)!=2
                or any(not isinstance(k,str) or k not in positions or k in partners or k==c for k in pair)
                or pair[0]==pair[1]):
            raise ValueError('成对站位须独立、有实际依据且对应唯一')
        a,b=sorted(pair,key=positions.get)
        if min(positions[c]-positions[a],positions[b]-positions[c])<=2*eps:
            issues.append('symmetry_side')
        partners[a]=b
        partners[b]=a
        spans.append((positions[a],positions[b]))
    ordered=sorted(spans)
    if any(u-x<=2*eps or y-v<=2*eps for (x,y),(u,v) in zip(ordered,ordered[1:])):
        issues.append('symmetry_order')
    return c,partners


def opposite(stroke,tip,choices,projection,u,eps,frame,positions,record,issues):
    """The plain end of a shortened dimension is not another witness."""
    end=complex(*xy(stroke['tail']))
    record['tail']=[end.real,end.imag]
    if abs(((end-tip)*u).imag)>2*eps:
        issues.append('off_axis_tail')
    if not frame:
        issues.append('confirm_half_view')
        return
    center,partners=frame
    if len(choices)!=1:
        issues.append('ambiguous_tip' if choices else 'unsupported_tip')
        return
    a=choices[0]
    if a not in partners:
        issues.append('unpaired_tip')
        return
    b=partners[a]
    origin=positions[center]
    sign=1 if positions[a]<origin else -1
    reach=sign*((end*projection).real-origin)
    edge=0.
    if 'break_at' in stroke:
        edge=sign*((complex(*xy(stroke['break_at']))*projection).real-origin)
        if edge < -eps:issues.append('wrong_break_side')
    if reach<=max(0,edge)+eps:issues.append('tail_short')
    if reach>=sign*(positions[b]-origin)-eps:issues.append('tail_at_witness')
    record.update(center=center,opposite=b)
    return [a,b]


def reconcile(frame,edges,query,positions,out):
    """Reduce nominal measurements and proven midpoint equations exactly.

    A mirrored shoulder may be needed twice. A signed coefficient records
    this without fabricating another controlled value or doubling its tolerance.
    """
    if out['issues']:return
    center,partners=frame
    table=_Basis()
    spans={}
    def size(a,b):return {a:-1,b:1}
    def value(proof):
        return sum((v*spans[k] for (k,i),v in proof.items()),Fraction(0))
    for e in edges:
        if e.get('reference'):continue
        k=e['key']
        spans[k]=Fraction(str(e['value']))
        table.push(size(e['start'],e['end']),k)
    sources={}
    for a,b in partners.items():
        if positions[a]>=positions[b]:continue
        name='@'+a
        while name in spans:name='@'+name
        relation={a:1,center:-2,b:1}
        proof=table.express(relation)
        if proof is not None:
            if value(proof):
                out['issues'].append('symmetry_conflict')
                out.pop('expected',None)
                out.pop('path_mm',None)
                out['conflicting_pair']=[a,b]
                return
        else:
            table.push(relation,name)
            sources[name]=[a,b]
            spans[name]=Fraction(0)
    ordered=sorted(positions,key=positions.get)
    for i,a in enumerate(ordered):
        for b in ordered[i+1:]:
            proof=table.express(size(a,b))
            if proof is not None and value(proof)<=0:
                out['issues'].append('contradictory_order')
                out.pop('expected',None)
                out.pop('path_mm',None)
                return
    proof=table.express(size(*query))
    if proof is None:return
    factors={k:float(v) for (k,i),v in proof.items() if k not in sources}
    out['terms']=factors
    out['symmetry_used']=[sources[k] for k,i in proof if k in sources]
    if 'expected' not in out:
        out.update(expected=float(value(proof)),via=list(factors),nominal_only=True)
