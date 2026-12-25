"""按三维孔轴和配合面生成辅助投影、必要剖切及局部图。仅使用本轮新图中的实体。"""
from math import atan2,hypot,dist
from collections import defaultdict
from association_guard import require,select
from turret_cosmetics import sketch_mm
from turret_reproject import dot,unit
from turret_scan import scan_views
from turret_scene import arrangement,profile,raw,viewxy

def _reference(edges,direction,used):
    n=unit(direction[:2])
    choices=[]
    for i,g in edges.items():
        if g[1]!='l' or i in used:continue
        x,y,u,v=g[2:6]
        length=hypot(x-u,y-v)
        if length<4 or abs(dot((x-u,y-v),n))>max(.0004,length*.00001):continue
        score=dot(((x+u)/2,(y+v)/2),n)+.35*length
        choices.append((score,i))
    return max(choices)[1] if choices else None

def cutting_plan(scan,physical):
    """只选择同一基面上的油口，剖切线通过孔轴。裁剪范围包含真实钻底和进刀面。"""
    group=defaultdict(list)
    for h in physical['holes']:
        if h['kind']!='pipe' or not h.get('recess') or h['recess']['depth'] is not None:continue
        n=h['normal']
        if abs(n[2])>.00001:continue
        u=unit(n[:2])
        if abs(n[0])>.99999:
            key=('F',round(h['entry'][1],3),u)
        else:
            key=('L',round(h['entry'][2],3),u)
        group[key].append(h)
    plans=[]
    for (parent,value,u),hs in group.items():
        points=[]
        for h in hs:
            dep=max((s['depth'] or 0 for s in h['stages']if s['kind']=='deep_drill'),default=0)
            for a in (-2*h['recess']['diameter'],dep+12):
                points.append([v+a*d for v,d in zip(h['entry'],h['axis'])])
        center=[(max(p[j]for p in points)+min(p[j]for p in points))/2 for j in range(3)]
        span=max(hypot(p[0]-center[0],p[1]-center[1])for p in points)*2
        axis=hs[0]['axis']
        if parent=='F':
            lo=min(p[0] for p in points);hi=max(p[0] for p in points)
            line=((lo-12,value),(hi+12,value))
            height=max(p[2]for p in points)-min(p[2]for p in points)+64
            slot='oil'
        else:
            line=((value,max(p[1]for p in points)+44),(value,min(p[1]for p in points)-44))
            height=max(100.,4*max(h['recess']['diameter']for h in hs))
            slot='skew'
        plans.append(dict(base=parent,line=line,center=center,window=(span+28.,height),axis=axis,
                          slot=slot,members=[h['face']for h in hs]))
    return sorted(plans,key=lambda x:-len(x['members']))

