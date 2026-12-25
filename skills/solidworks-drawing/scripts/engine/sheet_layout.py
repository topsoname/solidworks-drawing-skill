"""图纸毫米空间的尺寸、符号及轮廓避让。先求解，再写原生标注。"""
from math import cos,sin,pi,hypot,atan2,ceil,dist,radians
from collections import defaultdict
import re


def bounds(t,ty,dx=0,dy=0,pad=.28):
    s,x,y,z,h,a=t
    if not s.strip():return
    s=re.sub('<[^>]+>','00',s)
    w=sum(.58 if ord(c)<128 or c in '×°·.±' else 1.02 for c in s.rstrip())*h
    u,v=cos(a),sin(a)
    low,hi=(.31,1.16) if ty==6 else ((.13,.95) if ty==4 else (.06,.94))
    points=[(x+dx+u*i-v*j,y+dy+v*i+u*j) for i in (.08*h,w-.08*h) for j in (h*low,h*hi)]
    xx,yy=zip(*points)
    return min(xx)-pad,min(yy)-pad,max(xx)+pad,max(yy)+pad


def inside(l,rect):
    x,y,u,v=l
    a,b,c,d=rect
    if max(x,u)<a or max(y,v)<b or min(x,u)>c or min(y,v)>d:return False
    lo,hi=0.,1.
    for p,vel,m,n in ((x,u-x,a,c),(y,v-y,b,d)):
        if abs(vel)<1e-8:
            if not m<=p<=n:return False
            continue
        r,t=(m-p)/vel,(n-p)/vel
        lo=max(lo,min(r,t));hi=min(hi,max(r,t))
        if lo>hi:return False
    return True


def overlap(a,b):
    return max(a[0],b[0])<=min(a[2],b[2]) and max(a[1],b[1])<=min(a[3],b[3])


def crosses(a,b):
    x,y,z,w=a;u,v,r,s=b
    if max(x,z)<min(u,r) or max(u,r)<min(x,z) or max(y,w)<min(v,s) or max(v,s)<min(y,w):return False
    h,t=z-x,w-y;i,j=r-u,s-v
    det=h*j-i*t
    if abs(det)<1e-5:return False
    p=((u-x)*j-(v-y)*i)/det
    q=((u-x)*t-(v-y)*h)/det
    return min(p,1.-p)*hypot(h,t)>.25 and min(q,1.-q)*hypot(i,j)>.25


def moved(row,x,y):
    """按界线起点不变、止点随尺寸线的约束预测输出。"""
    a=row['it']
    px,py=a['p'][:2]; dx=x-px;dy=y-py
    text=[bounds(t,4,dx,dy) for t in a['text'] if t[0].strip()]
    ls=[]
    z=0 if row['axis']=='h' else 1
    dn=(dy,dx)[z]
    dt=(dx,dy)[z]
    for raw in a['line']:
        s=list(raw)
        if abs(s[z+2]-s[z])<.0001:
            s[3-z]+=dn
            ls.append(('w',s))
        else:
            for i in (0,2):
                s[1-z+i]+=dn
                # 轴向偏移只移动文字伸出的尾部，不能挪动标注实体端点。
                if s[z+i]<row['lo']-.01 and a['p'][z]<row['lo'] and abs(s[z+i]-a['p'][z])<9:s[z+i]+=dt
                if s[z+i]>row['hi']+.01 and a['p'][z]>row['hi'] and abs(s[z+i]-a['p'][z])<9:s[z+i]+=dt
            ls.append(('d',s))
    return text,ls



def detail_circle(parent,child,location):
    """由局部视图索引圆、母子视图的实际投影变换推导纸面圆。"""
    if len(parent)<13 or len(child)<13 or parent[12]<=0 or child[12]<=0 or location[2]<=0:
        raise ValueError("局部视图的投影比例或索引圆无效")
    if max(abs(a-b)for a,b in zip(parent[:9],child[:9]))>1e-6:
        raise ValueError("局部视图相对母图有旋转，需另算边界")
    f=child[12]/parent[12]
    x,y=[(location[i]-1000*parent[i+9])*f+1000*child[i+9] for i in (0,1)]
    return x,y,f*location[2]


def clip_circle(line,circle):
    """截取局部视图内可见的线段。在工程图中模型完整边有时延伸到图外。"""
    if circle is None:return line
    x,y,u,v=line
    a,b,r=circle
    dx,dy=u-x,v-y
    s=dx*dx+dy*dy
    if s<1e-12:return None
    t=((a-x)*dx+(b-y)*dy)/s
    h2=r*r-(a-x-t*dx)**2-(b-y-t*dy)**2
    if h2<=0:return None
    dt=(h2/s)**.5
    l,h=max(0.,t-dt),min(1.,t+dt)
    if l>=h:return None
    return (x+l*dx,y+l*dy,x+h*dx,y+h*dy)


