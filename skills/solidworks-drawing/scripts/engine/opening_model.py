"""Compare a nominated set of dimensioned wall projections with one STEP.

The front, side and axial coordinates must already use the model origin
and signs. Include the entire through-opening population between the
specified levels, not just the bodies which agree with the expected size.
"""
from math import hypot
from opening_views import _read, _pair
from dimension_evidence import check


def inspect_model(spec,model,order='xyz'):
    from slot_features import find
    from turret_physical_bores import build_holes
    if (not isinstance(order,str) or sorted(order)!=list('xyz') or not isinstance(spec,dict)
            or spec.get('kind')!='opening_views' or 'observed' in spec):
        raise ValueError('按模型正向给出三个坐标轴顺序，实测孔口由实体提供')
    i,j,k=['xyz'.index(c) for c in order]
    x,y=(_read(spec[v]) for v in ('front','side'))
    bands={r[2] for r in x+y}
    ff={f['j']:f for f in model['faces']}
    measured=[]
    consumed=set()
    review=[]
    for slot in find(ff,model['bores']):
        if slot['kind']!='obround' or not slot['through'] or slot['axis']!=k:continue
        a,b=slot['origins']
        dx,dy=abs(a[i]-b[i]),abs(a[j]-b[j])
        if min(dx,dy)>1.e-6:continue
        consumed.update(slot['ends'])
        lo,hi=slot['interval']
        if _pair((lo,hi),True) not in bands:continue
        measured.append(dict(id='slot/'+','.join(map(str,slot['ends'])),z=[lo,hi],
                     center=[round((a[t]+b[t])/2,7) for t in (i,j)],diameter=slot['width'],
                     end_pitch=slot['run'],axis='x' if dx>dy else 'y'))
    for r in build_holes(model)['solid_profiles']:
        if (r['kind']!='through' or not r.get('through') or not r.get('entry') or
                not r.get('other') or len(r['stages'])!=1 or consumed.intersection(r['faces'])):continue
        p,q=r['entry'],r['other']
        a,b=p['center'],q['center']
        if (p['diameter']!=q['diameter'] or hypot(a[i]-b[i],a[j]-b[j])>1.e-6 or
                abs(a[k]-b[k])<1.e-6 or abs(p['normal'][k])<1-1.e-9):continue
        consumed.update(r['faces'])
        span=sorted([a[k],b[k]])
        if _pair(span,True) not in bands:continue
        measured.append(dict(id='hole/'+','.join(map(str,r['faces'])),z=span,
                        center=[a[i],a[j]],diameter=p['diameter']))
    for f in ff.values():
        if f['j'] in consumed or f['code'][0]!=4002 or not f.get('rev'):continue
        p=f['props']
        if abs(p[k+3])<hypot(*p[3:6])*(1-1.e-9):continue
        bb=f['code'][2]
        a,b=bb[k],bb[k+3]
        if any(max(a,float(u))<min(b,float(v)) for u,v in bands):
            # Do not use a blind or partly resolved cylinder as evidence of
            # a second through passage, even if a centre and width coincide.
            review.append(dict(face=f['j'],center=[p[i],p[j]],z=[a,b],diameter=2*p[6]))
    result=check(dict(spec,observed=measured))
    result.update(measured=measured,order=order)
    if review:
        result['other_walls']=review
        result['issues'].append('confirm_other_wall_ends')
    return result


def solve(job,folder):
    from step_preflight import geometry
    if (set(job)-{'model','opening_views','order'} or not isinstance(job.get('model'),str)
            or not job['model'].strip()):raise ValueError('给单个 STEP 路径和两向孔壁投影')
    result=inspect_model(job['opening_views'],geometry(folder/job['model']),job.get('order','xyz'))
    if result['issues']:
        from drawing_triage import build
        report=dict(evidence=[dict(result)],issues=[('evidence',result['id'],result['issues'])])
        result['review']=build(({},{}),report,stage='assembly')
    return result