class NativeViews:
    def __init__(self,api,doc,views):
        self.api,self.doc,self.views=api,doc,views
        self.auxiliary={}

    def center(self,v,point):
        a,b,c,d=self.api['vector'](v.GetOutline)
        x,y=point
        p=v.Position
        v.Position=self.api['vec']([p[0]+(x-(a+c)/2)/1000,p[1]+(y-(b+d)/2)/1000])

    def align(self,v,axis):
        x,y,z=viewxy(v,axis)
        require(abs(z)<.00002 and hypot(x,y)>.999,'无法把钻轴置于剖切面内')
        if abs(y)>.0001 or x<0:v.Angle=v.Angle-atan2(y,x)

    def _activate(self,v):
        self.doc.ClearSelection2(True)
        require(self.doc.ActivateView(v.GetName2),'不能激活本轮母视图')

    def _lines(self,v,points,*,chain=False):
        self._activate(v)
        sk=self.doc.SketchManager
        state=sk.AddToDB
        try:
            sk.AddToDB=True
            local=[sketch_mm(v,pt) for pt in points]
            lines=[sk.CreateLine(x/1000,y/1000,0.,u/1000,w/1000,0.)
                   for (x,y),(u,w) in zip(local,local[1:])]
            require(all(lines),'剖切线建立失败')
        finally:sk.AddToDB=state
        self.doc.ClearSelection2(True)
        for j,line in enumerate(lines if chain else lines[:1]):
            require(line.Select4(j>0,self.api['nul']),'切割草图选择失败')
        return local

    def _format(self,v,den):
        require(v is not None,'原生视图生成失败')
        self.doc.ClearSelection2(True)
        v.SetDisplayTangentEdges2(0)
        v.SetDisplayMode4(False,2,False,False,False)
        if abs(v.ScaleDecimal*den-1)>.00001:
            from shaft_sheet import ratio
            v.ScaleRatio=self.api['vec'](list(ratio(den)))

    def crop(self,v,center,window,pos,den):
        x,y,_=viewxy(v,center)
        a,b=window[0]/2,window[1]/2
        self._lines(v,[(x-a,y-b),(x-a,y+b),(x+a,y+b),(x+a,y-b),(x-a,y-b)])
        v.Crop2(False,False,2)
        self.doc.ClearSelection2(True)
        require(v.IsCropped,'视图未按本件孔轴区域裁剪')
        self._format(v,den)
        self.center(v,pos)

    def cut(self,base,pts,letter,pos,den,axis,local=False):
        vertices=self._lines(self.views[base],pts,chain=len(pts)>2)
        # Select each leg, with the standard non-aligned section option.
        # Unfolding the jog would shift every feature beyond the first bend.
        empty=self.api['w'].VARIANT(self.api['c'].VT_EMPTY,None)
        v=self.doc.CreateSectionViewAt5(pos[0]/1000,pos[1]/1000,0.,letter,
                                        17 if local else 1,empty,0.)
        self._format(v,den)
        if len(pts)>2:
            from offset_sections import verify_native
            verify_native(self.views[base],v,vertices,self.api['call'])
        self.align(v,axis)
        self.views[letter.lower()]=v
        return v

    def aux(self,scan,ph,shape,plan,issues):
        if not shape['pairs']:return []
        front=self.views['F']
        data=scan_views({'F':front},scan,self.api['call'],self.api['vector'])
        from turret_auxiliary import demands,discard_new,projected
        used=set();sides=[];positions=plan['aux']
        front_mat=front.ModelToViewTransform.ArrayData
        along=front_mat[2:9:3]
        fx,fy=(x*1000. for x in front.Position[:2])
        for axis in shape['pairs']:
            needed=demands(axis,ph)
            n=projected(front_mat,axis)
            i=_reference(data.G['F'],n,used)
            if i is None or len(sides)+len(needed)>min(4,len(positions)):
                issues.append(['需要补斜向投影',axis])
                continue
            used.add(i)
            # Use the same insertion point for opposite projections. A different
            # quadrant can change the default sign before Flip is applied.
            x,y=positions[len(sides)]
            first=dot((x-fx,y-fy),projected(front_mat,needed[0]))>0
            for reverse in (first,not first):
                self._activate(front)
                select(self.doc,front,data.E['F'][i])
                name='KJMN'[len(sides)]
                v=self.doc.CreateAuxiliaryViewAt2(x/1000,y/1000,0.,True,name,True,reverse)
                self._format(v,plan['denominator'])
                eye=v.ModelToViewTransform.ArrayData[2:9:3]
                index=next((j for j,d in enumerate(needed) if dist(eye,d)<.0002),None)
                if index is None:
                    require(len(needed)==1 and reverse==first and dot(eye,needed[0])<-.99999,
                            '辅助视图方向重复或与指定加工面不符')
                    discard_new(self.doc,v,front,self.api)
                    continue
                target=needed.pop(index)
                self.align(v,along)
                self.views[name]=v
                self.auxiliary[name]=list(target)
                sides.append((v,target))
                if not needed:break
            require(not needed,'未得到所需方向的辅助视图')
        return sides

    def place_aux(self,sides,ph,positions):
        """辅助投影与剖视先一并生成，得到真实轮廓后再统一定位。"""
        ranked=[]
        for v,n in sides:
            a=v.ModelToViewTransform.ArrayData[2:9:3]
            require(dot(a,n)>.99998,'辅助视图未正对实际加工面')
            covered=[t for t in ph['holes']if dot(a,t['normal'])>.99999]
            ranked.append((len(covered),v,covered))
        for (count,v,hs),pos in zip(sorted(ranked,key=lambda r:-r[0]),positions):
            if count==1:
                self.crop(v,hs[0]['entry'],(180.,160.),pos,2.)
            else:self.center(v,pos)

    def detail(self,v,seal,pos):
        x,y,_=viewxy(v,seal[:3])
        pt=sketch_mm(v,(x,y-seal[6]))
        radius=max(6.,4.*seal[7])
        self._activate(v)
        sk=self.doc.SketchManager
        old=sk.AddToDB
        try:
            sk.AddToDB=True
            c=sk.CreateCircleByRadius(pt[0]/1000,pt[1]/1000,0.,radius/1000)
        finally:sk.AddToDB=old
        require(c and c.Select4(False,self.api['nul']),'无法选取密封槽局部索引')
        mag=next(x for x in (5.,4.,3.,2.5,2.,1.5,1.,.5)if 2*radius*x<=100.)
        detail=self.doc.CreateDetailViewAt4(pos[0]/1000,pos[1]/1000,0.,0,mag,1.,'I',1,
                                            False,False,False,3)
        self.doc.ClearSelection2(True)
        require(detail is not None,'无法建立密封槽放大图')
        detail.SetDisplayTangentEdges2(0)
        self.views['i']=detail
        self.center(detail,pos)

