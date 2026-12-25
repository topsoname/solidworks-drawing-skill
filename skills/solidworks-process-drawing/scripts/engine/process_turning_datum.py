"""Rebuild the signed station chain from measured dimensions, by physical face.

The model axis fixes the sign, including in a reversed or vertical projection.
For a single-end scheme, a length may run from the datum or continue an
already located station. It must not start a second chain at the far end.
"""
from collections import defaultdict
from process_chain import require


def measure_stations(plan, rows):
    """Use the observed edges and spans, not the proposed label positions."""
    root=plan.get('datum_face')
    coords={item['face']:item['coordinate'] for item in plan['planes']}
    ends=plan['outer_faces'][::len(plan['outer_faces'])-1]
    require(len(ends)==2 and ends[0]!=ends[1],'缺少两个实际端面')
    issues=[]
    if root is None:
        return dict(complete=True,mode='explicit_split',checkpoints=[])
    require(root in ends,'共同轴向基准应为本序已选的端面')
    sign=1 if ends[0]==root else -1
    far=ends[1] if sign>0 else ends[0]
    start=coords[root]
    incoming=defaultdict(list)
    index={}
    for item in rows:
        if item.get('reference'):
            continue
        a,b=item['faces'][::sign]
        require(a in coords and b in coords and sign*(coords[b]-coords[a])>0 and item['span']>0,
                '不能按标注次序还原两基准面')
        incoming[b].append((a,item))
    located={root:0.}
    for b in sorted((i for i in coords if i!=root),key=lambda i:(sign*coords[i],i)):
        hits=incoming[b]
        if len(hits)!=1:
            issues.append(dict(kind='station_origin',target=b,count=len(hits),
                               names=[item['name'] for a,item in hits]))
            continue
        a,row=hits[0]
        if a not in located or (b==far and a!=root):
            issues.append(dict(kind='station_restart',origin=a,target=b,name=row['name']))
            continue
        value=round(located[a]+sign*row['span'],7)
        if abs(start+value-coords[b])>.0001:
            issues.append(dict(kind='station_offset',target=b,observed_mm=value,
                               required_mm=round(coords[b]-start,7),name=row['name']))
            continue
        located[b]=value
        index[b]=dict(origin=a,target=b,offset_mm=value,name=row['name'],view=row.get('view'))
    recesses=[]
    for d in plan['axial']:
        if 'entry' not in d:
            continue
        a,b=d['entry'],d['target']
        if b not in index or a not in located:
            issues.append(dict(kind='recess_unlocated',entry=a,target=b))
            continue
        depth=round(abs(located[b]-located[a]),7)
        recess=dict(entry=a,floor=b,depth_mm=depth,offset_mm=located[b],
                    dimension=index[b]['name'])
        if index[b].get('view'):
            recess['view']=index[b]['view']
        if index[b]['origin']!=root or abs(depth-d['depth_mm'])>.0001:
            issues.append(dict(kind='recess_datum',**recess))
        recesses.append(recess)
    return dict(complete=not issues,mode='single_end',datum_face=root,datum_mm=start,
                stations=list(index.values()),recesses=recesses,checkpoints=issues)
