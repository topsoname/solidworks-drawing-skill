"""One conical pin in a set of registered bores. Distances in mm.

Each member must seat the *same* pin at the *same* translation. A fit
alone cannot tell whether both bores and the pin were modelled backwards.
Direction needs a separate feature or an explicit drawing requirement.
"""
from axial_stack import _name, _q, _value
from section_scope import direction, vector, product
from taper_seat import _section, _seat, EPS


def _requirements(item):
    end=item.get('narrow_at')
    if end not in (None,'start','end'):
        raise ValueError('小端方向须为有向轴的 start 或 end')
    bores=item['bores']
    if not isinstance(bores,dict) or not bores:raise ValueError('逐件列出需要共同定位的锥孔')
    for k in bores:_name(k)
    return bores,end


def _combine(rows,targets):
    r=dict(seats=rows,issues=[])
    shifts=[]
    ends=set()
    for name,row in rows.items():
        r['issues'].extend(name+':'+s for s in row['issues'])
        if 'shift_mm' in row:
            shifts.append(row['shift_mm'])
            ends.add('end' if row['signed_taper']<0 else 'start')
    if not targets:r['issues'].append('confirm_small_end')
    if len(targets)>1:r['issues'].append('direction_evidence_conflict')
    if len(ends)>1:r['issues'].append('multiple_pin_surfaces')
    if len(ends)==1:
        actual=ends.pop()
        r['actual_narrow_at']=actual
        if targets-{actual}:r['issues'].append('small_end_reversed')
    if shifts:
        r['shift_spread_mm']=max(shifts)-min(shifts)
        if r['shift_spread_mm']>EPS:r['issues'].append('seat_positions_disagree')
    if not r['issues'] and len(shifts)==len(rows):r['shift_mm']=shifts[0]
    return r


def evaluate(item):
    """Each numeric bore denotes a single uninterrupted conical segment."""
    if set(item)-{'id','kind','narrow_at','pin','bores'}:raise ValueError('核对锥销及各段量取范围')
    bores,end=_requirements(item)
    pin=_section(item['pin'])
    rows={k:_seat(_section(v),pin) for k,v in bores.items()}
    return _combine(rows,{end} if end else set())


def _register(item,models,axis,z,bores,pin):
    from terminal_seat import _extrema
    w=item['witness']
    if (not isinstance(w,dict) or set(w)!={'part','side'} or
            w['side'] not in ('small','large') or _name(w['part']) not in models or
            w['part']==pin or w['part'] in bores):
        raise ValueError('方向参照须为独立件，指定它在小端侧还是大端侧')
    a,b=(x-z for x in _extrema(models[w['part']],axis))
    ref=dict(part=w['part'],span_mm=[a,b])
    if a>EPS or b<-EPS:
        ref['narrow_at']='end' if (a>EPS)==(w['side']=='small') else 'start'
    return ref


def inspect_solids(item,models):
    from axial_verify import _geometry,_common
    from taper_seat import inspect_solids as mate, _cones
    from terminal_seat import _translate
    from taper_geometry import _rate
    if not isinstance(item,dict) or item.get('kind')!='taper_pin' or set(item)-{
            'id','kind','axis','origin','ratio','narrow_at','witness','pin','bores'}:
        raise ValueError('核对锥销、配合孔和独立方向依据')
    bores,end=_requirements(item)
    pin=_name(item['pin'])
    if pin in bores or not set(bores).union({pin})<=set(models):
        raise ValueError('锥销和各配合件须给出独立的实体')
    uid=_name(item['id'])
    axis=direction(item['axis'])
    pt=vector(item['origin'])
    z=product(pt,axis)
    center=tuple(a-z*b for a,b in zip(pt,axis))
    ratio=_rate(item['ratio']) if 'ratio' in item else None
    for name,body in models.items():
        _name(name)
        _geometry(body)
    targets={end} if end else set()
    ref=None
    if 'witness' in item:
        ref=_register(item,models,axis,z,bores,pin)
        if 'narrow_at' in ref:targets.add(ref['narrow_at'])
    rows={}
    for name,stations in bores.items():
        if not isinstance(stations,list) or not stations:
            raise ValueError('每处支承给至少一个相对原点的截面位置')
        points=[_value(_q(x)) for x in stations]
        spec=dict(id=uid,kind='taper_seat',axis=axis,origin=pt,female=name,male=pin)
        if ratio:spec['ratio']=item['ratio']
        row=mate(spec,{k:models[k] for k in (name,pin)})
        rows[name]=row
        spans=[[a-z,b-z] for a,b in row.get('patch_spans_mm',())]
        row['relative_spans_mm']=spans
        missing=[x for x in points if not any(a+EPS<x<b-EPS for a,b in spans)]
        if missing:
            row['unseated_mm']=missing
            row['issues'].append('missing_pin_contact')
            row['trial_available']=False
    r=_combine(rows,targets)
    r.update(id=uid,kind='taper_pin',trial_available=False)
    if ref:
        r['witness']=ref
        if 'narrow_at' not in ref:r['issues'].append('witness_straddles_origin')
    # A compound or a stepped pin can supply several incompatible cones.
    cones=list(_cones(models[pin],axis,center,ratio,False,None))
    if cones:
        c=cones[0]
        if any(abs(u['t']-c['t'])>1.e-9 or abs(
                u['d']-c['d']-(u['a']-c['a'])*c['t'])>EPS for u in cones[1:]):
            r['issues'].append('different_pin_cones')
    if r['issues']:
        r.pop('shift_mm',None)
        return r
    shift=r['shift_mm']
    trial=_translate(models[pin],axis,shift)
    overlaps={k:_common(body,trial) for k,body in models.items() if k!=pin}
    r['trial_overlap_mm3']=overlaps
    r['issues'].extend('solid_overlap:'+k for k,v in overlaps.items() if v>EPS)
    if not r['issues']:
        r.update(translation_mm=[shift*d for d in axis],trial_available=True)
    return r
