"""A longitudinal rod with a bushed transverse eye at a single end.

The bore, annular insert and intact shank are geometric witnesses in the
same assembly frame. Do not hatch a whole spindle merely to show its end.
"""
from math import pi
from section_planes import AXES,_bounds,_interval
from shaft_crossing import _axis,_cylinders,_obstacles
from axial_verify import _common
from projection_intervals import number

_T=2.e-5
_BUSH={'sleeve','bush','hollow_shaft','spacer'}
_ROD={'solid_rod','solid_shaft','solid_handle'}


def _tool(axis,p,r,a,b):
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    t=list(p)
    t[axis]=a
    n=[0.,0.,0.]
    n[axis]=1.
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*t),gp_Dir(*n)),r,b-a).Shape()


def _coax(p,q,k):
    return all(abs(a-b)<_T for j,(a,b) in enumerate(zip(p,q)) if j!=k)


def _fill(body,k,p,r,a,b):
    return _common(body,_tool(k,p,r,a,b))/(pi*r*r*(b-a))


def _seat(host,insert,cross,p,r,interval):
    a,b=interval
    if b-a<.01 or r<.05:
        return 'eye_below_resolution'
    # A matching side patch is not necessarily a full through seat.
    lo,hi=_bounds(host)
    if _common(host,_tool(cross,p,r-.0001,lo[cross]-.1,hi[cross]+.1))>1.e-7:
        return 'eye_not_through'
    if _common(host,insert)>1.e-7:
        return 'eye_material_overlap'
    # Test thin cylindrical layers both outside and inside the nominal bore.
    d=min(.005,r/1000.)
    a+=.0001
    b-=.0001
    for body,x,y in [(host,r,r+d),(insert,r-d,r)]:
        shell=_common(body,_tool(cross,p,y,a,b))-_common(body,_tool(cross,p,x,a,b))
        if abs(shell/(pi*(y-x)*(y+x)*(b-a))-1.)>2.e-5:
            return 'incomplete_cylindrical_wall'
    if not any(_coax(c,p,cross) and u<=a and v>=b and d<q<r-d
               for c,q,(u,v) in _cylinders(insert,cross,True)):
        return 'insert_bore_not_confirmed'
    return None


def _land(solid,axis,origin,x,r,sign):
    """Limit the wave to actual solid material, clear of fillets and holes."""
    found=[]
    for p,radius,interval in _cylinders(solid,axis,False):
        if not _coax(p,origin,axis):
            continue
        low,high=sorted(sign*(z-x) for z in interval)
        if low<=r+_T or high-low<.3:
            continue
        found.append((low,high,radius))
    if not found:
        return
    lo,hi,rad=min(found)
    if rad<.05 or lo>4*r:
        return
    a=lo+min((hi-lo)*.15,.24*rad)
    b=a+min((hi-lo)*.45,.65*rad)
    if b-a<.25:
        return
    band=sorted((x+sign*a,x+sign*b))
    if abs(_fill(solid,axis,origin,rad,*band)-1.)>1.e-7:
        return
    return band,rad


def _ends(item,bodies,out):
    roles=item['roles']
    sleeves=[k for k in out['sectioned'] if
             (roles[k]['role'] if isinstance(roles[k],dict) else roles[k]) in _BUSH]
    if not sleeves:
        return
    view=out['view']
    axes=AXES[view]
    depth=abs(axes[2])-1
    for host in out['whole']:
        role=roles.get(host)
        if not isinstance(role,dict) or role.get('role') not in _ROD:
            continue
        k=_axis(role['direction'])
        if k is None or k==depth:
            continue
        origin=role['point']
        cross=3-depth-k
        n=int(abs(axes[1])==k+1)
        bounds=_bounds(bodies[host])
        axial=_interval(bounds,k+1)
        for p,r,interval in _cylinders(bodies[host],cross,True):
            if not interval[0]+_T<origin[cross]<interval[1]-_T:
                continue
            x=p[k]
            ends=[abs(x-z) for z in axial]
            if not r+_T<min(ends)<=3*r or max(ends)<=3*r:
                continue
            sign=1 if ends[0]<ends[1] else -1
            for key in sleeves:
                if not any(_coax(c,p,cross) and abs(r-r2)<_T and
                           a<=interval[0]+_T and b>=interval[1]-_T
                           for c,r2,(a,b) in _cylinders(bodies[key],cross,False)):
                    continue
                row=dict(host=host,insert=key,status='review',station_mm=x,
                         bore_mm=2*r,shaft_axis='XYZ'[k],axis_in_view=n)
                if max(abs(p[depth]-out['at']),abs(origin[depth]-out['at']))>_T:
                    yield dict(row,reason='eye_off_cut')
                    continue
                try:
                    issue=_seat(bodies[host],bodies[key],cross,p,r,interval)
                    if issue:
                        yield dict(row,reason=issue)
                        continue
                    band=_land(bodies[host],k,origin,x,r,sign)
                except RuntimeError:
                    yield dict(row,reason='eye_intersection_unresolved')
                    continue
                if not band:
                    yield dict(row,reason='no_intact_shank_at_eye')
                    continue
                station,radius=band
                direction=1 if axes[n]>0 else -1
                interval_uv=sorted(direction*t for t in station)
                side=(('left','right'),('bottom','top'))[n][int(sign*direction<0)]
                yield dict(row,status='matched',shank_mm=2*radius,
                           spec=dict(side=side,at=out['at'],band=interval_uv))


