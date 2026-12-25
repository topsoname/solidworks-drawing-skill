"""Automatic paper study for rectangular U-slot blanks cut from stock plate.

Use both verified skin contours and the actual stock thickness. Only the native
pass may decide which projected edges a measurement is attached to.
"""
from process_blank_check import compare_outline
from process_chain import fields, require
from process_open_slots import openings
from process_paper_space import (_cover, _notes, _preference, _size, _span,
                                 _template, aligned_pair, review_request)
from process_projection import frames, vector
from process_rough_scale import choices, fit_rectangles
from process_slot_layout import _clear, _outline, arrange, style
from process_slot_scheme import dimension_scheme


def _matrix(basis,scale,origin):
    axes=['XYZ'.index(d[1]) for d in basis]
    m=[vector(d)[i]for i in range(3)for d in basis]
    return dict(axes=axes,transform=m+[origin[0]/1000.,origin[1]/1000.,0.,scale])


def _projected(stock,bases,scale,gap):
    result={}
    for label,basis,at in zip(('M','P'),bases,(0.,gap)):
        seed=_matrix(basis,scale,[0.,0.])
        x,y,r,t=_outline(stock,seed)
        ori=[at-(x+r)/2,-(y+t)/2]
        result[label]=dict(_matrix(basis,scale,ori),name=label,origin_mm=ori,position=[at,0.])
    return result


def _placed(seed,offset):
    result={}
    for k,view in seed.items():
        dx,dy=offset[k]
        p,q=view['origin_mm']
        x,y=view['position']
        m=list(view['transform'])
        m[9:11]=[(p+dx)*.001,(q+dy)*.001]
        result[k]=dict(view,position=[x+dx,y+dy],origin_mm=[p+dx,q+dy],transform=m)
    return result


def _symbol(p,size):
    reach,cross=size
    x,y=p['position_mm']
    dx,dy=p['outward']
    require(dy==0 and abs(dx)==1,'本样图须水平布置板厚投影')
    end=x+reach*dx
    return [min(x,end),y-cross,max(x,end),y+cross]


def _boxes(arranged,size):
    regions={'M':[arranged['main_box']],'P':[arranged['side_box']]}
    for q in arranged['dimensions']:
        regions[q['view']].append(q['envelope'])
        if 'leader' in q:
            route=q['leader']
            a,b=route['elbow_mm'],route['tip_mm']
            regions['M'].append([min(a[0],b[0]),min(a[1],b[1]),
                                  max(a[0],b[0]),max(a[1],b[1])])
    regions['P'].extend(_symbol(p,size)for p in arranged['skins'])
    return regions


def _entry(form,scale,bases,place,views,layout,paper,symbol):
    bounds=_boxes(layout,symbol)
    for k,other in [('M','P'),('P','M')]:
        for box in bounds[k]:
            if not _clear(box,form['field'],form['fixed']+[place['notes']['box']]+bounds[other]):
                return
    # A proposed envelope contains no pseudo-attachments. Extract all of
    # those again from the native pair before creating any dimension.
    pair=[]
    for k,basis in zip(('M','P'),bases):
        v=views[k]
        pair.append(dict(kind='main' if k=='M' else 'projected',basis=list(basis),
                         origin_mm=v['origin_mm'],center_mm=v['position'],box=_cover(bounds[k])))
    pair[1].update(parent=0,alignment='horizontal_center')
    return dict(paper=form['paper'],title=scale['title'],ratio=scale['ratio'],series=scale['table'],
                scale=scale['factor'],views=pair,notes=place['notes'],spacing=place['spacing'],
                balance=place['balance'],layout=paper,caption=None,
                controls=[dict(role=q['role'],view=q['view'],text=q['text'],position=q['position_mm'])
                          for q in layout['dimensions']],
                symbols=[_symbol(q,symbol)for q in layout['skins']])


