"""Recognise a real transverse rod inside a longitudinally unsectioned member.

Only registered, orthogonal axes on the cutting plane are eligible. A
matching bore alone does not imply that a lever exists. Keep the shank
whole. When the cylindrical fit is unambiguous, supply a pair of local
patches and two separate HLR scenes for the workbook drawing.
"""
from math import pi
from section_planes import AXES, _objects, _bounds, _interval, _SIDE, _uv, sections
from section_scope import direction
from axial_verify import _common

_E=2.e-5
_HOST={'solid_shaft','solid_rod','screw','stud','bolt','pin','solid_handle'}
_ROD={'solid_rod','pin','solid_shaft','solid_handle'}


def _axis(d):
    a=direction(d)
    for i in range(3):
        if all(j==i or abs(x)<1.e-9 for j,x in enumerate(a)):return i


def _cylinders(body,axis,internal):
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Cylinder
    for f in _objects(body,TopAbs_FACE):
        surf=BRepAdaptor_Surface(TopoDS.Face(f))
        if surf.GetType()!=GeomAbs_Cylinder:continue
        c=surf.Cylinder()
        if _axis(c.Axis().Direction().Coord())!=axis:continue
        if ((f.Orientation()==TopAbs_REVERSED)==c.Position().Direct())!=internal:continue
        yield c.Location().Coord(),c.Radius(),_interval(_bounds(f),axis+1)


def _cut(body,view,at,axis,side=None,divider=None):
    request=dict(id='window',kind='full',at=at,shaft_axis='XYZ'[axis],
                 parent='U' if abs(AXES[view][2])!=3 else 'F')
    if side is not None:
        if side not in _SIDE or abs(AXES[view][_SIDE[side][0]])==axis+1:
            raise ValueError('局部剖只能取包含横杆的半侧，分界线须平行于主轴')
        request.update(kind='half',side=side,divider=divider)
    return sections(body,view,[request])[0]


