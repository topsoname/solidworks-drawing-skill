"""Plot a registered two-view construction and an independent true length."""
from html import escape
from math import dist


def drawing(row,edges,pieces,*,carriers=None,summary=None,size=80.):
    # Datum and construction labels come from the same 3D coordinates,
    # independent of the origin and rotation of the source page.
    points=row['points_mm']
    pairs=points|{tag:p for tag,p in pieces}
    bbox=[(min(t),max(t))for t in zip(*pairs.values())]
    x,y,z=bbox
    scale=min(111/max(1.e-9,x[1]-x[0]),size/max(1.e-9,y[1]-y[0],z[1]-z[0]))
    if max(b-a for a,b in bbox)<=1.e-9:raise ValueError('各点重合，核对所用的基准点')
    width=(x[1]-x[0])*scale
    left=17+(111-width)/2
    def project(v,k):
        return (left+(pairs[k][0]-x[0])*scale,(15 if v==2 else 121)+(bbox[v][1]-pairs[k][v])*scale)
    ink=['<svg xmlns="http://www.w3.org/2000/svg" width="245mm" height="216mm" viewBox="0 0 245 216">',
         '<g fill="none" stroke="#152537" stroke-width=".42" stroke-linejoin="round">']
    def line(a,b,style=''):
        ink.append(f'<path d="M{a[0]:.6f} {a[1]:.6f}L{b[0]:.6f} {b[1]:.6f}" {style}/>')
    def label(a,text,size=3.5):
        ink.append(f'<text x="{a[0]:.6f}" y="{a[1]:.6f}" fill="#152537" stroke="none" '
                   f'font-size="{size}" font-family="Arial,sans-serif" text-anchor="middle">{escape(text)}</text>')
    def mark(p):
        ink.append(f'<circle cx="{p[0]:.6f}" cy="{p[1]:.6f}" r=".93" stroke-width=".3" fill="white"/>')
    thin='stroke="#6b7985" stroke-width=".18"'
    red='stroke="#be421c" stroke-width=".58"'
    for tag in pairs:
        line(project(1,tag),project(2,tag),thin+' stroke-dasharray="4 1"')
    for v in (2,1):
        label((10,9 if v==2 else 115),'F' if v==2 else 'U')
        view={tag:project(v,tag) for tag in pairs}
        lines=[]
        for a,b,mode in edges:
            style={'source':'','extension':thin+' stroke-dasharray="3 1"','result':red,'guide':thin}[mode]
            line(view[a],view[b],style)
            lines.append((view[a],view[b]))
        # A perpendicular in space need not project to a right angle.
        # Indicate it only along a carrier parallel to the view plane.
        for a,b,mode in edges:
            if mode!='result':continue
            for name,other in ((a,b),(b,a)):
                p=view[name]
                q=view[other]
                h=dist(p,q)
                if h<11 or name not in dict(pieces):continue
                for u,w,kind in edges:
                    if kind!='source' or (carriers or {}).get(name)!=(u,w) or abs(pairs[u][3-v]-pairs[w][3-v])>1.e-8:continue
                    far=max((view[u],view[w]),key=lambda z:dist(z,p))
                    d=dist(far,p)
                    if d<11:continue
                    su=[(i-j)/d for i,j in zip(far,p)]
                    sv=[(i-j)/h for i,j in zip(q,p)]
                    if abs(sum(i*j for i,j in zip(su,sv)))>1.e-8:continue
                    if any(abs((z[0]-p[0])*su[1]-(z[1]-p[1])*su[0])>1.e-7 for z in (view[u],view[w])):continue
                    def step(i,j):return tuple(z+3*(i*x+j*y)for x,y,z in zip(su,sv,p))
                    for i,j in ((1,0),(0,1)):
                        line(step(i,j),step(1,1),thin)
                        lines.append((step(i,j),step(1,1)))
                    break
        clusters=[]
        for tag,p in view.items():
            group=next((q for q in clusters if dist(p,q[0])<.001),None)
            if group is None:clusters.append((p,[tag]))
            else:group[1].append(tag)
        def near(p,a,b):
            d=sum((r-l)**2 for l,r in zip(a,b))
            t=max(0.,min(1.,sum((q-l)*(r-l)for l,r,q in zip(a,b,p))/d)) if d else 0.
            return dist(p,[l+t*(r-l)for l,r in zip(a,b)])
        notes=[]
        for (a,b),names in clusters:
            mark((a,b))
            txt='/'.join(names)
            w=max(2.,1.08*len(txt))
            def penalty(p):
                u,t=p
                peers=sum(max(0,5-abs(t-y))*max(0,w+r+1-abs(u-x))for x,y,r in notes)
                trace=sum(max(0,2.-near((u+offset,t),l,r)) for l,r in lines for offset in (-w*.7,0,w*.7))
                others=sum(max(0,3-abs(t-y))*max(0,w+1.1-abs(u-x)) for x,y in view.values())
                return 50*(peers+others)+trace+dist((a,b),p)*.06
            opts=[(a+dx,b+dy) for d in (4.,7.,10.) for dx in (-w-2,0,w+2) for dy in (-d,d,0)
                  if 1+w<a+dx<145-w and (10 if v==2 else 117)<b+dy<(106 if v==2 else 210)]
            if not opts:raise ValueError('点名太长，请给短标识')
            u,t=min(opts,key=penalty)
            if dist((a,b),(u,t))>8+w:line((a,b),(u,t),thin)
            label((u,t+1.1),txt)
            notes.append((u,t,w))
    if summary:summary(row,line,label,mark)
    else:
        h=row['length_mm']
        label((193,45),'TRUE LENGTH',3.3)
        l=row['plan_mm']
        rise=row['height_mm']
        t=71/h if h else 1.
        b=102+rise*t/2
        a=193-l*t/2
        c=a+l*t
        top=b-rise*t
        if l>1.e-7 and rise>1.e-7:
            line((a,b),(c,b))
            line((c,b),(c,top))
            if min(c-a,b-top)>8:
                line((c-3,b-3),(c-3,b),thin)
                line((c-3,b-3),(c,b-3),thin)
            label(((a+c)/2,b+6),f'U {l:.5g}')
            label((c+6,(b+top)/2),f'{rise:.5g}',3)
        line((a,b),(c,top),red)
        for p in ((a,b),(c,top)):mark(p)
        if 'range_mm' in row:
            lo,hi=row['range_mm']
            from math import floor,ceil
            label((193,159),f'{floor(lo*1000)/1000:.3f} – {ceil(hi*1000)/1000:.3f} mm',4.)
            label((193,167),'PRINT ESTIMATE',3.)
        else:label((193,159),f'{h:.8g} mm',4.)
    label((193,203),'STUDY     /     NTS',3.)
    ink.append('</g></svg>')
    return ''.join(ink)


def minimum(job,row):
    if 'length_mm' not in row or set(row['issues'])-{'print_rounding_uncertain'}:return
    edges=[];extra=[];ends=[];carriers={}
    for i,group in enumerate(job['features']):
        if len(group)==1:ends.append(group[0]);continue
        edges.append((*group,'source'))
        t=row['parameters'][i]
        if t in (0.,1.):ends.append(group[int(t)]);continue
        name='K' if i==0 else 'N'
        while name in row['points_mm']:name+="'"
        carriers[name]=tuple(group)
        extra.append((name,row['feet_mm'][i]))
        ends.append(name)
        if not 0<t<1:edges.append((group[int(t>1)],name,'extension'))
    edges.append((*ends,'result'))
    return drawing(row,edges,extra,carriers=carriers)
