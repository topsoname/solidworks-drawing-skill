"""Paper-space layout for a line of U slots and a true thickness projection.

Lengths and edge identities are always taken from the two model loops. Every
dimension placement starts from its two actual measured stations. Horizontal
and vertical layouts use the same signed datum and open-end convention.
"""
from math import dist, isfinite, pi

from process_chain import fields, require
from process_compare import EPS
from process_slot_targets import project
from process_slot_leader import path, rim_lines, witnesses


def style(data):
    fields(data, ('height','advance','first','step','arrow','tail'), ('arrow_width','shelf'))
    require(all(type(x) in (float,int) and isfinite(x) and x > 0 for x in data.values()),
            '请使用本模板实测的字高、字宽、间距和箭头尺寸')
    require(data['step'] > data['height'] and data['first'] >= data['step'],
            '尺寸层间距和首层位置不足')
    return data


def _box(values):
    require(len(values) == 4 and all(type(x) in (int,float) and isfinite(x) for x in values)
            and values[0] < values[2] and values[1] < values[3], '纸面可用区无效')
    return values


def _overlap(a,b):
    return all(min(a[i+2],b[i+2]) > max(a[i],b[i]) for i in (0,1))


def _clear(box, frame, blocked):
    return all(frame[i] <= box[i] and box[i+2] <= frame[i+2] for i in (0,1)) and not any(
        _overlap(box,b) for b in blocked)


def _pt(k,x,y):
    return [x,y] if k == 0 else [y,x]


def _xy(p):
    return [round(x, 7) for x in p]


def _axis(view, i, value):
    k = view['axes'].index(i)
    require(k < 2, '实际控制方向不能是投影深度')
    mat = view['transform']
    return k, 1000*mat[9+k]+mat[12]*value*mat[3*i+k]


def _ref(key, skin='front'):
    return dict(edge=key,skin=skin)


def _rim(stock, shape, axis, level, view, perpendicular):
    """Select the extremal flat that offers the shortest physical witness."""
    found = []
    k = view['axes'].index(axis)
    for key, (i,x) in shape['flats'].items():
        if i != axis or abs(x-level) > EPS:
            continue
        points = [project(p,view) for p in stock['front'][key]['segment']]
        a,b = sorted(p[1-k] for p in points)
        found.append((max(a-perpendicular,perpendicular-b,0),a-b,a,b,key))
    require(found, '起算边没有可见实线')
    best = sorted(found)
    require(len(best)==1 or best[0][:-1]!=best[1][:-1], '极限位置有重叠的起算边')
    return _ref(best[0][-1])


def _printed(spec):
    number = ('%.6f'%spec['value_mm']).rstrip('0').rstrip('.')
    prefix = str(spec['quantity'])+'-' if spec.get('quantity',1)>1 else ''
    return prefix, prefix+('R' if spec['role']=='radius' else '')+number


def _linear(spec, view, refs, ends, level, st, *, outside=0):
    k = view['axes'].index(spec['axis'])
    a,b = sorted(ends)
    require(abs((b-a)-spec['value_mm']*view['transform'][12]) < .001,
            '投影跨度与实测标注不符')
    prefix, text = _printed(spec)
    space = len(text)*st['advance']
    # On a new sheet, allow room for the two arrow bases before native
    # glyphs exist. A later ink check is made on the real displayed text.
    base_gap = st.get('arrow_width', st['arrow']/4)
    from process_turning_tips import crowded
    arrow = 'outside' if crowded(b-a,max(space,base_gap),st['arrow'],st['height']) else 'inside'
    x = (a+b)/2
    if arrow == 'outside' and (outside or b-a < space+.8):
        direction = outside or 1
        x = (b if direction > 0 else a)+direction*(st['tail']+space/2+st['advance']/2)
    at = _pt(k,x,level)
    tips = [_pt(k,q,level) for q in (a,b)]
    spread = st['tail'] if arrow == 'outside' else 0.
    lo,hi = min(a-spread,x-space/2),max(b+spread,x+space/2)
    # Keep an envelope for lane selection. Native ink decides final contact.
    box = ([lo,level-1,hi,level+st['height']+1] if k == 0 else
           [level-st['height']-1,lo,level+1,hi])
    return dict(role=spec['role'], view=view['name'], refs=refs, axis=spec['axis'],
                type='hv'[k], value_mm=spec['value_mm'], prefix=prefix, text=text, arrow=arrow,
                position_mm=_xy(at), tips=[_xy(t) for t in tips], envelope=_xy(box),heads=[1,1])


