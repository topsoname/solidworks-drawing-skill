"""Place an approved axis datum at the actual diameter, in paper millimetres."""
from math import dist,hypot,isfinite
from association_guard import require
from sheet_layout import overlap,inside


class AxisDatum(dict):
    """Native dimension parent and witnesses resolved inside this plan only."""


def plan(data,parent,item,limits,used):
    from bore_actions import Measurement
    from axis_labels import _span
    require(isinstance(parent,Measurement),'自动定位基准须先确认实际直径以及对应的视图')
    axis=parent['axis']
    key=parent['view']
    pos=parent['xy']
    radius=parent['value']*data.views[key]['scale']/2
    require(radius>.015 and not parent.get('spec',{}).get('reference'),
            '基准不能通过参考尺寸建立')
    group=parent.get('native_group') or {}
    require(len(group.get('members',()))<=1,'成组直径须先确认采用哪个或哪些基准要素')
    def options():
        if axis in ('h','v'):
            require(parent['proof']['role'] in ('journal','section_diameter','diameter'),
                    '本标注需要外圆或剖视直径')
            span=_span(data,parent)
            require(span,'缺少原生直径尺寸的实际界线')
            i='hv'.index(axis)
            # A section diameter starts at its first measured wall. A projected
            # circular edge normally puts the datum on the positive witness.
            first=data.G[key][parent['ids'][0]]
            sides=[(1.,span[1]),(-1.,span[0])]
            if first[1]=='l' and abs(first[2+i]-span[0])<.002:sides.reverse()
            for sign,end in sides:
                # The tag goes beyond the witness. Avoid the text if it is already outside.
                if (end-pos[i])*sign<2.:continue
                for spacing in (11.,15.,21.):
                    tip=list(pos)
                    tip[i]=end
                    target=list(tip)
                    target[i]+=sign*spacing
                    yield dict(axis=axis,span=list(span),end=end,side=sign,
                               lane=pos[1-i],xy=target),tip,spacing
        else:
            require(axis=='d' and len(parent['ids'])==1,'基准需要唯一的投影圆')
            e=data.G[key][parent['ids'][0]]
            require(e[1]=='c' and abs(e[4]-parent['value'])<.001,'基准圆与实测尺寸不符')
            c=e[2:4]
            length=dist(c,pos)
            require(length>radius,'直径尺寸在圆内，须确定基准符号的方向')
            u=[(x-y)/length for x,y in zip(pos,c)]
            tip=[x+radius*b for x,b in zip(c,u)]
            for gap in (12.,17.,23.):
                target=[x+gap*b for x,b in zip(pos,u)]
                yield dict(axis='d',center=list(c),radius=radius,xy=target),tip,gap
    options_found=[]
    for ref,tip,gap in options():
        x,y=ref['xy']
        rect=(x-6.,y-6.,x+6.,y+6.)
        if not all(limits[j]<rect[j] and rect[j+2]<limits[j+2] for j in (0,1)):continue
        if any(overlap(rect,b) for b in used):continue
        if any(k!=key and v.get('outline') and overlap(rect,v['outline']) for k,v in data.views.items()):continue
        if ref['axis']!='d' and any(inside((*tip,x,y),b) for b in used if not
                (b[0]<=pos[0]<=b[2] and b[1]<=pos[1]<=b[3])):continue
        options_found.append((gap,ref,rect))
    require(options_found,'基准代号在直径两端均无可用净空，请调整关联直径位置')
    _,ref,rect=min(options_found,key=lambda p:p[0])
    used.append(rect)
    mark=AxisDatum(item,xy=ref['xy'])
    mark.location=ref
    return mark


def verify(row,parent,ref):
    """Use the drawn stem next to the native triangle, never its virtual selection point."""
    p=row['position']
    require(len(p)==2 and all(map(isfinite,p)),'基准位置读回异常')
    lines=[(a,b) for a,b in row.get('lines',()) if dist(a,b)>2. and
           min(dist(a,p),dist(b,p))<.07]
    require(len(lines)==1,'基准符号缺少唯一的引线')
    a,b=lines[0]
    tip=max((a,b),key=lambda q:dist(q,p))
    require(3.<dist(tip,p)<60.,'尺寸基准过远或引线过短')
    dim=parent['dimension']
    if ref['axis']=='d':
        center=ref['center']
        r=ref['radius']
        u,v=tip[0]-center[0],tip[1]-center[1]
        length=hypot(u,v)
        require(dim.get('type')==6 and abs(length-r)<3.2 and length>.01 and
                abs(u*(p[1]-tip[1])-v*(p[0]-tip[0]))<.025*length and
                dist(p,center)>r+5. and dist(p,ref['xy'])<6.,
                '直径基准未在圆的径向外侧或已远离预定空白')
    else:
        axis=ref['axis']
        i='hv'.index(axis)
        require(dim.get('axis')==axis and dist(p,ref['xy'])<.06 and
                abs(tip[1-i]-ref['lane'])<.025 and abs(tip[i]-ref['end'])<3.2 and
                (tip[i]-ref['end'])*ref['side']>=-.02,
                '直径基准翻到界线内侧、偏离尺寸线或切换到另一端')



def mirrored(p,ref):
    if ref['axis']=='d':return False
    i='hv'.index(ref['axis'])
    q=ref['xy']
    return (abs(p[1-i]-ref['lane'])<.02 and abs(p[i]+q[i]-2*ref['end'])<.02
            and (p[i]-ref['end'])*ref['side']<-3.)


def restore(doc,views,links,call):
    """Repair only a first-rebuild reflection on the same verified native witness."""
    from association_guard import match_dimension
    by_name={v.GetName2:v for v in views.values()}
    members={}
    count=0
    for link in links:
        ref=link.get('datum_location')
        if not ref or ref['axis']=='d':continue
        k,name=link['binding']
        require(k in by_name,'待复位基准视图缺失')
        view=by_name[k]
        if k not in members:
            members[k]={a.GetName:a for a in view.GetAnnotations or () if a.GetType in (2,4)}
        tag=members[k].get(name)
        parent=members[k].get(link['dimension'])
        require(tag is not None and parent is not None and tag.GetType==2 and parent.GetType==4,
                '实际基准或原尺寸丢失')
        pos=[1000*x for x in tag.GetPosition[:2]]
        if not mirrored(pos,ref):continue
        attached=tag.GetAttachedEntities3 or ()
        i='hv'.index(ref['axis'])
        require(not tag.IsDangling and not parent.IsDangling and
                not parent.GetSpecificAnnotation.GetOverride and
                len(attached)==tag.GetAttachedEntityCount3==1 and match_dimension(view,parent,attached[0])
                and abs(parent.GetPosition[1-i]*1000-ref['lane'])<.02,
                '基准所属尺寸改变，保留未决项')
        x,y=ref['xy']
        tag.SetPosition2(x/1000,y/1000,0.)
        require(dist(tag.GetPosition[:2],(x/1000,y/1000))<.00001,
                '无法恢复翻到内侧的基准')
        count+=1
    if count:call(doc.GraphicsRedraw2)
    return count
