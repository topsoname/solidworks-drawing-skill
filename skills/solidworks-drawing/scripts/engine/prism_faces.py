"""Read regular hexagon/square profiles in the assembled frame.

Determine the projected longitudinal flats at one station, excluding
edge-on faces. An internal polygon assumes the centre plane has opened
it. Visibility through neighbouring parts still needs the full assembly.
"""
from math import atan2, cos, pi, sin, degrees, isfinite
from projection_intervals import number,xy
from step_sight import AXES
from section_planes import sections

_EPS=1.e-5


def measures(sides,given):
    """Convert one explicit nominal length. Never backsolve from a measured picture."""
    if (type(sides)!=int or sides not in (4,6) or not isinstance(given,dict)
            or len(given)!=1 or set(given)-{'side','across_flats','across_corners'}):
        raise ValueError('正方形或正六边形只给一个明注的边长、对边宽或对角宽')
    key,value=next(iter(given.items()))
    value=number(value)
    if value<=0:raise ValueError('正多边形尺寸须为正')
    k=pi/sides
    ratios=dict(side=sin(k),across_flats=cos(k),across_corners=1.)
    diameter=number(value/ratios[key])
    out={k:v*diameter for k,v in ratios.items()}
    out[key]=value
    return out


def _profile(loop,n):
    edges=loop.get('edges',[])
    if not edges or any('radius' in e for e in edges):return
    vertices=[complex(*e['a']) for e in edges]
    keep=[]
    for j,b in enumerate(vertices):
        d=b-vertices[j-1]
        e=vertices[(j+1)%len(vertices)]-b
        if min(abs(d),abs(e))<=_EPS:return
        if abs(d/abs(d)-e/abs(e))>1.e-7:keep.append(b)
    if len(keep)!=n:return
    origin=sum(keep)/n
    p=[a-origin for a in keep]
    r=abs(p[0])
    if not isfinite(r) or r<=_EPS:return
    z=complex(cos(2*pi/n),sin(2*pi/n))
    if not any(all(abs(a-p[j-1]*t)<=_EPS for j,a in enumerate(p)) for t in (z,z.conjugate())):
        return
    return origin,p,r


def _inspect(view,end,profile,spec):
    origin,p,r=profile
    n=len(p)
    camera=AXES[view][2]
    e,f,_=AXES[end]
    if abs(e)==abs(camera):
        eye=1. if e==camera else -1.
    else:
        eye=1j if f==camera else -1j
    if spec['profile']=='socket':eye=-eye
    # X or Y on the actual longitudinal view is across the prism.
    v=next(i for i in AXES[view][:2] if abs(i) in (abs(e),abs(f)))
    across=(1. if v==e else -1.) if abs(v)==abs(e) else (1j if v==f else -1j)
    intervals=[]
    for i,a in enumerate(p):
        b=p[i-1]
        x,y=sorted((q*across.conjugate()).real for q in (a,b))
        if ((a+b)*eye.conjugate()).real>_EPS and y-x>_EPS:
            intervals.append([x,y])
    intervals.sort()
    widths=[y-x for x,y in intervals]
    symmetric=all(abs(x-y)<=_EPS for x,y in zip(widths,reversed(widths)))
    root=(p[0]+p[1])*eye.conjugate()
    turn=360./n
    # A flat-on hexagon gives three bands; a flat-on square gives one.
    # A corner facing the eye interchanges those choices.
    offset=0. if spec['count']==(3 if n==6 else 1) else turn*.5
    angle=(offset-degrees(atan2(root.imag,root.real))+turn*.5)%turn-turn*.5
    ok=len(intervals)==spec['count'] and (not spec.get('symmetric') or symmetric)
    result=dict(status='agrees' if ok else 'disagrees',center=[origin.real,origin.imag],
                across_flats_mm=2*r*cos(pi/n),projected_widths_mm=widths,
                projected_count=len(widths),symmetric_projection=symmetric,
                transverse_axis='x' if v==AXES[view][0] else 'y')
    if not ok:result['profile_turn_deg']=round(angle,9)
    if 'given' in spec:
        key=next(iter(spec['given']))
        wanted=measures(n,spec['given'])
        actual=measures(n,dict(across_corners=2*r))
        delta=actual[key]-wanted[key]
        result.update(expected_mm=wanted,actual_mm=actual,
                      dimension_deviation_mm=delta,size_matches=abs(delta)<=_EPS)
        if not result['size_matches']:result['status']='disagrees'
    return result


def facets(solid,view,requests):
    if not isinstance(requests,list):raise ValueError('逐站核对棱柱')
    ids=set()
    rows=[]
    cache={}
    for spec in requests:
        required={'id','from_view','at','sides','profile','count'}
        if (not isinstance(spec,dict) or not required<=set(spec) or
                set(spec)-required-{'center','symmetric','given'}):
            raise ValueError('缺少端视方向、轴向位置、正多边形或应见面数')
        name,end=spec['id'],spec['from_view']
        if not isinstance(name,str) or not name.strip() or name in ids:raise ValueError('棱柱核对编号重复或无效')
        ids.add(name)
        if (not isinstance(end,str) or end not in AXES or
                abs(AXES[view][2])==abs(AXES[end][2])):
            raise ValueError('端视和侧向观察的方向必须正交')
        n=spec['sides']
        if (type(n)!=int or n not in (4,6) or type(spec['count'])!=int or
                n//2-spec['count'] not in (0,1) or spec['profile'] not in ('outer','socket')
                or type(spec.get('symmetric',False))!=bool):
            raise ValueError('检查方形或六角、外形或内孔及其可见面数')
        if 'given' in spec:measures(n,spec['given'])
        station=number(spec['at'])
        target=complex(*xy(spec['center'])) if 'center' in spec else None
        if (end,station) not in cache:
            section,=sections(solid,end,[dict(id='profile',kind='break',at=station)])
            cache[end,station]=section
        section=cache[end,station]
        found=[]
        for region in section['regions']:
            loops=[region['outer']] if spec['profile']=='outer' else region['openings']
            for loop in loops:
                row=_profile(loop,n)
                if row and (target is None or abs(row[0]-target)<_EPS):
                    found.append(row)
        row=dict(spec,kind='facets')
        if len(found)==1:row.update(_inspect(view,end,found[0],spec))
        else:
            row.update(status='unresolved',reason=section.get('reason','检查取样处的倒角、缺口及截面唯一性'))
        rows.append(row)
    return rows
