"""Dimension an unambiguous concentric opening in a drilled plate.

This conservative pass requires a single inner cylinder, one entrance face,
an opposite plane and a rectangle or plain concentric rim. It does not infer
a fit, tolerance or datum.
"""
from math import dist
from turret_reproject import dot


def plate_dimensions(work, geo, adj, faces, views, openings):
    by = {f['j']: f for f in faces}
    occupied = {h['face'] for h in openings}
    by_id = {h['face']: h for h in openings}
    seen = set()
    for pat in work['circles']:
        ring = pat['ring']
        k = pat['view']
        scale = views[k]['scale']
        if len(ring['members']) < 3 or views[k]['type'] in (2, 3):
            continue
        members = [by_id[i] for i in ring['members']]
        if not all(h.get('simple_native') for h in members):
            continue
        start = {h.get('entry_face') for h in members}
        end = {h.get('exit_face') for h in members}
        if len(start) != 1 or len(end) != 1 or None in start | end or start == end:
            continue
        front, back = by[next(iter(start))], by[next(iter(end))]
        if front['code'][0] != 4001 or back['code'][0] != 4001:
            continue
        n = front['props']
        if dot(n, back['props']) > -.99999 or abs(dot(n, ring['normal'])) < .99999:
            continue
        from annular_plate import annulus, dimensions
        body = annulus(faces,ring['members'])
        if body:
            if body['rim'] not in seen:
                seen.add(body['rim'])
                yield from dimensions(body,k,front['j'],geo,adj,views,work['chains'])
            continue
        # Require two full parallel flat sides. A coaxial stack, bevel, slot or
        # another cylindrical feature needs a functional interpretation.
        extra = [f for f in faces if f['code'][0] != 4001 and f['j'] not in occupied]
        if len(extra) != 1 or len(faces) != 7 + len(occupied):
            continue
        pilot, = extra
        if not pilot['rev'] or pilot['code'][0] != 4002 or pilot['j'] in seen:
            continue
        plane = front['j']
        edges = [e for i,e in geo[k].items() if plane in adj[k][i]]
        circles = [e for e in edges if e[1]=='c' and e[5]>359.98 and
                   pilot['j'] in adj[k][e[0]] and dist(e[9], ring['center']) < .002]
        if len(circles) != 1:
            continue
        c, = circles
        if any(t.get('view')==k and c[0] in t['edges'] for t in work['chains']):
            continue
        lines = [e for e in edges if e[1]=='l']
        x = sorted([e for e in lines if abs(e[2]-e[4]) < .001], key=lambda e:e[2])
        y = sorted([e for e in lines if abs(e[3]-e[5]) < .001], key=lambda e:e[3])
        if len(lines) != 4 or len(x) != 2 or len(y) != 2:
            continue
        left,right = x[0][2],x[1][2]
        bottom,top = y[0][3],y[1][3]
        cx,cy,d = c[2:5]
        if min(cx-left,right-cx,cy-bottom,top-cy) <= d*scale/2:
            continue
        if abs(pilot['props'][-1]*2-d) > .001:
            continue
        if any(abs(abs(e[3]-e[5])-(top-bottom))>.002 for e in x):
            continue
        if any(abs(abs(e[2]-e[4])-(right-left))>.002 for e in y):
            continue
        seen.add(pilot['j'])
        yield k, c[0], [
            ('d',[c[0]],(right+20,cy-0.38*(cy-bottom)),d),
            ('h',[x[0][0],c[0]],((left+cx)/2,bottom-11),(cx-left)/scale),
            ('v',[y[0][0],c[0]],(left-11,(bottom+cy)/2),(cy-bottom)/scale),
        ]


def reserve_levels(chains, pilots, limits):
    """Reserve the inner rail for each location rather than stacking it on an overall."""
    for k, _, sizes in pilots:
        for mode, _, point, _ in sizes:
            if mode not in ('h','v'):
                continue
            j = 1 if mode == 'h' else 0
            for task in chains:
                if (task['view'] == k and task['axis'] == mode and
                        task['role'] == 'overall' and abs(task['xy'][j] - point[j]) < 8):
                    outer = point[j] - 9
                    if outer > limits[j] + 4:
                        task['xy'][j] = outer