def rim(circle):
    x,y,r=circle
    n=max(56,ceil(2*pi*(r/.16)**.5))
    start=(x+r,y)
    for i in range(1,n+1):
        theta=2*pi*i/n
        end=(x+r*cos(theta),y+r*sin(theta))
        yield start+end
        start=end


class Layout:
    """按图纸距离建立空间索引。压字为首要约束，其次减少交叉和移动距离。"""
    def __init__(self,ann,geo,scales,exclusions=(),*,details=None):
        self.details=details or {}
        self.index=defaultdict(list)
        self.rects=[]
        self.lines=[]
        for k,aa in ann.items():
            for a in aa:
                name=k,a['n']
                for t in a.get('text',[]):
                    r=bounds(t,a['t'])
                    if r:self.rects.append((name,r))
                for i,s in enumerate(a.get('line',[])):
                    role='l'
                    if a['t']==4 and a.get('type') in (2,11,12):
                        role='w' if i<2 else 'd'
                    self.add(name,role,s)
        for i,r in enumerate(exclusions):self.rects.append((('keep',i),r))
        for k,circle in self.details.items():
            for seg in rim(circle):self.add((k,'rim'),'edge',seg)
        for k,gmap in geo.items():
            for j,g in gmap.items():
                if g[1]=='l':
                    self.add((k,j),'e',g[2:6])
                elif g[1]=='c' and g[5]>.001:
                    radius=scales[k]*g[4]/2
                    if g[10:11]==['projected']:
                        from projection_rims import segments
                        for seg in segments(g[2:4],radius,g[11]):self.add((k,j),'e',seg)
                        continue
                    if abs(hypot(g[7][0]-g[2],g[7][1]-g[3])-radius)>.02:continue
                    if abs(dist(g[8][:2],g[2:4])-radius)>.02: continue
                    theta=atan2(g[7][1]-g[3],g[7][0]-g[2])
                    end=atan2(g[8][1]-g[3],g[8][0]-g[2])
                    sweep=min(radians(g[5]),2*pi)
                    if abs((end-theta)%(2*pi)-sweep)>.00008 and sweep<2*pi-.00008:
                        theta=end
                    if abs(sweep-pi)<.00005:sweep=2*pi  # 半圆仅凭两端点方向未知，保守避让整圆
                    if abs(g[7][2]-g[8][2])>.01:continue
                    p=(g[2]+radius*cos(theta),g[3]+radius*sin(theta))
                    segments=max(3,ceil(sweep*max(5.,radius**.5*1.7)))
                    for t in range(1,segments+1):
                        angle=theta+sweep*t/segments
                        pt=(g[2]+radius*cos(angle),g[3]+radius*sin(angle))
                        self.add((k,j),'e',p+pt);p=pt

    @staticmethod
    def cells(rect):
        x,y,u,v=rect
        for i in range(int(min(x,u)//30),int(max(x,u)//30)+1):
            for j in range(int(min(y,v)//30),int(max(y,v)//30)+1):
                yield (i,j)

    def add(self,n,role,line):
        if role=='e' and n[0] in self.details:
            line=clip_circle(line,self.details[n[0]])
            if line is None:return
        if hypot(line[0]-line[2],line[1]-line[3])<.05:return
        j=len(self.lines)
        self.lines.append((n,role,line))
        for c in self.cells(line):self.index[c].append(j)

    def near(self,rect):
        return [self.lines[i] for i in {z for c in self.cells(rect) for z in self.index[c]}]

    def select(self,k,rows,suggestions):
        group={r['id']:dict(r) for r in rows if any(s[0]==r['id'] for s in suggestions)}
        if not group:return []
        omit={(k,n) for n in group}
        ans={n:(x,y)for n,x,y in suggestions}
        saved={n:moved(group[n],*a)for n,a in ans.items()}
        def cost(n,p):
            ts,ls=moved(group[n],*p)
            hard=0;soft=0
            other=[s for name,s in saved.items()if name!=n]
            nearby=[r for name,r in self.rects if name not in omit]
            nearby.extend(r for tt,ll in other for r in tt)
            for box in ts:
                hard+=sum(overlap(box,r)for r in nearby)
                hard+=sum(inside(s,box)for name,role,s in self.near(box) if name not in omit)
                hard+=sum(inside(s,box)for tt,ll in other for _,s in ll)
            for role,l in ls:
                if role=='d':
                    z=0 if group[n]['axis']=='h' else 1
                    hard+=sum(1 for name,rol,s in self.near(l) if name not in omit and rol!='w'
                              and abs(s[1-z]-s[3-z])<.02 and abs(l[1-z]-s[1-z])<.95
                              and min(max(l[z],l[z+2]),max(s[z],s[z+2]))-max(min(l[z],l[z+2]),min(s[z],s[z+2]))>2)
                hard+=sum(inside(l,r)for r in nearby)
                add=[(rol,s) for name,rol,s in self.near(l) if name not in omit and rol!='e']
                add.extend((rol,s)for _,ll in other for rol,s in ll)
                soft+=sum(8 if 'd' in (role,rol) else 1 for rol,s in add if crosses(l,s))
            return hard,soft
        for n,r in sorted(group.items(),key=lambda z:z[1]['hi']-z[1]['lo']):
            lineaxis=0 if r['axis']=='h' else 1
            point=ans[n]
            score=cost(n,point)
            if score[0]==0:continue
            best=score[0],score[1],0.
            bestxy=point
            for d in (0,3,-3,6,-6,9,-9,12,-12,18,-18,24,-24,30,-30,36,-36):
                for gap in (0,-1,1,-2,2,-3,3):
                    p=list(point)
                    p[lineaxis]+=d
                    p[1-lineaxis]+=gap
                    if r['lo']<=point[lineaxis]<=r['hi']:
                        if not r['lo']+3.5<p[lineaxis]<r['hi']-3.5:continue
                    elif point[lineaxis]<r['lo']:
                        if p[lineaxis]>r['lo']-5. or p[lineaxis]<r['lo']-26.:continue
                    elif p[lineaxis]<r['hi']+5. or p[lineaxis]>r['hi']+26.:continue
                    if any(abs(p[1-lineaxis]-other['lane'])<7 and
                           max(other['lo'],r['lo'])<min(other['hi'],r['hi'])-.01
                           for other in rows if other['id'] not in group):continue
                    score=cost(n,p)
                    t=(score[0],score[1],abs(d)+3*abs(gap))
                    if t<best:
                        best,bestxy=t,p
                    if best[0]==best[1]==0 and best[-1]<=abs(d):break
                if best[0]==0 and best[-1]<=abs(d):break
            ans[n]=bestxy;saved[n]=moved(r,*bestxy)
        # 不能将原本清晰的文字移到控制线上。一组有问题时保留这一组的原始位置。
        for n,p in ans.items():
            if cost(n,p)[0]:
                return []
        return [[n,*p] for n,p in ans.items()]


    def arrange_finish(self,k,a,allowed,*,gap=.75,pitch=.5,axis=None,obstacles=()):
        """移动原生单引线符号，末端在原加工面不动。按整符号、文字和引线检查。"""
        if a['t']!=7 or len(a.get('leader',()))!=1 or len(a.get('line',()))!=5:
            raise ValueError("需使用带一条折线的标准粗糙度符号")
        first,ray,*legs=a['line']
        tip=tuple(ray[2:])
        if abs(first[1]-first[3])>.01 or dist(first[2:],ray[:2])>.02 or dist(tip,a['leader'][0][-3:-1])>.02:
            raise ValueError('粗糙度引线结构不匹配')
        omit=(k,a['n'])
        x0,y0=a['p'][:2]
        u,v,w,z=allowed
        if not (0<pitch<=4 and u<=w and v<=z and 0<gap<5):
            raise ValueError('可用区域或留白参数有误')
        if (w-u+pitch)*(z-v+pitch)/pitch**2>50000:
            raise ValueError('请将搜索区限定在相邻的空白处')
        labels=[box for name,box in self.rects if name!=omit]+list(obstacles)
        def box(t):
            return t[0]-gap,t[1]-gap,t[2]+gap,t[3]+gap
        def cost(x,y):
            dx,dy=x-x0,y-y0
            def shift(l):return (l[0]+dx,l[1]+dy,l[2]+dx,l[3]+dy)
            start=shift(first)
            fly=start[2:]+tip
            if (first[2]-first[0])*(tip[0]-fly[0])<=0:return
            if abs(tip[1]-fly[1])<2.5:return
            footprint=[start]+[shift(l)for l in legs]
            limits=[bounds(t,7,dx,dy) for t in a['text'] if t[0].strip()]
            xx=[x for s in footprint+limits for x in (s[0],s[2])]
            yy=[y for s in footprint+limits for y in (s[1],s[3])]
            bbox=box((min(xx),min(yy),max(xx),max(yy)))
            if any(overlap(bbox,f)for f in labels):return
            if any(inside(line,bbox)for who,role,line in self.near(bbox)if who!=omit):return
            if any(inside(fly,box(rect)) for rect in labels):return
            count=0
            for who,role,line in self.near(fly):
                if who==omit or not crosses(fly,line):continue
                if role in ('d','l','glyph'):return
                count+=1 if role=='w' else .12
            aligned=0 if axis is None else abs(x-axis)
            return (round(count,2), round(dist(tip,fly[:2])+.15*hypot(dx,dy)+aligned*1.5,4))
        # 对已放在限定范围且安全的符号保持原位，避免重跑漂移。
        if u<=x0<=w and v<=y0<=z and cost(x0,y0) is not None:return (x0,y0)
        best=None
        for i in range(1+int((w-u)/pitch+1e-8)):
            for j in range(1+int((z-v)/pitch+1e-8)):
                x,y=u+i*pitch,v+j*pitch
                score=cost(x,y)
                if score is not None and (best is None or score<best[0]):
                    best=score,(x,y)
        return None if best is None else best[1]
    def choose_diameter(self,k,a,center,radius,area,*,step=1.,clear=.55):
        """实测尺寸文字和折点随位置平移，箭头沿孔径方向返回孔口。只在同侧的留白区选位。"""
        if a.get('type')!=6 or a.get('over') or a['t']!=4 or not a.get('text') or radius<=0:return
        name=k,a['n']
        x0,y0=a['p'][:2]
        c,d=center
        key=[]
        for l in a.get('line',()):
            for start,end in ((l[:2],l[2:]),(l[2:],l[:2])):
                if abs(dist(start,center)-radius)<.015 and dist(end,center)>radius+2:
                    key.append((l,tuple(end)))
        if len(key)!=1:return
        line,elbow=key[0]
        direction=1 if elbow[0]>c else -1
        if abs(elbow[0]-c)<.3:return
        segments=[l for l in a['line'] if l!=line and dist(l[:2],l[2:])>.25
                  and min(dist(l[:2],elbow),dist(l[2:],elbow))<.02]
        if len(segments)!=1:return
        spans=[bounds(t,4,pad=clear)for t in a['text']if t[0].strip()]
        if not spans:return
        # 留空覆盖尺寸线和上下两行字符，不把行间空隙当成可供引线通过的通道。
        left=min(z[0]for z in spans);right=max(z[2]for z in spans)
        top=max(z[3]for z in spans);bottom=min(z[1]for z in spans)
        l=segments[0]
        left=min(left,l[0]-.2,l[2]-.2);right=max(right,l[0]+.2,l[2]+.2)
        top=max(top,l[1]+.2,l[3]+.2);bottom=min(bottom,l[1]-.2,l[3]-.2)
        boxes=[v for w,v in self.rects if w!=name]
        def cost(x,y):
            dx=x-x0;dy=y-y0
            u,v=elbow[0]+dx,elbow[1]+dy
            length=hypot(u-c,v-d)
            if direction*(u-c)<.4 or length<radius+3.5:return
            footprint=(left+dx,bottom+dy,right+dx,top+dy)
            if any(overlap(t,footprint)for t in boxes):return
            if any(inside(seg,footprint)for who,_,seg in self.near(footprint)if who!=name):return
            arm=(c+(u-c)*radius/length,d+(v-d)*radius/length,u,v)
            if any(inside(arm,t)for t in boxes):return
            crosses_label=0;crosses_outline=0
            for who,role,seg in self.near(arm):
                if who==name or not crosses(arm,seg):continue
                if role=='e':crosses_outline+=1
                else:crosses_label+=1
            return (crosses_label, round(.13*crosses_outline+.35*hypot(dx,dy)+.09*length,4))
        u,v,r,s=area
        if not(0<step<=5 and 0<=r-u<=90 and 0<=s-v<=90 and
               (r-u+step)*(s-v+step)/(step**2)<7500):raise ValueError('孔尺寸选位范围过大')
        baseline=cost(x0,y0) if u<=x0<=r and v<=y0<=s else None
        if baseline is not None and baseline[0]==0:return (x0,y0)
        best=(baseline,(x0,y0))if baseline is not None else None
        for i in range(1+int((r-u)/step+1e-8)):
            for j in range(1+int((s-v)/step+1e-8)):
                pos=(u+i*step,v+j*step)
                score=cost(*pos)
                if score is not None and (best is None or score<best[0]):best=score,pos
        return None if best is None else best[1]
