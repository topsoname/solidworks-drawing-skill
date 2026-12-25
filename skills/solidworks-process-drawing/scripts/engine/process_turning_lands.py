"""Read working lengths between actual tangency points on a turned part.

Use checked, dimensioned solids. A width on the sheet runs to ideal shoulders.
Only the part between the two transitions is straight. Keep reading from the
drawing, with the actual endpoints and tolerance variables of each measurement.
"""
from math import isclose

from process_chain import fields, fmt, number, require
from process_printed_chain import m_deviation
from process_rough_contour import trace
from process_rough_limits import GRADE, _axial_key, _chain, _graph, _paths, rough_limits


def _same(a,b):
    return isclose(float(a),float(b),abs_tol=.00001,rel_tol=0.)


def _terms(profile,controls):
    """A shared quantity prefix specifies several separately manufactured edges."""
    surfaces={r['face']:r for r in profile['profile']}
    coords={k:r['start'][0] for k,r in surfaces.items() if r['kind']==4001}
    edges,marks=_graph(controls['axial'],coords)
    witness={name:dict(name=name,kind='axial',**band) for name,band in marks.items()}
    for r in controls['axial']:
        if not r['reference']:
            witness[_axial_key(r)].update(name=r['name'],faces=r['faces'])
            if r.get('view'):
                witness[_axial_key(r)]['view']=r['view']
    tags={}

    def link(face,kind,name,value,rowtype):
        require(face in surfaces and face not in tags and name,'倒角、圆角或直径未能对应唯一实面')
        q=surfaces[face]
        require(q['kind']==rowtype,'直段复核的实面类型不符')
        width=number(value)
        require(width>0,'有效尺寸须大于零')
        if rowtype==4002:
            require(_same(width,2*q['start'][1]),'图上直径与本段不符')
        else:
            require(all(_same(abs(a-b),width) for a,b in zip(q['start'],q['stop'])),
                    '只支持与轴线成 45° 的等边倒角和相切四分之一圆角')
        token='@'+kind+str(face)
        require(token not in marks,'工序尺寸标识重复')
        tags[face]=token
        marks[token]=dict(nominal=fmt(width),
                          symmetric=m_deviation(value,'linear' if rowtype==4002 else 'corner'))
        witness[token]=dict(name=name,kind=kind,face=face,**marks[token])

    printed={(v['kind'],v['name']):v for v in controls['printed'] if not v['reference']}
    for t in controls['diameter']:
        link(t['face'],'D',t['name'],t['printed_mm'],4002)
    for t in controls.get('radius',[]):
        label=printed['radius',t['name']]
        require(label['kind']=='radius' and label['quantity']==len(t['members'])
                and t['face'] in t['members'],'圆角实面数与标注不符')
        for face in t['members']:
            link(face,'R',t['name'],label['printed_mm'],4005)
    for t in controls['chamfer']:
        if t.get('source')=='general':
            value=t['leg_mm']
        else:
            label=printed['chamfer',t['name']]
            require(label['kind']=='chamfer' and _same(label['printed_mm'],t['leg_mm']),'倒角值不符')
            value=label['printed_mm']
        link(t['face'],'C',t['name'],value,4003)
    require(set(tags)==set(surfaces)-set(coords),'部分外形未能对上原生标注')
    return surfaces,coords,edges,marks,witness,tags


def _request(items,faces):
    require(isinstance(items,(tuple,list)),'接触长度按实面分别给出')
    result={}
    for val in items:
        fields(val,('face','minimum_mm'))
        key=val['face']
        size=number(val['minimum_mm'])
        require(type(key) is int and key in faces and faces[key]['kind'] in (4001,4002)
                and key not in result and size>0,'需要本模型中唯一的圆柱面或端面及正数接触长度')
        result[key]=size
    return result


def _result(row,minimum,issues):
    low,high=map(number,row['range_mm'])
    face=row['face']
    reason=None
    if minimum is not None:
        row.update(required_mm=fmt(minimum),margin_mm=fmt(low-minimum))
        if low<minimum:
            reason='insufficient_contact'
    if low<=0:
        reason='transition_overlap' if low<0 else 'no_flat_length'
    if reason:
        issues.append(dict(kind=reason,face=face,measure=row['measure'],
                           range_mm=row['range_mm'],required_mm=row.get('required_mm'),
                           limiting_sizes_mm=row['limiting_sizes_mm']))
    return row


def _abuts(plane,end,side,turn,walls,faces,tags):
    """Radial coordinate of the face boundary, as D/2 plus a signed corner leg."""
    radius=faces[plane][end][1]
    axis_radius=faces[turn]['start'][1]
    terms=[(tags[turn],.5)]
    if side:
        require(len(side)==1,'缺少能逐段验证的圆柱或复合过渡')
        corner=side[0]
        terms.append((tags[corner],1 if radius>axis_radius else -1))
    else:
        require(_same(radius,axis_radius),'台肩与圆柱实面未真实相接')
    require((plane,end) not in walls,'同一台肩端点关联了多个直段')
    walls[plane,end]=terms

