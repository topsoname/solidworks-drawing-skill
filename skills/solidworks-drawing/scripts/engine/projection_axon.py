"""Reproject verified planar solids to a dimensioned axonometric frame.

Compare a separate, registered exercise draft only *after* reconstruction.
Use actual axis scale, not an automatically fitted or recentered picture.
The draft never participates in generating or ranking the input models.
"""
from math import ceil,sqrt
from projection_intervals import number
from projection_shadow import _flat,_picture
from projection_support import carriers,diagnose,single_joint
from view_envelope import check,discrepancy,edge,prepare


def _change(style):
    # Coordinates for a front projection (X, Z, looking along positive Y).
    # The depth parameter increases away from the eye on each viewing ray.
    if style=='cabinet':
        def change(p):
            x,y,z=p
            return x-sqrt(.125)*y,y,z+sqrt(.125)*y
    elif style=='isometric':
        def change(p):
            x,y,z=p
            return sqrt(.75)*(x-y),x+y-z,z+(x+y)/2
    else:raise ValueError('直棱练习图指定 cabinet 或 isometric')
    return change


def _view(shape,change):
    patches,edges,volume=_flat(shape)
    def apply(elements):return [tuple(map(change,e)) for e in elements]
    ink=_picture(apply(patches),apply(edges),'F')
    return [(e['a'],e['b']) for e in ink if e['visible']],volume


def _strokes(lines):
    return [dict(a=a,b=b,visible=True) for a,b in lines]


def _vector(record):
    if not isinstance(record,(tuple,list)) or not 1<=len(record)<=250:
        raise ValueError('轴测草图按实际轴长给出一至二百五十段可见直线')


def inset(shape,style,scale):
    """Use the same scale as the registered study views on the sheet."""
    lines,_=_view(shape,_change(style))
    if not lines:raise ValueError('轴测图缺可见线')
    record=dict(images=[dict(candidates=[],visible=lines)])
    return _gallery(record,scale,standalone=False)


def _gallery(data,scale,*,standalone=True):
    panels=[]
    if 'draft' in data:
        panels.append(('D',data['draft'],data['support'].get('unsupported',[])))
    for group in data['images']:
        values=group['candidates']
        panels.append((','.join(map(str,values)),group['visible'],[]))
    if not panels:return
    xs,ys=zip(*(p for name,ink,lost in panels for ab in ink for p in ab))
    x0,y0=min(xs),max(ys)
    w=max((max(xs)-x0)*scale+10,10+2.5*max(len(n)for n,_,_ in panels))
    h=(y0-min(ys))*scale+15
    cols=min(len(panels),max(1,ceil(sqrt(len(panels)*h/w))))
    width,height=cols*w,ceil(len(panels)/cols)*h
    if max(width,height)>4000:raise ValueError('练习图幅过大，请先核实原点、单位和比例')
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.6f} {height:.6f}" '
         f'width="{width:.6f}mm" height="{height:.6f}mm">',
         '<rect width="100%" height="100%" fill="white"/>']
    mid=(max(xs)-x0)*scale/2
    for i,(name,ink,unsupported)in enumerate(panels):
        svg.append(f'<g transform="translate({i%cols*w:.6f} {i//cols*h:.6f})">')
        def pos(p):return f'{w/2-mid+(p[0]-x0)*scale:.7f},{5+(y0-p[1])*scale:.7f}'
        for strokes,color,pen in [(ink,'#152d40',.38),
                ([(t['a'],t['b'])for t in unsupported],'#c64c02',.64)]:
            if not strokes:continue
            path=''.join('M'+pos(a)+'L'+pos(b)for a,b in strokes)
            svg.append(f'<path d="{path}" stroke="{color}" stroke-linecap="round" '
                       f'fill="none" stroke-width="{pen}"/>')
        svg.append(f'<text x="{w/2:.5f}" y="{h-3:.5f}" text-anchor="middle" '
                   f'font-family="sans-serif" font-size="3.2" fill="#152d40">{name}</text></g>')
    text='\n'.join(svg+['</svg>'])
    return text if standalone else (text,(width,height))


def solve(job,recover,*,sheet=False):
    """Never equate a matching draft with a unique 3D solution."""
    if (not isinstance(job,dict) or set(job)-{'given','epsilon','draft','style','draft_epsilon','scale'}):
        raise ValueError('给出基本投影、轴测方式和可选的轴测可见线')
    change=_change(job.get('style'))
    eps=number(job.get('epsilon',.001))
    tol=number(job.get('draft_epsilon',eps))
    scale=number(job.get('scale',1.))
    if not 1.e-6<=tol<=.25 or not .001<=scale<=1000:
        raise ValueError('核对轴测草图的误差和比例')
    rows,_=prepare(job.get('given'),eps)
    ref=None
    if 'draft'in job:
        _vector(job['draft'])
        ref={'visible':[edge(t,tol)for t in job['draft']]}
    elif 'draft_epsilon' in job:raise ValueError('没有待核对的轴测草图')
    meta,models=recover(dict(given=job['given'],epsilon=eps))
    out=dict(style=job['style'],scale=scale,complete=False,source_state=meta['state'],
             images=[],matches=[],candidates=[],review=[])
    if ref:
        out['draft']=ref['visible']
        def project(p):
            x,_,z=change(p)
            return x,z
        out['support']=diagnose(carriers(rows,eps),ref,project,tol)
    for i,m in enumerate(models,1):
        if m.get('discrepancy_mm')!=0:
            out['review'].append(dict(candidate=i,reason='原始投影不吻合'))
            continue
        try:
            visible,volume=_view(m['shape'],change)
            if not visible:raise ValueError('未得到可见投影')
            # Retain verification for candidates outside the faceted search too.
            if not m.get('proof'):
                from projection_shadow import independent
                independent(m['shape'],rows,eps)
                if any(t['length'] for t in check(m['body'],rows,eps).values()):
                    raise ValueError('原视图消隐不吻合')
        except (RuntimeError,ValueError) as exc:
            out['review'].append(dict(candidate=i,reason=str(exc)))
            continue
        info=dict(candidate=i,volume_mm3=volume)
        rendered=_strokes(visible)
        if ref:
            diff=discrepancy(ref,rendered,tol)
            info['draft_difference']=diff
            if not diff['length']:out['matches'].append(i)
            else:
                joint=single_joint(ref,rendered,tol)
                if joint:info['joint_review']=joint
        out['candidates'].append(info)
        for group in out['images']:
            # Draft tolerance must never merge two distinguishable answers.
            if not discrepancy({'visible':group['visible']},rendered,min(eps,1.e-5))['length']:
                group['candidates'].append(i)
                break
        else:
            out['images'].append(dict(candidates=[i],visible=visible))
    if (not out['images'] or out['review'] or
            ref and (not out['matches'] or out['support']['state']=='review')):
        out['state']='review'
    elif len(out['candidates'])>1:
        out['state']='ambiguous'
    else:out['state']='conditional'
    return out,_gallery(out,scale) if sheet else None