def attach(item,bodies,out):
    if not out['sectioned'] or not out['whole']:
        return
    rows=list(_ends(item,bodies,out))
    if not rows:
        return
    out['eye_seats']=rows
    for row in rows:
        host=row['host']
        if sum(q['host']==host for q in rows)!=1 or any(
                q['host']==host for q in out.get('cross_rods',[])):
            row.update(status='review',reason='multiple_rod_windows')
        if row['status']!='matched':
            out['issues'].append(host+'/'+row['insert']+':'+row['reason'])
            continue
        tag='eye/'+row['insert']
        if host not in out['local']:
            out['local'][host]=[]
            out['issues'].append(host+':local_reveal')
        if tag not in out['local'][host]:
            out['local'][host].append(tag)
        record=next(q for q in out['parts'] if q['name']==host)
        record.update(mode='local',reason='bushed_eye',reveal=list(out['local'][host]))


def prepare_window(item,bodies,host,insert):
    """Return registered scenes with identical other members for common HLR."""
    from section_members import prepare
    from section_linework import _retain
    from section_break import _prepare
    out,scene=prepare(item,bodies)
    rows=[p for p in out.get('eye_seats',[]) if (p['host'],p['insert'])==(host,insert)]
    if not scene or len(rows)!=1 or rows[0]['status']!='matched':
        raise ValueError('须有端部横通孔、配合套筒及完整圆柱杆身')
    row=rows[0]
    v=out['view']
    at=out['at']
    body=bodies[host]
    result,regions,_,opened,kept=_prepare(body,v,row['spec'])
    if result['status']!='resolved' or len(result['draw'])!=1:
        raise ValueError('剖界须连续穿过完整杆身')
    n=row['axis_in_view']
    extent=_interval(_bounds(body),AXES[v][1-n])
    low,high=_interval(_bounds(body),AXES[v][n])
    a,b=row['spec']['band']
    if result['side'] in ('left','bottom'):
        high=b
    else:
        low=a
    block=dict(extent=extent,span=(low,high),margin=0.)
    if list(_obstacles(scene,row,v,at,block)):
        raise ValueError('杆端局部剖前方另有遮挡')
    wave=result['draw'][0]
    if abs(wave[-1][1-n]-wave[0][1-n]-row['shank_mm'])>_T:
        raise ValueError('拟定波浪线未落在轴颈两侧轮廓')
    data=dict(row,view=v,at=at,wave=wave,regions=regions,opened=opened,kept=kept)
    inner=dict(scene)
    inner[host]=_retain(body,v,at,_bounds(body))
    return data,scene,inner


def window_paths(data,scale=1.):
    """Paths in local sheet mm. Clip both the lining and its HLR to 'inside'."""
    from section_break import _polyline, _ring
    s=number(scale)
    if not .0001<=s<=1000.:
        raise ValueError('检查练习图比例')
    return dict(inside=_polyline(data['opened'],s)+'Z',
                outside=_polyline(data['kept'],s)+'Z',wave=_polyline(data['wave'],s),
                material=[''.join(_ring(t,s) for t in [patch['outer'],*patch['openings']])
                          for patch in data['regions']])