def working_lengths(profile,controls,minimums=()):
    """From a traced section and the result of the native dimension audit."""
    faces,coords,edges,marks,terms,tags=_terms(profile,controls)
    minimum=_request(minimums,faces)
    cylinders=[]
    annuli=[]
    walls={}
    issues=[]
    for seg in profile['segments']:
        require('wall_face' in seg,'此段不是单一直圆柱，需单独检查过渡轮廓')
        a,b=seg['planes']
        wall=seg['wall_face']
        idx=seg['members'].index(wall)
        before=seg['members'][:idx]
        after=seg['members'][idx+1:]
        _abuts(a,'stop',before,wall,walls,faces,tags)
        _abuts(b,'start',after,wall,walls,faces,tags)
        # The contour returns via the inside. Always report from low to high x.
        if coords[a]>coords[b]:
            a,b=b,a
            before,after=after,before
        links=_paths(edges,a)[b]
        span=_chain(marks,links,0)
        trim=[(tags[k],-1) for k in before+after]
        value=_chain(marks,links+trim,0)
        require(_same(span['nominal_mm'],seg['span']) and
                _same(value['nominal_mm'],seg['straight_length']),'轴向反算与真实两端切点不符')
        row=dict(**value,face=wall,measure='axial',diameter_mm=seg['diameter'],
                 side=seg['side'],planes=[a,b],stations_mm=seg['ends'],straight_mm=seg['straight'],
                 start_cut=before,end_cut=after,span=span)
        cylinders.append(_result(row,minimum.get(wall),issues))

    for i,x in coords.items():
        face=faces[i]
        low,high=sorted(('start','stop'),key=lambda k:face[k][1])
        if face[low][1]==0:
            require((i,low) not in walls,'轴线处不应出现圆柱直径')
            walls[i,low]=[]
        require((i,low) in walls and (i,high) in walls,'缺少端面与相邻实面的交点')
        links=walls[i,high]+[(k,-v) for k,v in walls[i,low]]
        value=_chain(marks,links,0)
        require(_same(value['nominal_mm'],face['length']),'端面径向宽度与实面不一致')
        row=dict(**value,face=i,measure='radial',station_mm=x,normal=face['side'],
                 radii_mm=[face[low][1],face[high][1]])
        annuli.append(_result(row,minimum.get(i),issues))
    require(set(minimum)<={r['face'] for r in cylinders+annuli},'有接触要求尚未核对')
    return dict(terms=terms,cylinders=cylinders,planes=annuli,checkpoints=issues,
                complete=not issues,status='hold' if issues else 'review_only')


def _display(x):
    # Keep exact values for acceptance. Abbreviate only very long inputs in prose.
    raw=fmt(number(x))
    if len(raw)<=13:
        return raw
    return '约 '+format(float(number(x)),'.11g')


def _explain(scan,answer):
    shown={(q['view'],q['name']):q['text'].replace('<MOD-DIAM>','Φ') for q in answer['controls']['printed']
           if not q['reference']}
    axes={_axial_key(q):q for q in answer['controls']['axial'] if not q['reference']}
    surfaces={q['face']:q for q in scan['cylinders']+scan['planes']}
    for item in scan['checkpoints']:
        source=surfaces[item['face']]
        terms=[]
        for k,c in source['coefficients'].items():
            t=scan['terms'][k]
            name=t['name']
            val=t['nominal']
            owner=t.get('view',answer['view'])
            text=shown.get((owner,name),'未注倒角 C'+val if t['kind']=='C' else val)
            label=dict(view=owner,name=name,text=text,nominal_mm=val,scale=c,
                       at_minimum_mm=source['limiting_sizes_mm'][k])
            if t['kind']=='axial':
                label.update(planes=axes[k]['faces'],stations_mm=axes[k]['ends'])
            else:
                label.update(face=t['face'])
            terms.append(label)
        if source['measure']=='axial':
            side='内孔' if source['side']=='inner' else '外圆'
            a,b=map(_display,source['stations_mm'])
            feature=f"{side} Φ{source['diameter_mm']:g}，轴向位置 {a} 至 {b} mm 的直段"
        else:
            feature=f"轴向位置 {source['station_mm']:g} mm 端面的径向宽度"
        low=_display(source['range_mm'][0])
        if item['kind']=='insufficient_contact':
            deficit=_display(fmt(-number(source['margin_mm'])))
            problem=f"下限 {low} mm，距要求的 {_display(source['required_mm'])} mm 差 {deficit} mm"
        else:
            problem=f"尺寸链下限 {low} mm，不能保持正宽度"
        item.update(view=answer['view'],names=sorted({t['name'] for t in terms}),contributors=terms,
                    nominal_mm=source['nominal_mm'],location=feature,detail=problem)


def from_checked(report,answer,minimums=()):
    require(answer['basis']==GRADE and answer['model_digest']==report['model_digest'] and
            answer['config']==report['config'],'直段检查的公差依据或原生模型已变更')
    result=dict(scope='size_only_nominal_angles',basis=GRADE,units='mm',model_digest=report['model_digest'],
                config=report['config'],view=answer['view'],approved=False,released=False,guaranteed=False)
    if 'stock_status' in answer:
        result['stock_status']=answer['stock_status']
        result['stock_attention']=answer.get('stock_review',{}).get('attention',[])
    if not answer['complete'] or answer['checkpoints']:
        return dict(result,complete=False,status='hold',checkpoints=answer['checkpoints'])
    profile=trace(report)
    try:
        scan=working_lengths(profile,answer['controls'],minimums)
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        return dict(result,complete=False,status='hold',
                    checkpoints=[dict(kind='working_length_input',detail=str(exc))])
    if scan['checkpoints']:
        _explain(scan,answer)
    return dict(result,**scan)


def land_review(data):
    """CLI: re-read the actual native measurements before working length checks."""
    fields(data,('assessment',),('minimums',))
    job=data['assessment']
    return from_checked(job['drawing']['profile'],rough_limits(job),data.get('minimums',()))
