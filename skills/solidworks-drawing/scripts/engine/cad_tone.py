"""Hidden-surface monochrome underlay for local illustrated study sheets.

Geometry stays in CAD. Each face is triangulated on an independent copy.
The drawing layer may still use the exact CAD hidden-line solution.
"""
import base64
import math
import struct
import zlib


def _gray_png(pixels):
    """Transparent paper (index 255) hides none of the assembly paths."""
    n,m=pixels.shape
    def chunk(name,data):
        return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data))
    rows=b''.join(b'\0'+row.tobytes() for row in pixels)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',m,n,8,0,0,0,0))+
            chunk(b'tRNS',b'\0\xff')+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))


def _mesh(shape,deflection,sections):
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    from OCP.BRepLib import BRepLib_ToolTriangulatedShape
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    copy=BRepBuilderAPI_Copy(shape,False,False)
    local=copy.Shape()
    from OCP.Standard import Standard_Failure
    try:
        flags=[(copy.ModifiedShape(f),i+1) for i,(faces,_,_) in enumerate(sections) for f in faces]
    except (RuntimeError,Standard_Failure) as e:
        raise ValueError('剖切面不在当前装配实例内') from e
    seen=set()
    mesh=BRepMesh_IncrementalMesh(local,deflection,False,.18,True)
    if not mesh.IsDone():raise ValueError('曲面三角化未完成')
    exp=TopExp_Explorer(local,TopAbs_FACE)
    while exp.More():
        face=TopoDS.Face(exp.Current())
        exp.Next()
        location=TopLoc_Location()
        tris=BRep_Tool.Triangulation_s(face,location)
        if tris is None or tris.NbTriangles()<1:raise ValueError('存在未生成网格的面')
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(face,tris)
        t=location.Transformation()
        v=range(1,tris.NbNodes()+1)
        xyz=np.array([tris.Node(j).Transformed(t).Coord() for j in v])
        n=np.array([tris.Normal(j).Transformed(t).Coord() for j in v])
        if face.Orientation()==TopAbs_REVERSED:n*=-1
        indices=np.array([tris.Triangle(j).Get() for j in range(1,tris.NbTriangles()+1)])-1
        owners=[(j,i) for j,(f,i) in enumerate(flags) if f.IsSame(face)]
        if len(owners)>1:raise ValueError('同一个剖切面有多重归属')
        owner=0
        if owners:
            j,owner=owners[0]
            seen.add(j)
        yield xyz,n,indices,owner
    if len(seen)!=len(flags):raise ValueError('剖切面未匹配到实体')


def _tone(normals):
    # screen space. A soft key, upper sky fill and a rim to separate cylinders.
    import numpy as np
    x,y,z=normals.T
    key=np.maximum(0,-.37*x-.78*y+.48*z)
    rim=np.maximum(0,.8*x-.33*y-.50*z)
    return np.clip(124+key*97+rim*49-17*y+11*(1-np.abs(z)),75,249)


def _fill(a,b,c,pixels,depth,labels=None,owner=0):
    import numpy as np
    h,w=depth.shape
    x,y,z,i=a
    u,v,t,j=b-a
    r,s,q,k=c-a
    det=u*s-v*r
    if abs(det)<1.e-10:return
    x1=max(0,math.ceil(min(x,b[0],c[0])-.000001))
    y1=max(0,math.ceil(min(y,b[1],c[1])-.000001))
    x2=min(w,int(math.floor(max(x,b[0],c[0])+.000001))+1)
    y2=min(h,int(math.floor(max(y,b[1],c[1])+.000001))+1)
    if x1>=x2 or y1>=y2:return
    # Bound temporary arrays even for one large plane.
    X=np.arange(x1,x2)-x
    step=max(1,180000//(x2-x1))
    for yy in range(y1,y2,step):
        yy2=min(yy+step,y2)
        Y=np.arange(yy,yy2)[:,None]-y
        p=(X*s-Y*r)/det
        l=(Y*u-X*v)/det
        old=depth[yy:yy2,x1:x2]
        active=(p>=-1.e-8)&(l>=-1.e-8)&(p+l<=1+1.e-8)
        zz=z+p*t+l*q
        active&=zz>old
        old[active]=zz[active]
        if labels is not None:labels[yy:yy2,x1:x2][active]=owner
        pixels[yy:yy2,x1:x2][active]=i+p[active]*j+l[active]*k


def _basis(eye,right):
    import numpy as np
    def unit(vec):
        v=np.array(vec,dtype=float)
        if v.shape!=(3,) or not np.isfinite(v).all() or np.linalg.norm(v)<1.e-12:
            raise ValueError('观察向量无效')
        return v/np.linalg.norm(v)
    z,x=unit(eye),unit(right)
    if abs(z@x)>1.e-7:raise ValueError('观察与图面横向须垂直')
    return np.stack((x,np.cross(x,z),z),axis=1)


def raster(shape,eye,right,origin,scale,mm,resolution=7,*,sections=()):
    """Return a uint8 matrix. Eye faces the viewer. Paper coordinates point down."""
    import numpy as np
    dims=np.asarray(mm,dtype=float)
    if (dims.shape!=(2,) or not np.isfinite(dims).all() or min(dims)<=0 or
            not math.isfinite(scale) or scale<=0 or not isinstance(resolution,int) or resolution<1):
        raise ValueError('图幅、比例和采样密度须为正数')
    start=np.array(origin,dtype=float)
    if start.shape!=(2,) or not np.isfinite(start).all():raise ValueError('图面原点无效')
    w,h=(math.ceil(f*resolution) for f in dims)
    if w*h>36000000:raise ValueError('请调低采样密度或缩小图幅')
    frame=_basis(eye,right)
    screen=np.array((w,h))/dims
    pixels=np.full((h,w),255,dtype=np.uint8)
    depth=np.full((h,w),-np.inf,dtype=float)
    if len(sections)>65535:raise ValueError('剖切区域过多')
    labels=np.zeros((h,w),dtype=np.uint16) if sections else None
    for xyz,n,ids,owner in _mesh(shape,.22/(scale*resolution),sections):
        coords=xyz@frame
        coords[:,:2]=(start+scale*coords[:,:2])*screen-.5
        light=_tone(n@frame)
        data=np.column_stack([coords,light])
        for a,b,c in data[ids]:_fill(a,b,c,pixels,depth,labels,owner)
    # Apply section lining only after removing hidden surfaces. An intact
    # bolt in front of the cut hides the hatching behind it.
    for i,(_,angle,gap) in enumerate(sections,1):
        if not math.isfinite(angle) or not math.isfinite(gap) or gap<.5:
            raise ValueError('剖面线角度或线距无效')
        a=math.radians(angle)
        y,x=np.nonzero(labels==i)
        t=((x+.5)*math.sin(a)/screen[0]+(y+.5)*math.cos(a)/screen[1])%gap
        amount=np.clip(.5+(.103-np.minimum(t,gap-t))*resolution,0,1)
        pixels[y,x]=241-182*amount
    if not (pixels<255).any():raise ValueError('当前图幅内未绘出实体')
    return pixels


def underlay(shape,eye,right,origin,scale,mm,resolution=7,*,sections=()):
    pixels=raster(shape,eye,right,origin,scale,mm,resolution,sections=sections)
    encoded=base64.b64encode(_gray_png(pixels)).decode('ascii')
    return (f'<image x="0" y="0" width="{float(mm[0])}" height="{float(mm[1])}" '
            f'preserveAspectRatio="none" href="data:image/png;base64,{encoded}"/>')
