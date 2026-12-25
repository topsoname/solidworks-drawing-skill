"""Construct different corner cuts compatible with the same two principal views.

Only infer positions from the common stations and the two visible profiles.
The style of a cut is deliberately not inferred. Each proposal must pass a
complete, bidirectional projection check with visible and hidden precedence.
"""
from math import dist
from projection_frame import AXES
from view_envelope import segments,check,_single


def _profile(v,row,box,axis,toward,eps):
    # Coordinates in the common direction and inward from the observed edge.
    frame=AXES[v][:2]
    j=next(i for i,f in enumerate(frame) if abs(f)==axis+1)
    w=abs(toward)-1
    outer=box[w][int(toward>0)]
    full=box[w][1]-box[w][0]
    def resolve(p):
        x=p[j]*(1 if frame[j]>0 else -1)
        y=p[1-j]*(1 if frame[1-j]>0 else -1)
        return x,(outer-y if toward>0 else y-outer)
    strokes=segments([dict(a=u,b=v,visible=True) for u,v in row['lines']['visible']])
    spans=[]
    for edge in strokes:
        a,b=sorted([resolve(edge[k]) for k in ('a','b')])
        if b[0]-a[0]<=eps:continue
        if any(max(abs(p[1]-f)for p in (a,b))<=eps for f in (0.,full)):continue
        if any(p[1]<=eps or p[1]>=full-eps for p in (a,b)):return
        spans.append((a,b))
    if not 2<=len(spans)<=14:return
    spans.sort()
    if (abs(spans[0][0][0]-box[axis][0])>eps or abs(spans[-1][1][0]-box[axis][1])>eps
            or any(dist(a[1],b[0])>eps for a,b in zip(spans,spans[1:]))):return
    return [spans[0][0],*[b for _,b in spans]]


def _cuts(box,axis,axes,profile,mode,eps):
    from OCP.gp import gp_Pnt,gp_Dir,gp_Vec,gp_Ax2
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import (BRepPrimAPI_MakePrism,BRepPrimAPI_MakeCone,
                                BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder)
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    low,high=zip(*box)
    shape=BRepPrimAPI_MakeBox(gp_Pnt(*low),gp_Pnt(*high)).Shape()
    sign=[1 if f<0 else -1 for f in axes]
    indexes=[abs(f)-1 for f in axes]
    def point(x,s,t,vector=False):
        p=[0.]*3
        p[axis]=x
        for i,u,y in zip(indexes,sign,(s,t)):
            p[i]=(0 if vector else box[i][int(u<0)])+u*y
        return gp_Vec(*p) if vector else gp_Pnt(*p)
    pad=1.+max(q[1] for q in profile)
    for (x,a),(y,b) in zip(profile,profile[1:]):
        delta=b-a
        if abs(delta)<eps:delta=0.
        if mode=='round':
            frame=gp_Ax2(point(x,0,0),gp_Dir(point(1,0,0,True)))
            tool=(BRepPrimAPI_MakeCone(frame,a,b,y-x) if delta else
                  BRepPrimAPI_MakeCylinder(frame,a,y-x)).Shape()
        else:
            # A planar chamfer or a moving square pocket with a flat bevel
            # on constant-depth bands. Overshoot the two exterior faces.
            step=mode=='stepped' and delta!=0
            poly=[(-pad,-pad),(a,-pad),(a,a),(-pad,a)] if step else [
                (-pad,-pad),(a+pad,-pad),(-pad,a+pad)]
            wires=BRepBuilderAPI_MakePolygon()
            for s,t in poly:wires.Add(point(x,s,t))
            wires.Close()
            face=BRepBuilderAPI_MakeFace(wires.Wire()).Face()
            tool=BRepPrimAPI_MakePrism(face,point(y-x,delta,delta if step else 0.,True)).Shape()
        op=BRepAlgoAPI_Cut(shape,tool)
        if not op.IsDone():raise ValueError('边角构造未形成有效实体')
        op.SimplifyResult(True,True)
        shape=op.Shape()
    return _single(shape)


def alternatives(rows,box,eps):
    from step_sight import _encode_edges
    if len(rows)!=2 or any(len(r['outline'])!=4 or r['lines'].get('hidden') for r in rows.values()):
        return []
    a,b=rows
    axes=(AXES[a][2],AXES[b][2])
    if abs(axes[0])==abs(axes[1]):return []
    axis=next(i for i in range(3) if (i+1) not in map(abs,axes))
    one=_profile(a,rows[a],box,axis,axes[1],eps)
    two=_profile(b,rows[b],box,axis,axes[0],eps)
    if (not one or not two or len(one)!=len(two) or
            any(dist(p,q)>eps for p,q in zip(one,two))):return []
    profile=[(round((u+x)/2,7),round((v+y)/2,7)) for (u,v),(x,y) in zip(one,two)]
    profile[0]=(box[axis][0],profile[0][1])
    profile[-1]=(box[axis][1],profile[-1][1])
    modes=['bevel','round']
    if any(abs(p[1]-q[1])<=eps for p,q in zip(profile,profile[1:])):modes.append('stepped')
    out=[]
    for mode in modes:
        try:
            shape=_cuts(box,axis,axes,profile,mode,eps)
            body=_encode_edges(shape)
            tests=check(body,rows,eps)
            if any(r['length'] for r in tests.values()):continue
        except (RuntimeError,ValueError):continue
        out.append(dict(corner=dict(type=mode,axis='XYZ'[axis],stations=profile),
                        shape=shape,body=body,checks=tests,discrepancy_mm=0.))
    return out