def _rod(body,axis,origin,interval):
    """Check material over the complete journal width, including the core."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
    a,b=interval
    radii={round(r,8) for c,r,(lo,hi) in _cylinders(body,axis,False)
           if max(abs(x-y) for j,(x,y) in enumerate(zip(origin,c)) if j!=axis)<_E
           and hi>a+_E and lo<b-_E}
    if len(radii)!=1:return
    r=radii.pop()
    if r<=_E or b-a<=_E:return
    v=[0.,0.,0.]
    v[axis]=1.
    p=list(origin)
    p[axis]=a
    ref=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*v)),r,b-a).Shape()
    expected=pi*r*r*(b-a)
    if abs(_common(ref,body)-expected)>max(1.e-8,expected*1.e-8):return
    return r


def _pairs(item,bodies,out):
    view=out['view']
    eye=abs(AXES[view][2])-1
    roles=item['roles']
    whole={k:roles[k] for k in out['whole']
           if isinstance(roles.get(k),dict) and roles[k]['role'] in _HOST}
    axes={k:_axis(r['direction']) for k,r in whole.items()}
    boxes={k:_bounds(bodies[k]) for k in whole}
    for host,role in whole.items():
        shaft=axes[host]
        if shaft is None or shaft==eye:continue
        cross=3-shaft-eye
        u=int(abs(AXES[view][0])!=shaft+1)
        q=role['point']
        lo,hi=boxes[host]
        possible=[]
        for rod,s in whole.items():
            if axes[rod]!=cross or s['role'] not in _ROD:continue
            p=s['point']
            a,b=boxes[rod]
            if (lo[shaft]<p[shaft]<hi[shaft] and a[cross]<q[cross]<b[cross]
                    and all(min(d,h)>max(c,g)+_E for c,d,g,h in zip(a,b,lo,hi))):
                possible.append(rod)
        if not possible:continue
        journal=list(_cylinders(bodies[host],cross,True))
        if not journal:continue
        plane=None
        for rod in possible:
            p=whole[rod]['point']
            hit=[(c,r) for c,r,(i,j) in journal if i<q[cross]<j and
                 max(abs(c[k]-p[k]) for k in (shaft,eye))<_E]
            if not hit:continue
            row=dict(host=host,insert=rod,shaft_axis='XYZ'[shaft],cross_axis='XYZ'[cross],
                     station_mm=p[shaft],status='review')
            if plane is None:plane=_cut(bodies[host],view,out['at'],shaft)
            uv=_uv(q,view)
            targets=[m for m in plane.get('local_sections',[]) if m['kind']=='transverse' and
                     abs(m['station']-_uv(p,view)[u])<_E and
                     abs(m['origin'][1-u]-uv[1-u])<_E and
                     any(abs(r-m['radius'])<_E for c,r in hit)]
            if len(targets)!=1:
                yield dict(row,reason='unconfirmed_through_walls')
                continue
            target=targets[0]
            if max(abs(p[eye]-out['at']),abs(q[eye]-out['at']))>=_E:
                yield dict(row,reason='axes_off_cut')
                continue
            sign=1 if AXES[view][1-u]>0 else -1
            interval=sorted(sign*x for x in target['extent'])
            r=_rod(bodies[rod],cross,p,interval)
            if r is None:
                yield dict(row,reason='incomplete_or_nonuniform_insert')
            elif r>target['radius']+_E or _common(bodies[host],bodies[rod])>1.e-7:
                yield dict(row,reason='material_overlap')
            else:
                yield dict(row,status='matched',axis_in_view=u,divider=uv[1-u],
                           bore_mm=2*target['radius'],rod_mm=r*2,
                           extent_mm=interval,window=target)


def attach(item,bodies,out):
    """Identify visible tasks. Detecting a fit does not complete the drawing."""
    if len(out['whole'])<2:return
    pairs=list(_pairs(item,bodies,out))
    if not pairs:return
    for row in pairs:
        same=[p for p in pairs if p['host']==row['host'] and
              abs(p['station_mm']-row['station_mm'])<_E]
        if len(same)>1:row.update(status='review',reason='multiple_inserts')
    out['cross_rods']=pairs
    parts={r['name']:r for r in out['parts']}
    for row in pairs:
        host=row['host']
        key=host+'/'+row['insert']
        if row['status']!='matched':
            out['issues'].append(key+':'+row['reason'])
            continue
        if host not in out['local']:
            out['local'][host]=[]
            out['issues'].append(host+':local_reveal')
        tag='cross/'+row['insert']
        if tag not in out['local'][host]:out['local'][host].append(tag)
        parts[host].update(mode='local',reason='transverse_member',
                           reveal=list(out['local'][host]))


def _obstacles(scene,pair,view,at,band):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    # Only the near half can cover the new cut faces. Test occupied space
    # there, not the presence of a component somewhere behind the aperture.
    axial=pair['axis_in_view']
    x,y=band['extent']
    l,h=band['span']
    margin=band['margin']*1.2
    ranges=[(x,y)]
    ranges.insert(axial,(l-margin,h+margin))
    for k,body in scene.items():
        if k in (pair['host'],pair['insert']):continue
        low,high=map(list,_bounds(body))
        for d,(a,b) in zip(AXES[view][:2],ranges):
            i=abs(d)-1
            a,b=(a,b) if d>0 else (-b,-a)
            low[i],high[i]=max(low[i],a),min(high[i],b)
        d=AXES[view][2]
        i=abs(d)-1
        if d>0:low[i]=max(low[i],at)
        else:high[i]=min(high[i],at)
        if all(b-a>_E for a,b in zip(low,high)):
            box=BRepPrimAPI_MakeBox(gp_Pnt(*low),gp_Pnt(*high)).Shape()
            if _common(body,box)>1.e-7:yield k


def prepare_window(item,bodies,host,insert,*,side=None):
    """Return a verified clip, the original view and the inside-window scene.

    Project each scene as a unit. Reuse the original everywhere outside
    limits. Coordinates of limits/regions are signed model mm in the view.
    The optional side clips the reveal only, never the rest of the view.
    """
    from section_members import prepare
    from section_linework import _retain
    out,scene=prepare(item,bodies)
    pairs=[p for p in out.get('cross_rods',[]) if (p['host'],p['insert'])==(host,insert)]
    if not scene or len(pairs)!=1 or pairs[0]['status']!='matched':
        raise ValueError('须有通孔、完整横杆及唯一的同轴关系')
    pair=pairs[0]
    view=out['view']
    at=out['at']
    member=bodies[host]
    data=_cut(member,view,at,'XYZ'.index(pair['shaft_axis']),side,pair['divider'])
    bands=[m for m in data.get('local_sections',[]) if m['kind']=='transverse'
           and abs(m['station']-pair['window']['station'])<_E]
    if len(bands)!=1:raise ValueError('所选半侧找不到对应的横孔')
    band=bands[0]
    blocked=list(_obstacles(scene,pair,view,at,band))
    if blocked:raise ValueError('另有实例遮挡局部剖，先核实可见范围 '+', '.join(blocked))
    regions=[data['regions'][i] for i in band['patches']]
    result=dict(host=host,insert=insert,view=view,at=at,side=side,
                axis_in_view=pair['axis_in_view'],limits=band['limits'],
                regions=regions,area_mm2=sum(x['area_mm2'] for x in regions))
    inner=dict(scene)
    inner[host]=_retain(member,view,at,_bounds(member))
    return result,scene,inner


def window_paths(result,*,overhang=0.):
    """Unscaled local SVG paths for a study overlay, with SVG y down.

    First draw the original HLR. Use the clip path to replace that region
    by the inside-window scene, hatch the two patches and stroke only the
    waves. Draw centre marks last. Never outline a mask as a model edge.
    """
    from math import dist
    def xy(p):return f'{p[0]:.7f} {-p[1]:.7f}'
    def arc(r,ccw,b):
        return f'A{r:.7f} {r:.7f} 0 0 {int(not ccw)} '+xy(b)
    def trace(legs):
        text='M'+xy(legs[0][0])
        for a,m,b in legs:
            twice=(m[0]-a[0])*(b[1]-a[1])-(m[1]-a[1])*(b[0]-a[0])
            if not twice:raise ValueError('局部剖界退化')
            radius=dist(a,b)*dist(a,m)*dist(m,b)/(2*abs(twice))
            text+=arc(radius,twice>0,b)
        return text
    p=result['limits']
    left,right=trace(p[:2]),trace(p[2:])
    frames=[]
    for reg in result['regions']:
        edges=reg['outer']['edges']
        path='M'+xy(edges[0]['a'])
        for e in edges:
            if 'radius' in e:path+=arc(e['radius'],e['sweep_rad']>0,e['b'])
            else:path+='L'+xy(e['b'])
        frames.append(path+'Z')
    from projection_intervals import number
    pad=number(overhang)
    if pad<0:raise ValueError('剖界遮罩外伸量不能为负')
    def cap(i,j,side):
        # Clear the finite stroke weight of the original mouth, never
        # expand over the symmetry divider or change a hatch boundary.
        if not pad or (result['side'] and _SIDE[result['side']][1]!=side):return ''
        a,b=list(p[i][-1]),list(p[j][0])
        d=1-result['axis_in_view']
        a[d]+=side*pad
        b[d]+=side*pad
        return 'L'+xy(a)+'L'+xy(b)+'L'+xy(p[j][0])
    clip=left+cap(1,2,1)+'L'+right[1:]+cap(3,0,-1)+'Z'
    return dict(clip=clip,waves=left+right,patches=frames)
