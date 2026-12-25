"""Registered changes of projection plane. SVG positions are paper millimetres."""
from html import escape
from math import atan2, cos, dist, pi, sin

from folded_projection import _delta, _dot, _unit
from projection_fold import _move


def render(job,result):
    if result['issues']:return
    a,b=job['edge']
    pts=result['points_mm']
    p={k:(x,y) for k,(x,y,z) in pts.items()}
    f={k:(x,z) for k,(x,y,z) in pts.items()}
    one,two=result['first'],result['end']
    lines=[]
    markers=[]
    captions=[]
    arcs=[]
    def stroke(x,y,pen=1):
        if dist(x,y)>.00001:lines.append((x,y,pen))
    def axis(x,n,offset,name):
        u=(n[1],-n[0])
        a,b=min(_dot(q,u) for q in x)-6,max(_dot(q,u) for q in x)+6
        o=(offset*n[0],offset*n[1])
        stroke(_move(o,u,a),_move(o,u,b),2)
        markers.append((_move(o,u,b),name,False))
    for k in pts:
        stroke(f[k],p[k],0)
        stroke(p[k],one[k],0)
        stroke(one[k],two[k],0)
    axis(p.values(),(0.,1.),0.,'X')
    for i,(fold,src) in enumerate(zip(result['folds'],(p,one)),1):
        axis(src.values(),fold['normal'],fold['station_mm'],'X'+str(i))
    for j,group in enumerate((f,p,one,two)):
        stroke(group[a],group[b])
        if 'faces' in job:
            for labels in job['faces']:
                if j==3:
                    key=max(labels,key=lambda k:dist(group[a],group[k]))
                    stroke(group[a],group[key],3)
                else:
                    for k,l in zip([b]+labels,labels+[a]):
                        stroke(group[k],group[l])
        else:
            req=job['perpendicular']
            c,d=req['from'],req['to']
            stroke(group[c],group[d],3)
            if j==3:
                stroke(group[a],group[c],1)
                x,y=[_unit(_delta(group[c],group[t])) for t in (a,d)]
                gap=min(2.4,dist(group[a],group[c])*.26,dist(group[d],group[c])*.26)
                corner=_move(_move(group[c],x,gap),y,gap)
                stroke(_move(group[c],x,gap),corner,0)
                stroke(_move(group[c],y,gap),corner,0)
        pile=[]
        for name,q in group.items():
            tag=name+("′","","₁","₂")[j]
            for v,seq in pile:
                if dist(v,q)<1.e-6:
                    seq.append(tag)
                    break
            else:pile.append((q,[tag]))
        for q,seq in pile:markers.append((q,'/'.join(seq),True))
    if 'faces' in job:
        o=two[a]
        def ray(tag):
            x,y=_delta(o,two[tag])
            return atan2(y,x)
        t,u=(ray(row[0]) for row in job['faces'])
        d=(u-t+pi)%(2*pi)-pi
        radius=min(13.,.6*min(max(dist(two[k],o) for k in group) for group in job['faces']))
        def point(v):return _move(o,(cos(v),sin(v)),radius)
        arcs.append([point(t+d*j/48) for j in range(49)])
        markers.append((point(t+.5*d),f"{result['included_deg']:.3f}°",False))
    def near(q,x,y):
        d=_delta(x,y)
        t=max(0.,min(1.,_dot(_delta(x,q),d)/_dot(d,d)))
        return dist(q,_move(x,d,t))
    for site,txt,marked in markers:
        w=max(1.55,.78*len(txt))
        def rating(at):
            u,v=at
            busy=sum(max(0.,w+r+.7-abs(u-x))*max(0.,4.1-abs(v-y)) for (x,y),r,_ in captions)
            ink=sum(max(0.,1.75-near((u+dx,v),x,y))*(.65 if pen==0 else 3.)
                    for dx in (-.8*w,0.,.8*w) for x,y,pen in lines)
            hits=sum(max(0.,w+1.7-abs(u-x))*max(0.,2.6-abs(v-y)) for (x,y),_,t in markers if t)
            return 20*(busy+hits)+ink+.18*dist(at,site)
        def positions():
            for k in (0.,2.,5.,8.):
                for dx,dy in [(1,1),(1,-1),(-1,-1),(-1,1),(1,0),(-1,0),(0,1),(0,-1)]:
                    yield _move(site,((1.35+w+k)*dx,(2.95+k)*dy),1.)
        at=min(positions(),key=rating)
        if marked and dist(site,at)>w+6:
            stroke(site,_move(site,_delta(site,at),.65),0)
        captions.append((at,w,txt))
    corners=[t for p,q,_ in lines for t in (p,q)]
    corners.extend(p for arc in arcs for p in arc)
    corners.extend((x+d*w,y+e*2) for (x,y),w,_ in captions for d,e in ((-1,-1),(1,1)))
    (x0,y0),(x1,y1)=[list(map(op,zip(*corners))) for op in (min,max)]
    width,height=x1-x0+12,y1-y0+12
    def point(p):return f'{p[0]-x0+6:.6f} {y1-p[1]+6:.6f}'
    ink=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.6f}mm" height="{height:.6f}mm" '
         f'viewBox="0 0 {width:.6f} {height:.6f}"><g fill="none" stroke="#17293d">']
    styles=['stroke="#88959f" stroke-width=".15"','stroke-width=".48"',
            'stroke-width=".24"','stroke="#b52f16" stroke-width=".54"']
    for p,q,i in sorted(lines,key=lambda line:line[2]):
        ink.append(f'<path d="M{point(p)}L{point(q)}" {styles[i]}/>')
    for curve in arcs:
        ink.append('<path d="M'+'L'.join(point(p) for p in curve)+'" stroke-width=".22"/>')
    for p,_,t in markers:
        if t:
            a,b=point(p).split()
            ink.append(f'<circle cx="{a}" cy="{b}" r=".5" fill="#fff" stroke-width=".28"/>')
    for pt,_,txt in captions:
        a,b=point(pt).split()
        ink.append(f'<text x="{a}" y="{float(b)+1}" font-family="Arial,sans-serif" text-anchor="middle" '
                   f'fill="#17293d" stroke="none" font-size="2.9">{escape(txt)}</text>')
    return '\n'.join(ink+['</g></svg>'])
