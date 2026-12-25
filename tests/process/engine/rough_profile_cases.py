"""Artificial radial sections for CAD-independent process tests, in mm."""
from math import atan2, hypot, pi
from process_compare import geometry_signature


def solid(points, rounds=None, *, axis=0, offset=(0,0,0)):
    """Walk the boundary once with material on the right, including the bore."""
    rounds=rounds or {}
    faces=[]
    rings=[]
    volume=0.
    basis=[0,0,0]
    basis[axis]=1

    def xyz(x,dr=0):
        return [t+(x if i==axis else dr) for i,t in enumerate(offset)]

    for j,((x,r),(z,s)) in enumerate(zip(points,points[1:])):
        length=abs(z-x)
        rev=z<x
        if x==z:
            kind=4001
            area=pi*abs(s*s-r*r)
            props=[q if r>s else -q for q in basis]
            dv=0
        elif j in rounds:
            kind=4005
            c,m=rounds[j]
            assert length==abs(r-s)
            sign=1 if m==min(r,s) else -1
            props=xyz(c)+[1000*q for q in basis]+[m,length]
            # Rotate a quadrant of a disk added to/subtracted from a rectangle.
            quadrant=pi*length**2/4
            centroid=m+sign*4*length/(3*pi)
            dv=pi*m*m*length+sign*2*pi*centroid*quadrant
            area=pi**2*length*(m+sign*2*length/pi)
            rev=(sign==1)==rev
        else:
            kind=4002 if r==s else 4003
            d=1 if (z-x)*(s-r)<0 else -1
            props=xyz(x)+[1000*q*d for q in basis]+[r]
            if kind==4003:
                props.append(1000*atan2(abs(s-r),length))
            area=pi*(s+r)*hypot(length,s-r)
            dv=pi*length*((r+s)**2-r*s)/3
        volume+=dv if z>=x else -dv
        bounds=xyz(min(x,z),-max(r,s))+xyz(max(x,z),max(r,s))
        faces.append(dict(j=j,code=[kind,area,bounds],props=props,rev=rev))

    through=points[0]==points[-1]
    assert through or (points[0][1]==points[-1][1]==0)
    for i,(x,r) in enumerate(points[:-1]):
        if r==0:
            continue
        pair=[faces[i-1],faces[i]]
        rings.append(dict(center=xyz(x),diameter=2*r,normal=basis,sweep=360.,
                          supports=[geometry_signature([f]) for f in pair],
                          circumference_mm=2*r*pi,faces=geometry_signature(pair)))
    return dict(solid_count=1,faces=faces,section_rings=dict(
        area_mm2=sum(f['code'][1] for f in faces),volume_mm3=volume,edges=rings))


def twin(width=14,**kwargs):
    x=14+width
    return solid([(0,0),(0,20),(12,20),(14,22),(14,29),
                  (x,29),(x,22),(x+2,20),(x+42,20),(x+42,0)],
                 {2:(12,22),6:(x+2,22)},**kwargs)


def blind(**kwargs):
    # A real depth of 11. Root tangent at 9. Opposite face has a different station.
    return solid([(11,0),(11,9),(9,11),(0,11),(0,15),(10,15),
                  (12,17),(12,23),(25,23),(25,0)],{1:(9,9),5:(10,17)},**kwargs)


def stair(**kwargs):
    return solid([(0,0),(0,15),(16,15),(18,17),(18,21),(27,21),(29,23),
                  (29,30),(44,30),(44,0)],{2:(16,17),5:(27,23)},**kwargs)


def groove(**kwargs):
    return solid([(0,0),(0,22),(17,22),(17,16),(19,14),(24,14),
                  (26,16),(26,22),(41,22),(41,0)],{3:(19,16),5:(24,16)},**kwargs)


def sleeve(**kwargs):
    return solid([(0,10),(0,20),(36,20),(36,16),(34,14),
                  (30,14),(28,12),(28,10),(0,10)],{5:(30,12)},**kwargs)
