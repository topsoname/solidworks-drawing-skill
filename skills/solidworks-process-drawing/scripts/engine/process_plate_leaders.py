"""Search real slot arcs and pierced rims together, leaving the chain intact."""
from math import dist, hypot

from process_radius_space import _away, _crosses_box, _meet
from process_slot_layout import _clear, _overlap, _printed, _ref, _xy
from process_slot_leader import path
from process_slot_targets import project


def _label(spec,st):
    prefix,text = _printed(spec)
    if spec['role']=='radius':
        return prefix,text,len(text)*st['advance']/2
    tail = spec['suffix']
    size = (len(text)+1.9+2*len(tail))*st['advance']
    return prefix,prefix+'<MOD-DIAM>'+text[len(prefix):]+tail,size/2


def _ends(center,r,body,half,st,opening_axis,side):
    """Prefer a common outside shelf. Also compare empty internal corridors."""
    k = 1-opening_axis
    h = st['height']
    offset = min(st['first']-h*.75,st['step']*.85)
    shelf = half+st.get('shelf',st['tail']/4)
    ratios = (.68,.86,.52,.455,1.,1.25,1.55,1.9)
    for direct in (-side,side):
        edge = body[k+2 if direct>0 else k]
        for depth in (offset,offset+h):
            if k==1:
                y = edge+direct*depth
                delta = abs(y-st['advance']-center[1])
                for ratio in ratios:
                    for hand in (-1,1):
                        yield [center[0]+hand*(ratio*delta+shelf),y],int(direct==side)
            else:
                x = edge+direct*(depth+half)
                delta = abs(x-direct*shelf-center[0])
                for ratio in ratios:
                    for sign in (-1,1):
                        yield [x,center[1]+sign*ratio*delta+st['advance']],int(direct==side)
    for sy in (-1,1):
        for sx in (-1,1):
            for a,b in ((1.,1.),(1.7,1.),(1.,1.7),(1.7,1.7),(2.5,1.5),(1.5,2.5)):
                dx,dy = r*.7+a*st['step'],r*.7+b*st['step']
                yield [center[0]+sx*(shelf+dx),center[1]+sy*dy+st['advance']],2


def _near_circle(p,r,box):
    return hypot(*(max(box[i]-p[i],0.,p[i]-box[i+2]) for i in (0,1))) < r+.6


def _choices(spec,slot_index,centers,segments,body,frame,reserved,rim,st,k,direction,side):
    prefix,text,half = _label(spec,st)
    is_arc = spec['role']=='radius'
    options = []
    members = [slot_index] if is_arc else spec['members']
    for key in members:
        center,r = centers[key]
        others = [item for ref,item in centers.items() if key!=ref]
        for at,where in _ends(center,r,body,half,st,k,side):
            x,y = at
            box = [x-half-.85,y-.78*st['height'],x+half+.85,y+.78*st['height']]
            if not _clear(box,frame,reserved):
                continue
            if any(_crosses_box(a,b,box,.5) for a,b in rim+segments):
                continue
            if any(_near_circle(p,r0,box) for p,r0 in centers.values()):
                continue
            sign = direction if is_arc else (1 if y-st['advance']>center[1] else -1)
            route = path(center,r,at,half,st,rim,reserved,k if is_arc else 1,sign,segments)
            if route is None:
                continue
            tip,elbow,tail = [route[z+'_mm'] for z in ('tip','elbow','tail')]
            length = dist(tip,elbow)
            near_axis = min(abs(tip[i]-elbow[i]) for i in (0,1))/length
            if near_axis < .39:
                continue
            if any(_away(p,end,elbow)<r0+.8 for p,r0 in others for end in (tip,tail)):
                continue
            item = dict(role=spec['role'],type='r' if is_arc else 'd',value_mm=spec['value_mm'],
                        members=spec['members'],refs=[_ref(key)],text=text,prefix=prefix,
                        leader=route,position_mm=_xy(at),envelope=_xy(box))
            if not is_arc:
                item.update(suffix=spec['suffix'],rim=key)
            # The reference places related notes on the free side of the slot.
            # Avoid an excessive detour if a much shorter internal route exists.
            angle_cost = abs(near_axis-.57)*st['height']*3
            run = length+angle_cost+11*route['witness_crossings']+8*max(0,route['crossings']-1)
            rank = round(run+where*st['step']*2.7,6)
            options.append((rank,item))
    return sorted(options,key=lambda row:(row[0],row[1]['position_mm']))


def _conflicts(a,b):
    if _overlap(a['envelope'],b['envelope']):
        return True
    for p,q in ((a,b),(b,a)):
        arm = p['leader']
        for end in ('tip_mm','tail_mm'):
            if _crosses_box(arm['elbow_mm'],arm[end],q['envelope'],.4):
                return True
    ra,rb = a['leader'],b['leader']
    return any(_meet(ra['elbow_mm'],ra[i],rb['elbow_mm'],rb[j])
               for i in ('tip_mm','tail_mm') for j in ('tip_mm','tail_mm'))


def _choose(choices,style):
    best, solution = float('inf'),None
    choices.sort(key=len)
    estimates = [sum(t[0][0] for t in choices[i+1:]) for i in range(len(choices))]
    def extend(i,score,chosen):
        nonlocal best,solution
        if i==len(choices):
            if score<best:
                best,solution = score,chosen
            return
        for cost,current in choices[i]:
            if cost+score+estimates[i]>=best:
                break
            if any(_conflicts(current,q) for q in chosen):
                continue
            # One short shared line of notices is faster to scan than scattered text.
            new_shelf = bool(chosen) and all(abs(q['position_mm'][1]-current['position_mm'][1])>.01
                                              for q in chosen)
            extend(i+1,score+cost+(style['step']*1.6 if new_shelf else 0.),chosen+[current])
    extend(0,0.,[])
    return solution


def place_leaders(stock,shape,main,scheme,st,frame,reserved,rim,body,witnesses,side,fixed):
    z = main['transform'][12]
    centers = {q['arc']:(project(q['point'],main),z*stock['front'][q['arc']]['diameter']/2)
               for q in scheme['centers']}
    connections = [(centers[a][0],centers[b][0]) for a,b in scheme['links']]
    segments = witnesses+connections
    v = shape['depth']
    k = main['axes'].index(v)
    sense = -1 if shape['slots'][0]['opening'][0]=='+' else 1
    direction = sense if main['transform'][3*v+k]>0 else -sense
    choices = []
    for spec in scheme['controls']:
        if spec['role'] not in ('radius','bore'):
            continue
        key = None
        if spec['role']=='radius':
            group, = [q for q in fixed if q['role']=='width' and q['members']==spec['members']]
            key = shape['slots'][group['slot']]['arc']
        options = _choices(spec,key,centers,segments,body,frame,reserved,rim,st,k,direction,side)
        if not options:
            return None
        for _,row in options:
            row['view'] = main['name']
            if key is not None:
                row['slot'] = group['slot']
        choices.append(options)
    return _choose(choices,st)
