"""Nominal dimensions of a flat, concentric annulus with plain through holes."""
from math import dist, pi
from turret_reproject import dot, unit


def annulus(faces, members):
    """Reject steps, chamfers, extra openings, eccentricity and partial cylinders."""
    if len(set(members)) < 3:
        return
    planes = [f for f in faces if f['code'][0] == 4001]
    cylinders = [f for f in faces if f['code'][0] == 4002]
    if (len(planes) != 2 or len(cylinders) != len(set(members))+2
            or len(faces) != len(cylinders)+2):
        return
    inner = [f for f in cylinders if f.get('rev') and f['j'] not in members]
    outer = [f for f in cylinders if f.get('rev') is False and f['j'] not in members]
    if len(inner) != 1 or len(outer) != 1:
        return
    axis = planes[0]['props']
    i = max(range(3), key=lambda j: abs(axis[j]))
    if abs(axis[i]) < .99999999 or dot(axis, planes[1]['props']) > -.99999999:
        return
    ends = [f['code'][2][i] for f in planes]
    thickness = abs(ends[1]-ends[0])
    if thickness < .002:
        return
    bore, rim = inner[0], outer[0]
    for f in cylinders:
        p = f['props']
        box = f['code'][2]
        if (abs(dot(unit(p[3:6]),axis)) < .99999999 or
                dist([box[i],box[i+3]], sorted(ends)) > .002 or
                abs(f['code'][1]-2*pi*p[6]*thickness) > .05):
            return
    if (bore['props'][6] >= rim['props'][6] or
            any(abs(bore['props'][j]-rim['props'][j]) > .001 for j in range(3) if j != i)):
        return
    return dict(bore=bore['j'], rim=rim['j'], planes=[f['j'] for f in planes],
                thickness=thickness, outside=2*rim['props'][6], inside=2*bore['props'][6])


def dimensions(body, front, plane, geo, adj, views, chains):
    """Use actual circular model edges in the end view and both rims in a side view."""
    def edge(k, face, end):
        found = [e for i,e in geo[k].items() if e[1]=='c' and e[5]>359.98
                 and face in adj[k][i] and end in adj[k][i]]
        if len(found)==1:
            return found[0]

    rim = edge(front,body['rim'],plane)
    bore = edge(front,body['bore'],plane)
    if not rim or not bore:
        return
    x,y = rim[2:4]
    radius = rim[4]*views[front]['scale']/2
    used = {i for t in chains if t['view']==front for i in t['edges']}
    for e, sign in ((rim,1),(bore,-1)):
        if e[0] not in used:
            point = x+sign*(radius+19), y-.55*radius
            yield front,e[0],[('d',[e[0]],point,e[4])]

    for k in geo:
        if k == front or views[k]['type'] in (2,3):
            continue
        a,b = (edge(k,body['rim'],p) for p in body['planes'])
        if not a or not b:
            continue
        scale = views[k]['scale']
        dx,dy = abs(a[2]-b[2]),abs(a[3]-b[3])
        if min(dx,dy) > .001 or abs(max(dx,dy)/scale-body['thickness']) > .002:
            continue
        mode = 'h' if dx > dy else 'v'
        if any(t['view']==k and t['axis']==mode and t['role']=='overall' for t in chains):
            return
        margin = a[4]*scale/2+14
        x,y = (a[2]+b[2])/2,(a[3]+b[3])/2
        point = (x,y-margin) if mode=='h' else (x-margin,y)
        yield k,a[0],[(mode,[a[0],b[0]],point,body['thickness'])]
        return


def simple_annulus(part):
    wizards = part.get('wizards', ())
    if not wizards or not all(w.get('type')=='SketchHole' and w.get('EndCondition')==1
                              and len(w.get('codes',()))==1 for w in wizards):
        return None
    return annulus(part['faces'], [w['codes'][0] for w in wizards])


def audit_sizes(part, policy, geometry):
    """Credit only visible native measures attached to the actual boundary faces."""
    body = simple_annulus(part)
    if not body:
        return []
    requirements = {'outside':'外径', 'inside':'中心孔直径', 'thickness':'厚度'}
    checks = {key:dict(role=key,label=label,mm=round(body[key],4),matches=[])
              for key,label in requirements.items()}
    for page in geometry:
        for view, mapping in page['adj'].items():
            adj = {int(i):set(faces) for i,faces in mapping.items()}
            for name, mark in policy['items'][view]['ann'].items():
                dim = mark.get('dimension',{})
                if (mark.get('visible')!=1 or mark['kind']!=4 or dim.get('hole')
                        or 'value' not in dim or dim.get('par')):
                    continue
                targets = [adj[i] for i in mark.get('objects',()) if type(i)==int and i in adj]
                key = None
                if dim['type']==6 and len(targets)==1:
                    if body['rim'] in targets[0]:
                        key = 'outside'
                    elif body['bore'] in targets[0]:
                        key = 'inside'
                elif dim['type']==2 and len(targets)==2:
                    ends = set(body['planes'])
                    if (all(len(t & ends)==1 for t in targets)
                            and ends <= targets[0] | targets[1]):
                        key = 'thickness'
                if key and abs(dim['value']*1000-body[key])<.002:
                    checks[key]['matches'].append(dict(view=view,name=name))
    return list(checks.values())