def prepare(api,part,scan,created,session):
    """在空模板内一次建立所有本件适用的投影，不借用同号图的视图或标注。"""
    from turret_native import layout
    ph=session['inventory'][0]
    issues=session.setdefault('view_issues',[])
    session.pop('turned_axis',None)
    session.pop('auxiliary_directions',None)
    from bore_actions import requested_sections
    approved=requested_sections(scan,ph,session.get('case'),include_rims=True)
    requested=[h for h in approved if h['kind']!='through' or h.get('section_diameter')]
    session.pop('breakouts',None)
    breaks=[h for h in requested if h.get('local_section')]
    requested=[h for h in requested if not h.get('local_section')]
    inclines=[h['entry']['normal'] for h in approved
              if h['entry'].get('mode')=='open' and abs(h['entry']['normal'][2])<1.e-6
              and min(map(abs,h['entry']['normal'][:2]))>1.e-6]
    import keyways
    seats=keyways.requested(scan,session.get('case'))
    import round_sections
    rounds=round_sections.requested(scan,session.get('case'),ph.get('round_pockets',()))
    targets=(session.get('case') or {}).get('targets',{})
    from shaft_sheet import propose as shaft_layout
    session.pop('half_section',None)
    session.pop('bore_sections',None)
    half=targets.get('half_section')
    try:shape=profile(scan,ph)
    except ValueError as exc:
        if not requested and not seats and not rounds and not half and not inclines and not breaks:
            from turning import turned_axis
            spindle=turned_axis(scan.faces)
            if spindle and any(a.get('kind') in ('journal','shaft_axis','shaft_length','solid_bore')
                               for a in targets.get('actions',())):
                session['turned_axis']=spindle
            else:
                issues.append(str(exc))
            plan=shaft_layout(scan,targets,[]) if not ph['holes'] else None
            if plan:
                session.update(limits=(27.,16.,1177.,826.),exclusions=((970.,10.,1180.,104.),))
                return layout(api,part,scan,created,drawing_plan=plan)
            return layout(api,part,scan,created)
        bounds=[(min(f['code'][2][i] for f in scan.faces),
                 max(f['code'][2][i+3]for f in scan.faces)) for i in range(3)]
        shape=dict(bounds=bounds,pairs=[],seal=None)
    for n in inclines:
        if not any(min(dist(n,v),dist(n,[-x for x in v]))<2.e-5 for v in shape['pairs']):
            shape['pairs'].append(tuple(n))
    pl=arrangement(raw(scan),shape)
    if (seats and not any((requested,rounds,half,breaks,ph['holes'],shape['pairs'],
                           shape.get('seal'),shape.get('mount'),shape.get('section')))):
        shaft=shaft_layout(scan,targets,seats)
        if shaft:pl.update(shaft)
    m,views=layout(api,part,scan,created,drawing_plan=pl)
    session.update(limits=(27.,16.,1177.,826.),exclusions=((970.,10.,1180.,104.),))
    host=NativeViews(api,m,views)
    api['checked_rebuild'](m)
    sides=host.aux(scan,ph,shape,pl,issues)
    from axial_sections import sections
    # Keep the established functional axis when the section already serves
    # a sealing shoulder, a verified datum, or another physical hole family.
    protected=bool(shape['seal'] or ph['holes'] or targets.get('faces'))
    if host.auxiliary and inclines and requested:
        # The newly rotated projection is a section parent. Read the actual
        # face crop and orientation before deriving a cutting line from it.
        api['checked_rebuild'](m)
    cameras={k:list(v.ModelToViewTransform.ArrayData) for k,v in views.items()
             if k in ('F','B','L','R','U','D') or k in host.auxiliary} if requested or seats or rounds or half or breaks or shape.get('section') else {}
    extra=pl['aux'][len(sides):3]
    parent_scans={}
    def geometry(k):
        if k not in parent_scans:
            data=scan_views({k:views[k]},scan,api['call'],api['vector'])
            parent_scans[k]=(data,{f['j']:f for f in scan.faces})
        return parent_scans[k]
    if breaks:
        import shaft_breakout
        session['breakouts']=shaft_breakout.plan(breaks,{f['j']:f for f in scan.faces},cameras)
        if not protected and not requested and not seats and not rounds:
            shape=dict(shape,section=None)
    routes=sections(shape,requested,cameras,extra,preserve=protected,geometry=geometry,
                    faces={f['j']:f for f in scan.faces} if requested else None)
    keyways.add_sections(routes,extra,seats,shape['bounds'],cameras)
    round_sections.add_sections(routes,extra,rounds,shape['bounds'],cameras,scan)
    regular=[]
    from section_symbols import clearance,located_centers,automatic_centers
    locations=located_centers(scan,approved,targets.get('actions',()))
    automatic=automatic_centers(shape)
    for row in routes:
        base=row['base']
        candidates=locations+automatic if base in ('F','B') else locations
        if candidates and base in cameras and base in tuple('FBLRUD'):
            others=[tuple(x*1000 for x in api['call'](v.GetOutline))for k,v in views.items() if k!=base]
            row['line']=clearance(row['line'],cameras[base],shape['bounds'],candidates,
                                  session['limits'],others+list(session['exclusions']),
                                  # A located pilot and its overall dimension share two lanes.
                                  # Allow for the extension past the dimension and SW's arrow inset.
                                  margin=32. if automatic and base in ('F','B') else 22.)
        pos=pl['main'] if row['slot']=='main' else row['slot']
        v=host.cut(row['base'],row['line'],row['label'],pos,pl['cutscale'],row['axis'])
        if 'child' in row:
            from bore_reveal import orient
            orient(host,v,row)
            session.setdefault('bore_sections',[]).append(row)
        regular.append((v,pos))
    if half:
        import half_sections as hs
        from association_guard import AssociationError
        from shop_rules import face_key
        try:
            j=len(routes)
            require(j < min(1+len(extra),4),'半剖需要调整本张图幅或另分张')
            plan=hs.preflight(half,scan,cameras,geometry,api['call'],face_key)
        except (AssociationError,ValueError) as e:
            issues.append(['半剖',str(e)[:140]])
        else:
            pos=extra[j-1] if j else pl['main']
            child=hs.create(host,plan,'ABCE'[j],pos,pl['cutscale'])
            regular.append((child,pos))
            session['half_section']=plan
    from drawing_scale import reduction
    local=[];used=set()
    for z in cutting_plan(scan,ph):
        slot=z['slot']
        if slot in used:
            issues.append(['未排入第二个独立剖面',z['members']])
            continue
        used.add(slot)
        den=reduction(max(z['window'])/86.,20.)
        position=pl[slot]
        v=host.cut(z['base'],z['line'],'F'if slot=='oil' else 'G',position,den,z['axis'],True)
        local.append((v,z['center'],z['window'],position,den))
    mt=shape.get('mount')
    if mt and mt['through'] and mt['normal'][1]<-.99999:
        mount_holes=[r for r in ph['holes'] if r['face']in mt['through'] and r.get('wall')]
        if mount_holes:
            h=max(mount_holes,key=lambda t:(t['entry'][2],t['entry'][0]))
            x,y,z=h['entry'];wall=h['wall']
            span=4.*h['mouth_diameter']
            den=reduction(max(span/78.,(wall+32)/120.))
            v=host.cut('D',((x-span,z),(x+span,z)),'H',pl['pad'],den,(1,0,0),True)
            local.append((v,(x,y+h['axis'][1]*wall/2,z),(span,wall+32.),pl['pad'],den))
    api['checked_rebuild'](m)
    if sides:
        host.place_aux(sides,ph,pl['aux'])
        session['auxiliary_directions']=host.auxiliary
    for v,pos in regular:host.center(v,pos)
    for item in local:host.crop(*item)
    if shape['seal']:host.detail(regular[0][0],shape['seal'],pl['detail'])
    if session.get('half_section'):hs.clean_transition(host,scan,session['half_section'])
    if breaks:shaft_breakout.create(host,session['breakouts'])
    api['checked_rebuild'](m)
    if breaks:shaft_breakout.verify(views,session['breakouts'],api['call'])
    for row in session.get('bore_sections',()):
        from bore_reveal import verify as verify_reveal
        row['hatches']=verify_reveal(views,row,api['call'])
    for v,_,_,pos,_ in local:host.center(v,pos)
    if 'i'in views:host.center(views['i'],pl['detail'])
    if host.auxiliary:
        from turret_auxiliary import verify
        verify(views,host.auxiliary,api['call'])
    return m,views
