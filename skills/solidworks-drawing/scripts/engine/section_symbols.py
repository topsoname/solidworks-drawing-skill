"""Leave clearance for native section arrows and section identifiers.

The IView.GetSectionLineInfo2 segment vertices are local. The arrow and
text coordinates used here are in sheet metres. Layers repeat for EVERY
section line in a view, including when two cuts share a hole centre.
"""
from math import isfinite
from association_guard import require


def decode(data,labels=()):
    """Return local obstacles, never one rectangle across the whole parent."""
    if data is None or not len(data):return []
    items=list(data)
    labels=list(labels or ())
    require(all(type(t) in (int,float) and isfinite(t) for t in items),
            '剖切标记坐标必须是有限数')
    total=int(items[0])
    require(0<=total<=1000 and total==items[0] and (not labels or len(labels)==total),
            '剖切线与标记文字数量不一致')
    if not total:return []
    offset=1
    out=[]
    for j in range(total):
        require(offset+2<=len(items),'剖切线缺少层或线段数量')
        n=items[offset+1]
        require(1<=n<=1024 and n==int(n),'剖切线段数无效')
        offset+=2+7*int(n)
        require(offset+25<=len(items),'剖切箭头或代号坐标不全')
        data=items[offset:offset+25]
        offset+=25
        height=data[24]*1000
        require(0<=height<100,'剖切代号高度异常')
        name=str(labels[j]).strip() if labels else ''
        for i in (0,1):
            start=i*9
            p,q=[tuple(t*1000 for t in data[w:w+2]) for w in (start,start+3)]
            pad=max(1.1,abs(data[start+7])*500+.65)
            box=(min(p[0],q[0])-pad,min(p[1],q[1])-pad,max(p[0],q[0])+pad,max(p[1],q[1])+pad)
            if p!=q:
                require(max(abs(x-y) for x,y in zip(p,q))<200,'剖切箭头尺寸异常')
                out.append(dict(label=name,end=i,kind='arrow',box=box))
            x,y=[t*1000 for t in data[18+i*3:20+i*3]]
            if height>0 and (x or y):
                a=.75*height*max(len(name),1)+.8
                b=height+.8
                out.append(dict(label=name,end=i,kind='letter',box=(x-a,y-b,x+a,y+b)))
    require(offset==len(items),'剖切线数据长度与标记数量不一致')
    return out


def obstacles(views,call):
    marks=[]
    for k,v in views.items():
        raw=call(v.GetSectionLineInfo2)
        if raw is None or not len(raw) or not raw[0]:continue
        labels=call(v.GetSectionLineStrings)
        marks.extend(dict(r,view=k)for r in decode(raw,labels))
    return marks


def clearance(line,mat,bounds,centers,limits,others,*,margin=22.):
    """For an automatic axial cut, leave a dimension lane at a located bore.

    Extend just the exposed ends. Keep all internal turns, cut direction
    and material intersections. Reject paths entering another view.
    """
    from turret_chains import _overlap
    if not centers or not mat or len(line)<2:return line
    scale=mat[12]
    axes=[mat[i:9:3]for i in (0,1)]
    if scale<=0 or not all(max(map(abs,v))>1-1.e-7 for v in axes):return line
    def project(pt):return tuple(sum(x*y for x,y in zip(pt,d)) for d in axes)
    points=[project(c) for c in centers]
    ends=list(line)
    shifted=False
    for index,neighbor in ((0,1),(-1,-2)):
        a,b=line[index],line[neighbor]
        i=int(abs(b[1]-a[1])>abs(b[0]-a[0]))
        t=1-i
        if abs(b[t]-a[t])>1.e-6 or abs(a[i]-b[i])<.001:continue
        if not any(abs(a[t]-c[t])*scale<3. and (a[i]-c[i])*(b[i]-c[i])<=0
                   for c in points):continue
        sign=1 if a[i]>b[i] else -1
        axis=max(range(3),key=lambda j:abs(axes[i][j]))
        end=sign*max(sign*x*axes[i][axis] for x in bounds[axis])
        gap=(a[i]-end)*sign*scale
        if gap<.0001 or gap>=margin:continue
        u=list(a)
        u[i]=end+sign*margin/scale
        def sheet(p):return tuple(mat[9+j]*1000+p[j]*scale for j in (0,1))
        old,new=sheet(a),sheet(u)
        box=tuple(op(x,y)+d for op,d in ((min,-9.),(max,9.))for x,y in zip(old,new))
        if (any(box[j]<limits[j] or box[j+2]>limits[j+2] for j in (0,1))
                or any(_overlap(box,r,1.)for r in others)):continue
        ends[index]=tuple(u)
        shifted=True
    return ends if shifted else line


def located_centers(scan,approved,actions):
    """Limit changes to cuts through entries with a confirmed location request."""
    from shop_rules import face_key
    keys={name for t in actions if t.get('kind')=='solid_bore' and 'locate' in t
          for name in t.get('faces',[t.get('face')])}
    if not keys:return []
    faces={f['j'] for f in scan.faces if face_key(f)in keys}
    return [h['entry']['center'] for p in approved for h in p.get('series',[p])
            if h.get('entry',{}).get('face')in faces]


def conflicts(records,marks):
    """Index actual dimension and extension strokes against nearby symbol ink."""
    from math import floor
    from collections import defaultdict
    from sheet_layout import inside
    def cells(x,y,u,v):
        i,j=sorted((floor(x/32),floor(u/32)))
        m,n=sorted((floor(y/32),floor(v/32)))
        if (j-i+1)*(n-m+1)>100000:raise ValueError('图面线段范围异常')
        return ((a,b) for a in range(i,j+1)for b in range(m,n+1))
    idx=defaultdict(set)
    for i,m in enumerate(marks):
        for key in cells(*m['box']):idx[key].add(i)
    seen=set()
    for row in records:
        if row['kind']!=4:continue
        for a,b in row.get('lines',()):
            points=(*a,*b)
            ids=set()
            for key in cells(*points):ids.update(idx.get(key,()))
            for i in sorted(ids):
                t=marks[i]
                key=row['view'],row['name'],t['view'],t['label'],t['end']
                if key in seen or not inside(points,t['box']):continue
                seen.add(key)
                yield key


def verify(views,report,proof,call):
    """Keep the same section identifiers. Use their current sheet positions."""
    from collections import Counter
    before=report['section_marks']
    after=obstacles({k:views[k]for k in sorted({m['view']for m in before})},call)
    def labels(marks):return Counter((m['view'],m['label'],m['end'],m['kind'])for m in marks)
    require(labels(before)==labels(after),'剖切标记缺失或引用改变')
    hits=list(conflicts(proof['records'],after))
    require(not hits,'尺寸线或界线压住剖切箭头或代号 '+str(hits[:4]))

def automatic_centers(shape):
    """Main axes get X/Y locations even without a confirmed bore operation.

    A front-view section can otherwise put its arrow through the extension
    of the automatically dimensioned axis. Never infer a datum from it.
    """
    if not shape.get('section') or not shape.get('bounds'):
        return []
    z=shape['bounds'][2][1]
    return [(x,y,z) for row in shape.get('align',()) for x,y in [row['xy']]]