def _endpoints(fixed, st, k):
    """A flipped arrow pointing into a neighbour cannot occupy its arrowhead.

    Only replace the common point, keeping the free ends and the original
    measurements. Tips are sorted in actual sheet coordinates.
    """
    spans = sorted((q for q in fixed if q['role'] in ('origin','pitch','locate','spacing')),
                   key=lambda q:q['tips'][0][k])
    if len(spans)>1:
        for index,q in enumerate(spans):
            if q['arrow']!='outside':
                continue
            a,b = [p[k] for p in q['tips']]
            width = st['advance']*len(q['text'])
            if b-a > width+.30:
                # Both ends can be dots. Keep the number centred before
                # rejecting a chain because the first estimate moved its text.
                q['position_mm'][k] = round((a+b)/2,7)
            elif index==0:
                q['position_mm'][k] = round(a-st['tail']-width/2-st['advance']/2,7)
                q['envelope'][k] = round(q['position_mm'][k]-width/2,7)
    for a,b in zip(spans,spans[1:]):
        require(dist(a['tips'][1],b['tips'][0]) < .003, '未接续的槽心尺寸')
        if 'outside' not in (a['arrow'],b['arrow']):
            continue
        center = a['tips'][1][k]
        for q,i in ((a,1),(b,0)):
            clearance = abs(q['position_mm'][k]-center)-st['advance']*len(q['text'])/2
            require(clearance>.15 and (center-q['position_mm'][k])*(2*i-1)>0,
                    '共端的窄段数字需向链端外置')
            q['heads'][i] = 3
            q['envelope'][2*i+k] = center


def _main(stock, shape, main, scheme, st, lane, row_side):
    slots = shape['slots']
    u,v = shape['across'],shape['depth']
    k = main['axes'].index(u)
    near,far = [_axis(main,u,x)[1] for x in shape['bounds'][u]]
    if scheme['datums']['origin'][0] == '+':
        near,far = far,near
    mouth,back = [_axis(main,v,x)[1] for x in shape['bounds'][v]]
    if slots[0]['opening'][0] == '+':
        mouth,back = back,mouth
    du = 1 if far > near else -1
    dv = 1 if back > mouth else -1
    first, step = st['first'],st['step']
    chain_first = first+(step if lane < 0 else 0)
    base = back if lane == 1 else mouth
    offset = lane*dv
    chain = scheme['datums']['positioning']=='chain'
    count = 1 if chain else len(slots)
    row_edge = near if row_side == -1 else far
    j = 0
    fixed = []
    for spec in scheme['controls']:
        role = spec['role']
        if role not in ('overall','row','origin','pitch'):
            continue
        axis = spec['axis']
        ends = [_axis(main,axis,q)[1] for q in spec['ends']]
        if role=='overall':
            level = base+offset*(chain_first+count*step) if axis==u else row_edge+row_side*du*(first+step)
            refs = [_rim(stock,shape,axis,x,main,level) for x in spec['ends']]
        elif role=='row':
            level = row_edge+row_side*du*first
            i = min(spec['candidates'],key=lambda p:abs(project(slots[p]['center'],main)[k]-level))
            refs = [_rim(stock,shape,v,spec['datum'],main,level),_ref(slots[i]['arc'])]
        else:
            level = base+offset*(chain_first+(0 if chain else j*step))
            j += 1
            if role=='origin':
                refs = [_rim(stock,shape,u,spec['datum'],main,level),_ref(slots[spec['slot']]['arc'])]
            else:
                refs = [_ref(slots[i]['arc']) for i in spec['slots']]
        fixed.append(_linear(spec,main,refs,ends,level,st))
    if chain:
        _endpoints(fixed,st,k)
    return fixed, (k,du,dv,mouth,back,near,far)


