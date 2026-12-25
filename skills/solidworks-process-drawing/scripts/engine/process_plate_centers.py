"""Verify the actual native centre strokes between adjacent plate stations."""
from math import dist

from process_chain import require
from process_compare import _vector
from process_rough_stations import _eq, _match, _project
from process_slot_targets import _paper, actual_edge, project


def plate_marks(view, scheme):
    """Partition the two-direction network without duplicate marks at crossings."""
    result = []
    for group in scheme['components']:
        joined = len(group)>1
        result.append(dict(view=view['name'],refs=[dict(edge=k,skin='front') for k in group],
                           style=3 if joined else 2,connections=int(joined),extensions=True,
                           links=[pair for pair in scheme['links'] if pair[0] in group]))
    return result


def with_strokes(proof, views):
    """Supplement the generic proof with the live display of each connected set."""
    from turret_sw_centers import pair_lines
    seen = {}
    for vw in views.values():
        for ann in vw.GetAnnotations or ():
            if ann.GetType!=13 or ann.Visible!=1:
                continue
            key = vw.GetName2,ann.GetName
            require(key not in seen and not ann.IsDangling,'原生中心符号重复或悬空')
            seen[key] = [[round(v,6) for v in p] for p in pair_lines(ann.GetSpecificAnnotation)]
    entries = []
    for r in proof['auxiliary']:
        if r['kind']==13 and r['visible']==1:
            key = r['view'],r['name']
            require(key in seen,'实际显示缺少中心符号')
            r = dict(r,plate_strokes_mm=seen.pop(key))
        entries.append(r)
    require(not seen, '中心符号与原生关联记录不一致')
    return dict(proof,auxiliary=entries)


def _covered(p,q,strokes,first,last):
    """An isolated dash at the midpoint cannot prove the whole interval."""
    k = 0 if abs(p[0]-q[0])>abs(p[1]-q[1]) else 1
    if abs(p[1-k]-q[1-k])>.003 or last<=first+.003:
        return False
    sign = 1 if q[k]>p[k] else -1
    ranges = []
    for line in strokes:
        if max(abs(v-p[1-k]) for v in line[1-k::2])>.003:
            continue
        a,b = sorted(sign*(v-p[k]) for v in line[k::2])
        if b>first-.003 and a<last+.003:
            ranges.append((a,b))
    reach = first
    for a,b in sorted(ranges):
        if a>reach+.003:
            return False
        reach = max(reach,b)
        if reach>=last-.003:
            return True
    return False


def _arms(key,placed,radius,segments,unit,links):
    p = placed[key]
    adjacent = {b if key==a else a for a,b in links if key in (a,b)}
    require(unit>.01 and 2*unit<=radius+.003,'中心十字过大，延伸线未穿过孔口')
    for k in (0,1):
        for sign in (-1,1):
            q = p[:]
            q[k] += sign
            require(_covered(p,q,segments,0.,unit),'原生中心十字不完整')
            if any(abs(placed[i][1-k]-p[1-k])<.003 and (placed[i][k]-p[k])*sign>0
                   for i in adjacent):
                continue
            require(_covered(p,q,segments,2*unit,radius+unit),
                    '孔口延伸线没有从十字外侧连续伸出轮廓 '+str(p))


def shared_centers(stock, view, auxiliary, scheme):
    rows = [r for r in auxiliary if r['kind']==13]
    require(len(rows)==len(scheme['components']), '槽和孔的中心符号组数量不符')
    groups = {frozenset(g) for g in scheme['components']}
    points = {c['arc']:c['point'] for c in scheme['centers']}
    coords, paths = {}, []
    for r in rows:
        require(r['view']==view['name'] and r['visible']==1, '中心符号所在视图或可见性不符')
        data = r['native_center']
        keys = [actual_edge(stock,t)[0] for t in r['targets']]
        group = frozenset(keys)
        require(group in groups and len(group)==len(keys)==len(data['positions']),
                '中心符号未对应到唯一完整的同排槽和孔')
        groups.remove(group)
        wanted = (3,1) if len(keys)>1 else (2,0)
        require((data['style'],data['connections'])==wanted and data['extensions'] is True and
                data['font'] is True and _eq(data['rotation'],0.,1.e-6), '原生中心符号样式错误')
        positions = list(data['positions'])
        mat = view['transform']
        placed = {}
        for key in keys:
            p = points[key]
            xy = placed[key] = project(p,view)
            candidates = [v for v in positions if dist(_paper(_vector(v,3),view),xy)<=.001 and
                          _match(v[2]*mat[12],_project(p,2,mat))]
            require(len(candidates)==1,'槽底或孔口中心符号的实际圆心或投影深度不符')
            coords[key] = candidates[0]
            positions.remove(candidates[0])
        segments = [_vector(s,4) for s in r.get('plate_strokes_mm',[])]
        require(segments,'缺少板件原生中心线的实际显示线段')
        unit = data['size']*mat[12]
        for key in placed:
            radius = stock['front'][key]['diameter']*mat[12]/2
            _arms(key,placed,radius,segments,unit,scheme['links'])
        for a,b in scheme['links']:
            if a not in group:
                continue
            p,q = placed[a],placed[b]
            require(_covered(p,q,segments,2*unit,dist(p,q)-2*unit),
                    '共线孔槽中心未接通 '+str([p,q]))
            ends = [[round(c,6) for c in x] for x in (p,q)]
            paths.append(dict(ends_mm=ends,axis='horizontal' if _match(p[1],q[1]) else 'vertical'))
    require(not groups and set(coords)==set(points) and len(paths)==len(scheme['links']),
            '原生孔槽连接关系有缺项')
    return coords,paths
