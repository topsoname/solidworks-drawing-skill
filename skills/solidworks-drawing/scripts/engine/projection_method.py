"""Read a projection symbol by its taper and check aligned principal views.

Points can be in sheet mm or in pixels of a common scan. Use one projected
model landmark, not the centre of a cropped or asymmetric view. A moved view
or an auxiliary with its own arrow must not vote on the projection method.
"""
from math import dist
from projection_intervals import xy,number

_TRACES={'U':(1,1),'D':(1,-1),'R':(0,1),'L':(0,-1)}


def _pair(pts):
    if not isinstance(pts,(list,tuple)) or len(pts)!=2:raise ValueError('须提供一对端部或同心圆')
    return pts


def _cone(symbol,eps):
    if not isinstance(symbol,dict) or set(symbol)!={'ends','circles'}:
        raise ValueError('识别标记需圆台两端的线段与两个圆')
    ends=[]
    for pts in _pair(symbol['ends']):
        a,b=map(xy,_pair(pts))
        ends.append((dist(a,b)/2,[(u+v)*.5 for u,v in zip(a,b)],a,b))
    circles=[]
    for row in _pair(symbol['circles']):
        if not isinstance(row,(list,tuple)) or len(row)!=3:
            raise ValueError('每个圆给圆心两坐标和半径')
        circles.append((number(row[2]),xy(row[:2])))
    (r,p,*_),(R,q,*_)=sorted(ends)
    (a,c),(b,d)=sorted(circles)
    L=dist(p,q)
    if min(r,a,R-r,b-a,L)<=2*eps:return None,'indistinct_ends'
    if dist(c,d)>eps or max(abs(a-r),abs(b-R))>eps:return None,'inconsistent_rings'
    u=[(y-x)/L for x,y in zip(p,q)]
    def along(v,w):return sum((y-x)*t for t,x,y in zip(u,v,w))
    if any(abs(along(s,t))>eps for _,_,s,t in ends):return None,'tilted_end'
    x=along(p,d)
    if abs((d[0]-p[0])*u[1]-(d[1]-p[1])*u[0])>eps:return None,'off_axis'
    if x+b<-eps:method='third'
    elif x-b>L+eps:method='first'
    else:return None,'overlap'
    # Switch relative position while retaining the envelope, spacing and
    # taper direction. Mirroring the whole group cannot change its meaning.
    shift=(b-x if method=='third' else -x-b+L)
    def move(pt,k):return [x+k*v for x,v in zip(pt,u)]
    offset=-shift
    alternate=dict(ends=[[move(pt,offset) for pt in leg] for leg in symbol['ends']],
                   circles=[[*move(pt[:2],shift),pt[2]] for pt in symbol['circles']])
    return dict(method=method,small=p,large=q,alternate=alternate),None


def evaluate(item):
    if set(item)-{'id','kind','method','symbol','views','resolution','y_down'}:
        raise ValueError('未知的投影核对项')
    declared=item.get('method')
    if 'method' in item and declared not in ('first','third'):raise ValueError('只识别第一角或第三角')
    if 'views' not in item and 'symbol' not in item:raise ValueError('未提供投影标记或视图证据')
    eps=number(item.get('resolution',1.e-5))
    if eps<=0 or type(item.get('y_down',False))!=bool:raise ValueError('应明确坐标方向及有效分辨率')
    errs=[]
    facts={}
    out={'issues':errs,'observed':facts}
    if declared:out['declared']=declared
    if 'views' in item:
        views=item['views']
        if (not isinstance(views,dict) or 'F' not in views or len(views)<2 or
                set(views)-({'F'}|_TRACES.keys())):
            raise ValueError('请给主视及至少一处按投影关系对齐的基本视图')
        a=xy(views['F'])
        for name,pt in views.items():
            if name=='F':continue
            b=xy(pt)
            i,sgn=_TRACES[name]
            if i==1 and item.get('y_down'):sgn=-sgn
            h=(b[i]-a[i])*sgn
            if abs(b[1-i]-a[1-i])>eps or abs(h)<=2*eps:
                errs.append('unaligned_'+name)
                continue
            facts[name]='third' if h>0 else 'first'
    inferred=set(facts.values())
    if len(inferred)>1:errs.append('mixed_views')
    if 'symbol' in item:
        sym,why=_cone(item['symbol'],eps)
        if why:errs.append(why)
        else:
            facts['symbol']=sym['method']
            out['ends']=[sym['small'],sym['large']]
            if inferred and sym['method'] not in inferred:errs.append('symbol_view_conflict')
            if declared and sym['method']!=declared and not (inferred-{declared}):
                out['proposed_symbol']=sym['alternate']
    if declared:
        out['conflicts']=[k for k,v in facts.items() if v!=declared]
        if out['conflicts']:errs.append('declared_conflict')
    if len(set(facts.values()))==1 and not errs:out['method']=next(iter(facts.values()))
    return out
