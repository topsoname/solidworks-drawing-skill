"""Match surviving repeated counterbores to a unique full-depth Hole Wizard seed."""
from collections import defaultdict
from math import dist,pi

def repeated_counterbores(raw,ff,holes,used):
    kinds={name for name,typ in raw.get('features',()) if typ in ('CirPattern','LPattern')}
    seeds=[h for h in holes if h.get('wizard') and h['kind']=='cb' and h['through']
           and h['exit'] in ff and h['entry'] in ff and h.get('cb_depth')]
    if not kinds or not seeds:return []
    parents=raw.get('pattern_parents',{})
    bores=raw.get('bores',{})
    # A step is admissible only where both complete inner cylinders share the same full annular land.
    caps=defaultdict(list)
    for j,f in ff.items():
        if j in used or f['ft'] not in kinds or not f.get('rev') or f['code'][0]!=4002:continue
        links=bores.get(str(j),bores.get(j,()))
        if len(links)!=2 or any(len(pair)!=2 or j not in pair for pair in links):continue
        ends=[p for pair in links for p in pair if p!=j]
        if len(set(ends))!=2 or any(p not in ff or ff[p]['code'][0]!=4001 for p in ends):continue
        for a,b in (ends,ends[::-1]):
            if ff[a]['ft']==f['ft']:caps[a].append((j,b))
    results=[]
    for shoulder,pairs in caps.items():
        if len(pairs)!=2:continue
        (i,opening),(j,exit_face)=sorted(pairs,key=lambda q:-ff[q[0]]['props'][6])
        if i in used or j in used or opening==exit_face:continue
        inner,outer=ff[j],ff[i]
        if inner['ft']!=outer['ft']:continue
        owner=parents.get(inner['ft'])
        d,w=[2*f['props'][6] for f in (inner,outer)]
        if not (0<d<w and abs(ff[shoulder]['code'][1]-pi*(w*w-d*d)*.25)<.01):continue
        matches=[]
        for h in seeds:
            if owner is not None and h['feature'] not in owner:continue
            if h['entry']!=opening or h['exit']!=exit_face or abs(h['cb']-w)>.002 or abs(h['d']-d)>.002:continue
            axis=h['depth_axis'];k=max(range(3),key=lambda t:abs(axis[t]))
            if abs(abs(axis[k])-1)>1.e-8:continue
            sign=1 if axis[k]>0 else -1
            if any(abs(ff[t]['props'][k]-orient*sign)>1.e-6 for t,orient in ((opening,-1),(exit_face,1),(shoulder,-1))):continue
            a,b,c=[ff[t]['code'][2][k] for t in (opening,shoulder,exit_face)]
            if abs((b-a)*sign-h['cb_depth'])>.001 or (c-b)*sign<.001:continue
            if any(abs(f['code'][1]-pi*dia*abs(y-x))>.012 or
                   dist([f['code'][2][k],f['code'][2][k+3]],sorted([x,y]))>.002
                   for f,dia,x,y in ((outer,w,a,b),(inner,d,b,c))):continue
            if any(abs(abs(f['props'][k+3])-1000)>.001 for f in (inner,outer)):continue
            xyz=list(outer['props'][:3]);xyz[k]=a
            if any(abs(xyz[t]-inner['props'][t])>.001 for t in range(3) if t!=k):continue
            if dist(xyz,h['xyz'])<.002:continue
            matches.append(dict(h,id=j,faces=sorted([i,j]),xyz=xyz,source='pattern',
                                seed=h['id'],pattern=inner['ft'],shoulder=shoulder))
        if len(matches)==1:
            results.append(matches[0]);used.update([i,j])
    return results

def paired_plain_holes(raw,ff,holes):
    """Recover plain circular-pattern copies from equal entry/exit planes and one actual parent."""
    parents=raw.get('pattern_parents',{})
    seeds=[h for h in holes if h['wizard'] and h['kind']=='diameter' and h['through']]
    fixed=0
    for item in holes:
        if item['source']!='profile' or item['kind']!='diameter' or not item['through']:continue
        parent=parents.get(item['feature'],())
        candid=[h for h in seeds if h['feature'] in parent and abs(h['d']-item['d'])<.001 and
                {h['entry'],h['exit']}=={item['entry'],item['exit']} and
                abs(abs(sum(a*b for a,b in zip(item['depth_axis'],h['depth_axis'])))-1)<1.e-6]
        if len(candid)!=1:continue
        h=candid[0];axis=h['depth_axis'];loc=item['xyz']
        s=sum((x-y)*v for x,y,v in zip(h['xyz'],loc,axis))
        point=[x+s*v for x,v in zip(loc,axis)]
        if dist(h['xyz'],point)<.002:continue
        if any(abs(ff[j]['code'][1]-ff[h['id']]['code'][1])>.01 for j in item['faces']):continue
        item.update(pattern=item['feature'],source='pattern',seed=h['id'],feature=h['feature'],wizard=True,
                    entry=h['entry'],exit=h['exit'],depth_axis=axis,xyz=point)
        fixed+=1
    return fixed