def _trial(form,ratio,bases,order,stock,shape,scheme,st,block,symbol):
    # The first pass is relative to two independent projection centres.
    # Give the planner generous working room, then solve the legal intervals
    # in the actual template and plan again from the resulting projections.
    width=max(_span(form['frame']))
    seed=_projected(stock,bases,ratio['factor'],2*width*(1 if order[0]=='M' else -1))
    room=dict(frame=[-4*width,-3*width,4*width,3*width],reserved=[],style=st)
    estimated=arrange(stock,shape,seed['M'],seed['P'],scheme,room)
    areas=_boxes(estimated,symbol)
    for note in _notes(form,block,st):
        options=aligned_pair([areas[k]for k in order],form,note,st)
        options=sorted(options,key=lambda row:row['balance'])
        paper=dict(frame=form['field'],reserved=form['fixed']+[note['box']],style=st)
        for place in options:
            final=_placed(seed,dict(zip(order,place['shifts'])))
            try:
                layout=arrange(stock,shape,final['M'],final['P'],scheme,paper)
            except ValueError:
                continue
            candidate=_entry(form,ratio,bases,place,final,layout,paper,symbol)
            if candidate:
                yield candidate
                break


def _limits(stock,shape,form,bases):
    a,b=[_span(_outline(stock,_matrix(k,1.,[0.,0.])))for k in bases]
    high=fit_rectangles([a[0]+b[0],max(a[1],b[1])],_span(form['field']))
    measures=[stock['thickness']]+list(shape['chamfers'].values())
    for slot in shape['slots']:
        measures.append(slot['radius'])
    return form['line_mm']/min(measures),high


def plate_paper(data):
    fields(data,('stage','units','stock','source','registration','datums','reference',
                 'templates','style','symbol_mm'),('notes_mm','use_second_table'))
    require(data['stage']=='plate_blanking' and data['units']=='mm','本入口仅用于毫米制板件下料图')
    ref=data['reference']
    fields(ref,('front','up','thickness_at'))
    basis=frames(dict(front=ref['front'],up=ref['up']))
    require(ref['thickness_at'] in ('right','left'),'按本序样图指定板厚投影左右关系')
    right=ref['thickness_at']=='right'
    # In a first-angle drawing the left view is placed to the right.
    bases=basis['F'],basis['L' if right else 'R']
    order=('M','P') if right else ('P','M')
    stock,comparison=compare_outline(data['stock'],data['source'],data['registration'],ref['front'])
    shape=openings(stock)
    scheme=dimension_scheme(stock,shape,data['datums'])
    st=style(data['style'])
    block=_size(data['notes_mm']) if 'notes_mm'in data else None
    symbol=_size(data['symbol_mm'])
    forms=data['templates']
    require(isinstance(forms,list) and forms,'缺少当前工艺图纸模板')
    forms=sorted((_template(f)for f in forms),key=lambda q:-int(q['paper'][1]))
    require(len({q['paper']for q in forms})==len(forms),'同一图幅的模板设置重复')
    require(block or all('note_space'in f for f in forms),'缺少技术要求占位')
    extra=data.get('use_second_table',True)
    require(type(extra)is bool,'需明确是否允许补充比例')
    plans,log=[],[]
    for form in forms:
        lower,upper=_limits(stock,shape,form,bases)
        scales=choices(lower,upper,extra=extra)
        if not scales:
            log.append(dict(paper=form['paper'],reason='outline_or_spacing'))
        for s in scales:
            row=dict(paper=form['paper'],title=s['title'])
            log.append(row)
            try:
                variants=list(_trial(form,s,bases,order,stock,shape,scheme,st,block,symbol))
            except ValueError as error:
                row.update(reason='dimensions',detail=str(error))
                continue
            if not variants:
                row.update(reason='view_dimension_or_symbol_space')
                continue
            row['locations']=[p['notes']['corner']for p in variants]
            plans.extend(variants)
    result=dict(complete=bool(plans),status='plan_only' if plans else 'hold',
                released=False,approved=False,comparison=log,plans=plans,checkpoints=[],
                stock=comparison,maximum_mm=[q['value_mm']for q in scheme['controls']
                                            if q['role'] in ('overall','thickness')])
    if plans:
        result['preference']=_preference(plans)
    else:
        result['checkpoints'].append(dict(kind='plate_paper',detail='不能容纳主视、板厚、符号和标注'))
    return result


def review_plate_paper(data):
    return review_request(data,plate_paper)
