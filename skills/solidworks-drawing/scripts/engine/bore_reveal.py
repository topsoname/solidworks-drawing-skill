"""Show an approved through bore in full section without a second diameter.

The diameter and both locations stay on the true mouth. The section follows
the verified bore centre and has its own native wall-based centreline.
"""
from math import dist
from itertools import product
from association_guard import require
from turret_reproject import dot,dif


def validate(item,group):
    view=item.get('view')
    target=item['section_view']
    require(len(group)==1 and group[0]['kind']=='through' and not group[0].get('section_diameter')
            and view in tuple('FBLRUD') and target in tuple('FBLRUD')
            and not any(view in pair and target in pair for pair in ('FB','LR','UD')),
            '整剖须指定单一通孔的正视孔口和另一垂直视向，不在剖面重复标孔径')


def request(ff,resolve,item):
    from round_sections import _request
    q=_request(dict(face=item['face']),ff,resolve)
    require(q['inner'],'过孔全剖须以真实内孔为依据')
    return dict(q,parent=item['view'],child=item['section_view'])


def reserve(routes,slots,requests,bounds,cameras,scan):
    """Group sections only when the complete native cutting plane agrees."""
    from round_sections import _possible
    corners=list(product(*bounds))
    for q in requests:
        if 'parent' not in q:continue
        base=q['parent']
        view=q['child']
        require(base in cameras and view in cameras,'缺少全剖的实际基本视图')
        m=cameras[base]
        parent=m[2:9:3]
        normal=cameras[view][2:9:3]
        right=cameras[view][0:9:3]
        require(abs(parent[q['axis']])>1.-1.e-9 and abs(dot(parent,normal))<1.e-8,
                '母视图必须正视真实通孔且与剖后视向垂直')
        u=[normal[(i+1)%3]*parent[(i+2)%3]-normal[(i+2)%3]*parent[(i+1)%3]
           for i in range(3)]
        require(_possible(scan,q,u),'孔轴处没有两条真实相对母线')
        through=dot(q['center'],normal)
        prior=[r for r in routes if r['base']==base and r.get('child')==view
               and abs(r['through']-through)<.0001]
        if prior:continue
        c=[dot(q['center'],m[i:9:3]) for i in (0,1)]
        shift=[dot(u,m[i:9:3]) for i in (0,1)]
        limits=[dot(dif(p,q['center']),u) for p in corners]
        xy=[[a+t*b for a,b in zip(c,shift)] for t in (min(limits)-12,max(limits)+12)]
        j=len(routes)
        require(j<min(1+len(slots),4),'全剖需要空白，先调整现有剖面或分张')
        routes.append(dict(base=base,line=xy,axis=right,child=view,normal=normal,
                           through=through,label='ABCE'[j],slot=slots[j-1] if j else 'main'))


def orient(host,v,plan):
    """SW can infer cut side from placement. Flip only a proven reversal."""
    m=host.api['call'](v.ModelToViewTransform.ArrayData)
    if dot(m[2:9:3],plan['normal'])<-.99999999:
        section=host.api['call'](v.GetSection)
        section.SetReversedCutDirection(not host.api['call'](section.GetReversedCutDirection))
        host.api['checked_rebuild'](host.doc)
        host.align(v,plan['axis'])
    plan['k']=plan['label'].lower()
    from turret_cosmetics import sketch_mm
    plan['local']=[sketch_mm(host.views[plan['base']],p) for p in plan['line']]


def verify(views,plan,call):
    from offset_sections import verify_native
    v=views[plan['k']]
    mat=call(v.ModelToViewTransform.ArrayData)
    require(dist(mat[2:9:3],plan['normal'])<1.e-6 and dist(mat[0:9:3],plan['axis'])<1.e-6,
            '全剖视向或左右方向有变')
    verify_native(views[plan['base']],v,plan['local'],call)
    # Force SW to finish resolving the display geometry before asking for
    # hatch faces. Otherwise a freshly rebuilt cut can return null proxies.
    parts=call(v.GetVisibleComponents)
    require(parts and len(parts)==1 and v.GetVisibleEntities2(parts[0],1),
            '全剖未保留实体投影')
    hatches=[]
    count=call(v.GetFaceHatchCount)
    inks=call(v.GetFaceHatches) or ()
    require(len(inks)==count and all(t is not None for t in inks),'剖面填充尚未生成')
    for ink in inks:
        f=ink.Face
        require(f is not None and ink.Pattern and not ink.SolidFill,'全剖上的实体剖面线缺失')
        box=[round(x*1000,4) for x in call(f.GetBox)]
        require(len(box)==6 and all(abs(dot(p,plan['normal'])-plan['through'])<.002
                for p in (box[:3],box[3:])),'全剖偏离所选通孔的实轴')
        hatches.append([*box,round(call(f.GetArea)*1.e6,4),ink.Pattern,
                        round(ink.Angle,6),round(ink.Scale2,6)])
    require(hatches,'没有被截材料')
    return sorted(hatches)


def attach(data,ff,scan,actions,planned,resolve):
    from round_sections import options
    for ix,item in enumerate(actions):
        if item['kind']!='solid_bore' or 'section_view' not in item:continue
        q=request(ff,resolve,item)
        t=planned[ix][0]
        from feature_views import _camera
        desired=_camera(data.views[q['child']])
        require(desired,'无法确认对应视图的坐标变换')
        valid=[]
        for opt in options(data,scan,ff,q):
            actual=_camera(data.views[opt['view']])
            if all(dist(desired[i:9:3],actual[i:9:3])<1.e-6 for i in (0,2)):
                valid.append(opt)
        require(len(valid)==1 and t['proof']['role']=='through' and t['view']==q['parent'],
                '剖视中缺少唯一对应的成对实壁，或孔口已换面')
        t.reveal_pair=(valid[0]['view'],valid[0]['edges'])