def _thickness(stock, shape, side, scheme, st, vertical):
    """Find a real edge visible from the side, and both actual skin lines."""
    z = stock['axis']
    axis = side['axes'][2]
    k = side['axes'].index(z)
    high = side['transform'][3*axis+2] > 0
    depth = shape['bounds'][axis][int(high)]
    borders = []
    for key,(a,x) in shape['flats'].items():
        if a == axis and abs(x-depth) <= EPS:
            ends = [project(p,side) for p in stock['front'][key]['segment']]
            lo,hi = sorted(p[1-k] for p in ends)
            borders.append((lo,hi,key))
    require(borders,'板厚投影没有实际端边')
    # A corner chamfer shortens the reference edge. Start the dimension lane
    # from the projected overall, not from the end of that shortened segment.
    common = side['axes'][1-k]
    low,top = sorted(_axis(side,common,x)[1] for x in shape['bounds'][common])
    middle = (low+top)/2
    level = low-st['first'] if vertical < 0 else top+st['first']
    at_end = min(borders,key=lambda p: min(abs(level-x) for x in p[:2]))
    a,b,wall = min(borders,key=lambda p:(max(p[0]-middle,middle-p[1],0.),p[0]-p[1],p[0]))
    target = middle if a+st['height'] < middle < b-st['height'] else (a+b)/2
    require(b-a > st['height'], '板厚投影太短，需核对非加工符号的落点')
    spec, = [q for q in scheme['controls'] if q['role']=='thickness']
    values = [_axis(side,z,x)[1] for x in stock['levels']]
    skins = ['back','front'] if stock['normal'][0]=='+' else ['front','back']
    refs = [_ref(at_end[2],s) for s in skins]
    options = []
    for sign in (1,0,-1):
        d = _linear(spec,side,refs,values,level,st,outside=sign)
        if d not in options:
            options.append(d)
    symbols = []
    for i,x in enumerate(values):
        outward = 1 if x > values[1-i] else -1
        angle = -outward*pi/2 if k == 0 else (0. if outward>0 else pi)
        p = _pt(k,x,target)
        symbols.append(dict(view=side['name'],ref=_ref(wall,skins[i]),position_mm=_xy(p),
                            angle=angle,outward=_pt(k,outward,0)))
    return options,symbols


def _centers(main,shape,scheme):
    n = len(scheme['order'])
    return dict(view=main['name'], refs=[_ref(shape['slots'][i]['arc']) for i in scheme['order']],
                style=3 if n>1 else 2, connections=int(n>1), extensions=True)


def _pairs(shape, main, width, radius, basis, st, frame, blocked, rim, extensions=()):
    """Prefer the same representative for width and radius. Respect real paper space."""
    k,du,dv,mouth,back,near,far = basis
    members = width['members']
    require(set(members)==set(radius['members']), '槽宽与圆弧控制组不符')
    slots = shape['slots']
    centers = [project(s['center'],main) for s in slots]
    prefix,text = _printed(radius)
    text_half = len(text)*st['advance']/2
    scale = main['transform'][12]
    result = []
    for i in members:
        slot,c = slots[i],centers[i]
        r = scale*slot['radius']
        x,y = c[k],c[1-k]
        gap = min(x-min(near,far),max(near,far)-x)
        travel = sum(abs(x-centers[j][k]) for j in members)
        size = _linear(width,main,[_ref(t) for t in slot['sides']], [x-r,x+r],
                       mouth-dv*st['first'],st)
        if not _clear(size['envelope'],frame,blocked):
            continue
        size.update(slot=i,members=members)
        for direction in (-1,1):
            sign = direction*du
            away = abs(x-(near if direction<0 else far))
            outside = away+text_half+st['height']-r
            offsets = ((st['first']-st['height'],st['first']-.5),
                        (st['first']-1.,st['step']-1.), (st['step'],st['height']+1.),
                        (st['first']+st['height'],st['first']), (st['first'],st['step']*2),
                        (outside,st['height']+1.), (outside,st['first']+st['height']))
            extra = ((outside+i*st['height'],b*st['height'])
                     for i in (0,.6,1.2,1.8,2.4) for b in (1.,1.5,2.,2.25,2.5,3.,3.5,4.))
            for a,b in dict.fromkeys((*offsets,*extra)):
                p = _pt(k,x+sign*(r+a),y+dv*(r+b))
                box = [p[0]-text_half-1,p[1]-st['height']*.76,
                       p[0]+text_half+1,p[1]+st['height']*.76]
                if not _clear(box,frame,blocked):
                    continue
                def projects(axis,value,extra):
                    return box[axis]-extra < value < box[axis+2]+extra
                if any(projects(k,a0,1.) for a0 in (near,far)) or any(
                        projects(1-k,a0,1.) for a0 in (mouth,back)):
                    continue
                if any(projects(k,q[k],.5) for q in centers):
                    continue
                # An arrow from the current centre must stay on its own side
                # of other arc centres. Try the other flank before changing slots.
                if any(0 < sign*(q[k]-x) < r+a+slots[j]['radius']*scale
                       for j,q in enumerate(centers) if j!=i):
                    continue
                if any(dist(q,p) < slots[j]['radius']*scale+text_half+1 for j,q in enumerate(centers)):
                    continue
                route = path(c,r,p,text_half,st,rim,blocked+[size['envelope']],1-k,dv,extensions)
                if route is None:
                    continue
                leader = dict(leader=route,role='radius', view=main['name'], type='r',
                              refs=[_ref(slot['arc'])], value_mm=radius['value_mm'],prefix=prefix,
                              text=text, slot=i, members=members, position_mm=_xy(p), envelope=_xy(box))
                run = dist(route['elbow_mm'],route['tip_mm'])
                tight = max(0.,st['height']*.5-route['corner_clearance_mm'])
                offset = abs(b-st['first']+.5)+abs(a-st['first']+st['height'])
                # Keep the preferred compact offset on a clear interior.
                # For external notes trade a little length for a clearer corner.
                travel_cost = 4*tight+(run+.18*offset if route['crossings'] else offset)
                score = (route['crossings']+route['witness_crossings'],route['crossings'],
                         int((p[1-k]-back)*dv>0), round(travel,6),round(travel_cost,6),
                         away>gap+EPS,members.index(i),direction)
                result.append((score,size,leader))
    return sorted(result,key=lambda item:item[0])


