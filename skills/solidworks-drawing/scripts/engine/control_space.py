"""Paper footprints for a diameter including its fit, deviations and axis control."""
from geometric_frames import normalize,material_field


def frame_mm(frames):
    """Plan from 3.5 mm text and 7 mm rows. The native readback still governs."""
    rows=normalize(frames)
    def length(n,refs):
        n,modifier=material_field(n)
        icons=(5.3 if n.startswith('D') else 0.)+(5.5 if modifier else 0.)
        width=7.+max(7.,3.15+2.05*len(n.removeprefix('D'))+icons)
        return width+sum(max(7.,3.2+2.05*len(d)) for d in refs)
    return 1.+max(length(n,ds)for _,n,ds in rows),len(rows)*7.


def allowance(value,spec,prefix,controls):
    """Half length along the axis, offsets on the text and back sides of its line."""
    digits=spec.get('precision')
    text=f'{value:.{digits}f}' if type(digits)is int and 0<=digits<=8 else f'{value:g}'
    width=len(prefix.replace('<MOD-DIAM>','00')+text)*2.055
    if spec.get('envelope'):width+=5.4
    above=4.2
    if spec.get('fit'):width+=(2+len(spec['fit']))*2.055
    if spec.get('limits'):
        width+=(max(len(f'{x:+g}')for x in spec['limits']))*2.055
        if spec.get('tol')!=4:above+=4.2
    if spec.get('tol')==1 or spec.get('reference'):width+=4.5
    below=.6
    for item in controls:
        if item['kind']=='gtol':
            w,h=frame_mm(item['frames'])
            width=max(width,w)
            below+=h+.4
        elif item['kind']=='datum':
            below+=15.
            width=max(width,11.)
    return (round(width/2+.95,3),round(above,2),round(below,2))


def anticipate(sec,spec,item,actions):
    """Reserve secondary text before searching through candidate diameter lanes."""
    name=item.get('id')
    linked=[r for r in actions if name and r.get('dimension')==name]
    if not linked and not {'fit','limits','tol','reference'}.intersection(spec):return
    for t in sec['tasks']:
        if t['kind']=='diameter' and t['wall']==sec['source']:
            t['footprint']=allowance(t['value'],spec,t['prefix'],linked)


def rect(i,x,lane,footprint):
    """Horizontal labels read above the line; vertical labels read from the right."""
    half,front,back=footprint
    if i:return (lane-front,x-half,lane+back,x+half)
    return (x-half,lane-back,x+half,lane+front)


def keepout(t):
    xy=t['xy']
    if 'footprint' in t and t['axis'] in ('h','v'):
        i=int(t['axis']=='v')
        return rect(i,xy[i],xy[1-i],t['footprint'])
    x,y=xy
    return (x-6,y-6,x+6,y+6)
