"""Size a horizontal, coaxial shaft from the land projections and section footprints."""
from math import dist, isfinite


def _footprint(span,lands,stations,planes):
    # Stations occupy cross-sections. A plane parallel to the shaft occupies
    # its full length, just like F. Reserve the title area at lower right.
    from turret_projection import centered
    length,dy,dz=span
    height=max(dy,dz)
    if min(span)<=0 or not all(map(isfinite,span)) or length<2.25*height:return
    if not lands or len(planes)>1 or len(stations)>3:return
    if max(t['diameter'] for t in lands)<.8*height:return
    if min(t['diameter'] for t in lands)<=0:return
    usable=1150.
    for scale in (5.,2.,1.,.5,.4,.2,.1):
        gap=(usable-2*scale*(length+height))/4
        if gap<91. or height*scale>128.:continue
        if scale>1 and all(t['diameter']*(2 if scale==5 else 1)>=32. for t in lands):continue
        break
    else:return
    x=27.
    centers={}
    for k,size in zip('RFLB',(height,length,height,length)):
        centers[k]=(x+(scale*size+gap)/2,425.)
        x+=scale*size+gap
    centers=centered(centers,144.,694.)
    long=(centers['B'][0],694.)
    cross=[(centers[k][0],y)for k,y in (('L',694.),('L',144.),('R',144.))]
    return dict(centers=centers,cutscale=1./scale,denominator=1./scale,
                main=cross[0],aux=[long,*cross[1:]])


def propose(scan,targets,seats):
    """No promotion of box work, skew shafts or a fixed user layout."""
    from shop_rules import face_key
    from shaft_ports import land
    actions=targets.get('actions',())
    journals=[t for t in actions if t.get('kind')=='journal']
    if len(journals)<2 or any('xy' in t for t in actions):return
    if any(t.get('kind') not in ('shaft_axis','shaft_length','journal','keyway','gtol',
                                 'finish','datum','requirements') for t in actions):return
    refs={t['face'] for t in journals}
    lands=[land(f) for f in scan.faces if face_key(f) in refs]
    if len(lands)!=len(journals) or not all(lands):return
    if any(t['axis'] or dist(t['origin'],lands[0]['origin'])>.001 for t in lands):return
    if any(h['axis'] or dist(h['center'][1:],lands[0]['origin'][1:])>.001 for h in seats):return
    return _footprint(scan.span,lands,{round(h['center'][0],5) for h in seats},
                      {h['width_axis'] for h in seats})


def ratio(denominator):
    """Supply the actual numerator so the sheet format reads 2:1, not 1:0.5."""
    return (1./denominator,1.) if denominator<1 else (1.,float(denominator))