def _outline(stock, view):
    points = [project(p,view) for group in ('front','back')
              for e in stock[group].values() for p in e.get('segment',[])]
    return [op(p[i] for p in points) for op in (min,max) for i in (0,1)]


def _crowded(rows):
    """Neighbouring short segments may need native dot endpoints on their shared chain."""
    for i,a in enumerate(rows):
        for b in rows[i+1:]:
            if _overlap(a['envelope'],b['envelope']):
                return True
    return False


def arrange(stock, shape, main, side, scheme, paper):
    """Plan a compact visible pair at the verified scale. Actual ink still needs checking."""
    fields(paper, ('frame','reserved','style'))
    st = style(paper['style'])
    frame = _box(paper['frame'])
    blocked = [_box(x) for x in paper['reserved']]
    rim = rim_lines(stock,main)
    body, end = _outline(stock,main),_outline(stock,side)
    require(_clear(body,frame,blocked+[end]) and _clear(end,frame,blocked),
            '主视或板厚投影与图框、留用区或其他视图冲突')
    if 'links' in scheme:
        from process_plate_layout import arrange_plate
        return arrange_plate(stock,shape,main,side,scheme,st,frame,blocked,rim,body,end)
    widths = [q for q in scheme['controls'] if q['role']=='width']
    radii = [q for q in scheme['controls'] if q['role']=='radius']
    for lane in (1,-1):
        for row_side in (-1,1):
            fixed, basis = _main(stock,shape,main,scheme,st,lane,row_side)
            if _crowded(fixed) or any(not _clear(q['envelope'],frame,blocked+[end]) for q in fixed):
                continue
            extensions = witnesses(fixed,body,[project(s['center'],main) for s in shape['slots']])
            taken = blocked+[q['envelope'] for q in fixed]
            for flank in (-1,1):
                opts, symbols = _thickness(stock,shape,side,scheme,st,flank)
                t = next((q for q in opts if _clear(q['envelope'],frame,taken+[body])),None)
                if not t:
                    continue
                reserved = taken+[t['envelope'],end]
                pairs = []
                for width,radius in zip(widths,radii,strict=True):
                    choices = _pairs(shape,main,width,radius,basis,st,frame,reserved,rim,extensions)
                    if not choices:
                        break
                    _,w,r = choices[0]
                    reserved.extend([w['envelope'],r['envelope']])
                    pairs.extend([w,r])
                else:
                    dimensions = fixed+pairs+[t]
                    return dict(dimensions=dimensions,rim_mm=rim,centers=_centers(main,shape,scheme),
                                skins=symbols,chain_opposite_mouth=lane>0,
                                row_near_origin=row_side<0,main_box=_xy(body),side_box=_xy(end))
    raise ValueError('当前比例与空白未找到完整排布，需调整视图或尺寸端点')
