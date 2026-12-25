"""Separate true journal eccentricity from axial offsets and oblique pitch."""
from collections import defaultdict
from math import dist
from shaft_ports import land
from association_guard import require


def pairs(faces):
    """Suggest only adjacent journals having one circular section inside the other."""
    previous=defaultdict(list)
    strips=[z for f in faces if (z:=land(f))]
    for z in strips:previous[z['axis'],round(z['interval'][1],4)].append(z)
    for q in strips:
        for p in previous[q['axis'],round(q['interval'][0],4)]:
            off=dist(p['origin'],q['origin'])
            if .001<off<=abs(p['diameter']-q['diameter'])/2+.0001:
                yield p,q,off


def suggestions(faces,keys):
    groups={}
    for p,q,off in pairs(faces):
        a=p['axis']
        group=tuple(sorted(tuple(round(u,4) for u in h['origin']) for h in (p,q)))
        ids=[keys[h['face']] for h in (p,q)]
        if (a,group) in groups:
            groups[a,group].setdefault('other_pairs',[]).append(ids)
            continue
        groups[a,group]=dict(faces=ids,axis=a,offset=round(off,5),
                             vector=[round(v-u,5) for u,v in zip(p['origin'],q['origin'])])
    yield from groups.values()


def _rims(data,k,m,shape):
    from feature_views import _matches
    from turret_patterns import _front
    a=shape['axis']
    for j,g in data.G[k].items():
        if (len(g)<10 or g[1]!='c' or g[10:11]==['section_only'] or
                shape['face'] not in data.A[k][j] or abs(g[4]-shape['diameter'])>.0003 or
                abs(g[5]-360.)>.0005 or not _front(g,m[12]) or
                not _matches(m,g[9],[g[2],g[3],g[6]])):continue
        point=list(g[9])
        if min(abs(point[a]-x) for x in shape['interval'])>.0005:continue
        point[a]=0.
        if dist(point,shape['origin'])<.0005:yield j


def plan(data,faces,actions,resolve,limits,occupied):
    from feature_views import _views,_ok,place_span
    from bore_actions import _measure
    from shaft_flats import _spec
    from analytic_lands import _is_view
    from itertools import product
    seen=set()
    result={}
    for ix,act in enumerate(actions):
        if act['kind']!='shaft_offset':continue
        require(set(act)<={'kind','faces','view','id','spec'} and
                isinstance(act.get('faces'),list) and len(act['faces'])==2,'偏心距须指定两段外圆')
        ids=[resolve(x) for x in act['faces']]
        h=[land(faces[j]) for j in ids]
        require(all(h) and h[0]['axis']==h[1]['axis'] and
                all(_ok(faces[j],'location') for j in ids),'须确认两相互平行的加工轴段')
        axis=h[0]['axis']
        key=axis,tuple(sorted(tuple(round(u,4) for u in t['origin'])for t in h))
        off=dist(h[0]['origin'],h[1]['origin'])
        require(key not in seen and off>.001,'轴线重合或偏心距已受控')
        seen.add(key)
        value=round(off,5)
        sp,tol=_spec({'offset_spec':act.get('spec',{})},'offset',value)
        choices=[]
        for k,edges,m in _views(data,act.get('view')):
            if not _is_view(m,axis):continue
            for j,z in product(*(_rims(data,k,m,t) for t in h)):
                a,b=edges[j],edges[z]
                diff=[abs(u-v) for u,v in zip(a[2:4],b[2:4])]
                dim=int(diff[1]>diff[0])
                if diff[1-dim]>.0002 or abs(diff[dim]-off*m[12])>.0003:continue
                ends=[[g[3-dim]]*2 for g in (a,b)]
                choices.append(dict(view=k,axis='hv'[dim],edges=[j,z],value=value,scale=m[12],
                                    overlap=0.,span=sorted(g[2+dim] for g in (a,b)),endpoints=ends))
        require(choices,'缺少可正视两完整外圆并量得真实偏心距的视图')
        job=place_span(choices,data.views,limits,occupied,spec=sp)
        rings=[dict(center=data.G[job['view']][j][9],diameter=shape['diameter'],
                    bounds=faces[shape['face']]['code'][2]) for j,shape in zip(job['edges'],h)]
        result[ix]=_measure(job,ids[0],'shaft_offset',sp,act.get('id'),rings=rings,axis=job['axis'],
                             model_axis=axis,**tol)
    return result


def readback(rec,proof):
    dm=rec['dimension']
    require(rec['kind']==4 and dm['type']==2 and not dm['hole'] and dm['axis']==proof['axis']
            and abs(dm['value']*1000-proof['value'])<.0005 and len(rec['targets'])==2
            and all(c in (0,1) for c in dm['arc']),'偏心距须量实际圆心，不允许相切或改测方向')
    def match(t,ring):
        if t[0]!='edge' or t[1][0]!='circle':return False
        from math import tau
        g=t[1]
        return (abs(g[4]-tau)<1.e-5 and dist(g[1],ring['center'])<.001 and
                abs(2*g[3]-ring['diameter'])<.001 and abs(g[2][proof['model_axis']])>.999999 and
                sum(f[0]=='face' and f[1]==4002 and dist(f[3],ring['bounds'])<.002 for f in t[2])==1)
    require(any(all(match(t,r) for t,r in zip(rec['targets'],rows))
                for rows in (proof['rings'],proof['rings'][::-1])),'偏心距转挂至其他轴线或截面')
    tol=dm['tolerance']
    require(tol['type']==proof['tol'],'偏心距公差类型改变')
    if proof['limits']:
        lo,hi=proof['limits']
        require(abs(tol['high']*1000-hi)<.00001 and
                (proof['tol']==4 or abs(tol['low']*1000-lo)<.00001),'偏心距偏差改变')
