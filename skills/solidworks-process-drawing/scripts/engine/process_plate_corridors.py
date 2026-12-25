"""Avoid routing a hole position past the wrong aperture."""
from math import dist

from process_chain import require
from process_radius_space import _away
from process_slot_layout import _axis, _crowded, _endpoints
from process_slot_targets import project


def _items(stock,scheme,view):
    return {c['arc']:(project(c['point'],view),stock['front'][c['arc']]['diameter']*view['transform'][12]/2)
            for c in scheme['centers']}


def _obstructions(rows,features,k):
    for i,op in enumerate(rows):
        for rim in op['rims']:
            p,_ = features[rim]
            tip = min(op['tips'],key=lambda t:abs(t[k]-p[k]))
            for key,(q,r) in features.items():
                if key!=rim and _away(q,p,tip)<r+.35:
                    yield i, q


def _gaps(specs,view,k,features,style,body):
    """Paper levels in the free strip between two rows of real openings."""
    j = 1-k
    xs = [_axis(view,s['axis'],x)[1] for s in specs for x in s['ends']]
    left,right = min(xs)-.5,max(xs)+.5
    occupied = sorted((c[j]-r,c[j]+r) for c,r in features.values()
                      if left<=c[k]+r and right>=c[k]-r)
    start = body[j]
    top = body[j+2]
    for lo,hi in occupied+[(top,top)]:
        # Horizontal labels rise above their lines. Rotated ones occupy the left.
        near = start+1.35+(style['height'] if k else 0)
        far = lo-1.35-(style['height'] if not k else 0)
        if far>=near:
            yield (near+far)/2
        start = max(start,hi)


def chains(specs,stock,shape,scheme,view,outside,style,body):
    from process_plate_layout import _location
    k = view['axes'].index(specs[0]['axis'])
    features = _items(stock,scheme,view)

    def place(part,level):
        group = [_location(s,stock,shape,view,level,style) for s in part]
        _endpoints(group,style,k)
        return group

    raw = [_location(s,stock,shape,view,outside,style) for s in specs]
    conflicts = [i for i,_ in _obstructions(raw,features,k)]
    if not conflicts:
        _endpoints(raw,style,k)
        return raw
    # If a continuous external chain pierces a different opening, move the
    # affected consecutive controls together. Never change their measurements.
    left,right = min(conflicts),max(conflicts)+1
    candidates = []
    for level in _gaps(specs[left:right],view,k,features,style,body):
        try:
            inside = place(specs[left:right],level)
            result = place(specs[:left],outside)+inside+place(specs[right:],outside)
        except ValueError:
            continue
        if _crowded(result) or any(_obstructions(result,features,k)):
            continue
        if any(_away(c,*op['tips'])<r+.6 for c,r in features.values() for op in inside):
            continue
        if any(_away(c,*op['tips'])<r+style['height']+.45 and
               (c[1-k]-level)*(1-2*k)>0 and
               abs(c[k]-op['position_mm'][k])<r+style['advance']*len(op['text'])/2
               for c,r in features.values() for op in inside):
            continue
        if any(not (body[1-k]+.5<op['position_mm'][1-k]<body[3-k]-.5) for op in inside):
            continue
        cost = sum(abs(features[key][0][1-k]-level) for q in inside for key in q['rims'])
        for item in inside:
            item['interior'] = True
        candidates.append((cost,result))
    require(candidates,'定位界线穿过其他孔口，未找到内外可读的相邻短链')
    return min(candidates,key=lambda row:row[0])[1]


def separations(scheme,rows):
    """A split must be justified by the measured conflict and a new layout."""
    route = [q for q in rows if q['role'] in ('locate','spacing')]
    specs = [s for s in scheme['controls'] if s['role'] in ('locate','spacing')]
    out,previous = [],{}
    for spec,op in zip(specs,route,strict=True):
        if spec['mode']!='chain':
            continue
        axis = spec['axis']
        if axis in previous:
            earlier = previous[axis]
            gap = min(dist(p,q) for p in earlier['tips'] for q in op['tips'])
            if gap>.003:
                require(bool(earlier.get('interior'))!=bool(op.get('interior')),
                        '同层定位尺寸未接续')
                out.append(dict(axis=axis,station=spec['ends'][0],separation_mm=round(gap,8),
                                reason='avoid_opening'))
        previous[axis] = op
    return out


def shift_width(rows,lines,style):
    """A dimension to the centre of a U slot can run through an odd width digit."""
    for op in rows:
        if op['role']!='width' or len(op['text'])%2==0:
            continue
        k = int(op['type']=='v')
        p = op['position_mm']
        direct = 1 if k==0 else -1
        middle = p[1-k]+direct*style['height']/2
        if not any(abs(a[k]-p[k])<.003 and abs(b[k]-p[k])<.003 and
                   min(a[1-k],b[1-k])<=middle<=max(a[1-k],b[1-k]) for a,b in lines):
            continue
        a,b = (t[k] for t in op['tips'])
        step = style['advance']
        half = len(op['text'])*step/2
        offset = half+.6
        space = (b-a)/2-half-offset
        if space<.2:
            continue
        if op['arrow']=='inside' and space<style['arrow']+.2:
            op['arrow']='outside'
            op['envelope'][k]=round(a-style['tail'],7)
            op['envelope'][k+2]=round(b+style['tail'],7)
        p[k]=round(p[k]+offset,7)
        op['shifted_text']=True
