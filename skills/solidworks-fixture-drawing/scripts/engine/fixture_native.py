"""夹具工艺图。所有对象来自本次模型和工艺属性页，单位为图纸毫米。"""
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from math import dist
import json,os,re
import fixture_sheet as fs
from fixture_sheet import require
SIZES={4:(297,210),3:(420,297),2:(594,420),1:(841,594),0:(1189,841)}

@dataclass(frozen=True)
class Plan:
    paper:int
    scale:tuple
    views:dict
    files:fs.ProcessFiles
    mode:str
    corner:str

def process_menu(paper=4,profile=None):
    profile=Path(profile) if profile else Path(os.environ['LOCALAPPDATA'])/'SolidworksFixtureDrawing'/'process-menu.json'
    settings=json.loads(profile.read_text('utf-8-sig'))
    from factory_template import sources
    return sources(fs.process_files(Path(settings['shared']),Path(settings['menu']),paper,pattern=settings.get('pattern','A{size}ME'),standard=settings.get('standard','drawing.sldstd')))

def plan(coverage,needs,fields,*,required=(),is_plate=False,mode=None,corner='LL',paper=None,scale=None,smallest=0,minimum=0,profile=None):
    """Fields is a mapping of sheet sizes to free-space layout alternatives. Only keep views covering the machining set."""
    if mode is None:mode='table' if is_plate else 'chain'
    require(mode in ('chain','table') and (mode!='table' or is_plate),'孔表仅适用于已确认的底板')
    require(corner in ('LL','LU','RL','RU') or (mode=='table' and corner=='center'),'孔表原点须为已确认角点或圆板中心')
    ids=fs.essential_views(coverage,needs,required)
    selected={p:[{k:r[k] for k in ids}for r in candidates if set(r)>=set(ids)]for p,candidates in fields.items()}
    size,d,locations=fs.fit(selected,paper=paper,scale=scale,smallest=smallest,minimum=minimum)
    scale=(tuple(scale) if isinstance(scale,(list,tuple)) else
           ((1,round(1/d,6)) if d<=1 else (round(d,6),1)))
    require(abs(d-scale[0]/scale[1])<.00001,'比例与排版不一致')
    return Plan(size,scale,locations,process_menu(size,profile),mode,corner)

def new_sheet(sw,job,*,sheet_name=None):
    """Instantiate the same ME DRWDOT shown in the configured menu. Never fall back to a generic sheet."""
    from factory_template import import_sheet
    files=job.files
    m=import_sheet(sw,files,job.paper,job.scale,sheet_name or '工装图')
    fs.apply_defaults(m,files)
    return m

def readproperties(obj,configuration=''):
    m=obj.Extension.CustomPropertyManager(configuration)
    return {key:obj.CustomInfo2(configuration,key)for key in m.GetNames or ()}

def title(drawing,part,configuration,files,*,provided=None):
    """Apply presets only to blank fields. Link to actual model properties, never to stale sample strings."""
    raw=fs.apply_defaults(drawing,files)
    values=readproperties(part)
    values.update({k:v for k,v in readproperties(part,configuration).items() if v})
    mgr=drawing.Extension.CustomPropertyManager('')
    imported=provided or {}
    for key in ['设计人员','工艺人员','标准化人员','批准人员','设计日期','工艺日期','标准化日期','批准日期','图号','名称','版本','图类','比例']:
        if str(raw.get(key,'') or '').strip():continue
        value=''
        if key=='比例':value='$PRP:"SW-图纸比例(Sheet Scale)"'
        elif key in ('名称','图号','版本') and values.get(key):
            value='$PRPSHEET:"'+key+'"'
        elif imported.get(key)!=None:value=str(imported[key]).strip()
        if value:
            mgr.Add3(key,30,value,2)
            require(drawing.CustomInfo2('',key)==value,'自定义属性写入失败 '+key)
    return readproperties(drawing)

def read_title(drawing,call):
    links={}
    call(drawing.EditTemplate)
    try:
        for note in drawing.GetFirstView.GetNotes or ():
            link=note.PropertyLinkedText
            for k in re.findall(r'\$PRP(?:SHEET)?:"([^"]+)"',link):
                links.setdefault(k,[]).append((link,note.GetText))
    finally:call(drawing.EditSheet)
    return links

def projected(geometry,indices,scale):
    """Verified entrance rims per view. Concentric layers share one center, not one depth."""
    holes={};groups={}
    for j in indices:
        e=geometry[j] if j in geometry else geometry[str(j)]
        require(e[1]=='c'and abs(e[5]-360)<.01,'所选轮廓不是完整孔口')
        center=tuple(e[2:4])
        other=next((q for q,p in holes.items() if dist(center,p[:2])<.001),None)
        if other!=None:
            groups[other].append(j);continue
        holes[j]=(*center,scale*e[4]);groups[j]=[j]
    return holes,groups

def insert_centers(drawing,view,holes,edge,scale,call=None):
    """One invocation per view. An already grouped view is verified before adding marks."""
    import turret_sw_centers as ctr
    if any(a.GetType==13 for a in view.GetAnnotations or ()):
        check=read_centers(view,holes,call)
        require(not check['missing'] and not check['missed'],'已有中心标注不完整，需按关联修补，不能重复插入')
        return []
    sets,links=fs.network(holes)
    marks=[]
    for members in sets:
        members=fs.order_centers(members,links)
        thickness=fs.radius(holes,members,links)/scale
        rims=[edge(j)for j in members]
        obj=ctr.mark_group(drawing,view,rims,3 if len(rims)>1 else 2,extensions=True,size=thickness/1000)
        require(obj.GroupCount==len(rims),'中心组漏孔')
        marks.append((members,thickness))
    return marks

def read_centers(view,holes,call=None):
    if call is None:
        def call(x):return x() if callable(x) and not hasattr(x,'_oleobj_') else x
    lines=[];p0=set()
    for a in view.GetAnnotations or ():
        if a.GetType!=13:continue
        cm=a.GetSpecificAnnotation
        require(not a.IsDangling and not call(cm.HasDetachCenterMark),'中心符号脱离模型')
        dd=call(a.GetDisplayData)
        for i in range(call(dd.GetLineCount)):
            g=dd.GetLineAtIndex3(i)
            if int(g[1])==6:lines.append([1000*g[j]for j in (4,5,7,8)])
            else:p0.add((round(g[4]*1000,3),round(g[5]*1000,3)))
    out=fs.check_links(holes,lines)
    out['missed']=[j for j,p in holes.items()if not any(dist(p[:2],h)<.01 for h in p0)]
    out['lines']=lines
    return out

def table_entries(data,holes,origin,scale,corner,reverse_ids=(),*,places=2,anchors=None):
    """Group using real native output. Never equate a tag prefix with a fixed process."""
    require(corner in ('LL','LU','RL','RU','center') and scale>0,'无效的孔表坐标系')
    signs=[1,1] if corner=='center' else [1 if tag=='L'else -1 for tag in corner]
    require(type(places) is int and 0<=places<=8 and len(origin)>=2,'孔表精度或原点无效')
    # X and Y are rounded independently. Never use a radial snap to choose between candidates.
    limit=.5*10**(-places)+.0001/scale+1.e-7
    remaining=set(holes);mapping={};operations=[]
    for idx,row in enumerate(data[1:],1):
        tag,x,y,desc=row[:4]
        pt=[s+e*float(d)*scale for s,e,d in zip(origin,signs,(x,y))]
        choices=[j for j in holes if len(holes[j])>=2 and max(abs(u-v) for u,v in zip(pt,holes[j][:2]))/scale<=limit]
        require(tag and tag not in mapping and len(choices)==1 and choices[0] in remaining,'孔表坐标未对应唯一实孔 '+tag)
        mapping[tag]=choices[0];remaining.remove(choices[0])
    require(not remaining,'孔表漏项')
    if anchors is not None:
        from factory_table_size import size_groups
        rows={n:r[0] for n,r in enumerate(data[1:],1)}
        inv={v:k for k,v in rows.items()}
        require(set(anchors)==set(mapping) and set(anchors.values())<=set(mapping),'合并主格与孔号不一致')
        master={n:inv[anchors[tag]] for n,tag in rows.items()}
        size_groups(rows,master,{tag:j in reverse_ids for tag,j in mapping.items()})
        group_key=master.__getitem__
    else:
        group_key=lambda n:re.sub(r'[0-9]+$','',data[n][0])
    for prefix,group in groupby(range(1,len(data)),key=group_key):
        rows=list(group)
        def shown(n):
            if anchors is not None:return data[master[n]][3]
            return data[n][3] or data[rows[0]][3]
        op={fs.table_operation(shown(n),mapping[data[n][0]]in reverse_ids)for n in rows}
        require(len(op)==1,'不允许同组混合不同终止条件或沉孔方向')
        operations.append((rows[0],rows[-1],op.pop()))
    return mapping,operations

def display_text(v,call):
    dd=call(v.GetDisplayData4)
    return [[dd.GetTextAtIndex(i),*[u*1000 for u in dd.GetTextPositionAtIndex(i)],1000*dd.GetTextHeightAtIndex(i),dd.GetTextAngleAtIndex(i)]
            for i in range(call(dd.GetTextCount))]

def drawing_check(drawing,views,holes,call,*,image,frame,table_cells=(),sections=()):
    from native_readability import review,NativeSheet
    raw={k:display_text(v,call)for k,v in views.items()}
    missing={}
    for k,hh in holes.items():
        check=read_centers(views[k],hh,call)
        if check['missing'] or check['missed']:missing[k]=check
    # Cutting letters belong to the parent display. Annotation enumeration alone misses them.
    for k in sections:
        sec=views[k].GetSection
        ids=[r for vv in raw.values()for r in vv if r[0]==sec.GetLabel]
        require(len(ids)>=2 and any(sec.GetLabel+'-'+sec.GetLabel in r[0]for r in raw[k]),'剖切端点或剖视图名缺失')
    proof=review(NativeSheet(image,frame),raw,table_cells)
    proof.update(centers=missing,clear=not proof['inspect'] and not missing)
    return proof

def common_tips(items,*,head=4.08,clear=.3,obstructed=(),sides=None):
    """Items contain verified dimension spans (view,name,axis,value,[tip1,tip2]) in mm.
    With sides, identify conflicting pairs of internal and external heads as well as narrow spans.
    Preserve two outward arrows when they are clear. Modify the shared end of both
    neighbouring dimensions only if a head intrudes on the next dimension.
    """
    from collections import defaultdict
    from math import hypot
    require(head>0 and clear>=0,'箭头尺寸错误')
    blocked=set(obstructed)
    out={};ends=defaultdict(list)
    for view,name,axis,value,points in items:
        require(len(points)==2 and dist(*points)>.001,'端点不唯一')
        key=view,name
        require(key not in out,'重复标注')
        out[key]=dict(view=view,name=name,value=value,ends=points,styles=[1,1])
        for j,(x,y)in enumerate(points):
            ends[view,axis,round(x,3),round(y,3)].append((key,j))
    for (view,axis,x,y),hits in ends.items():
        if len(hits)!=2:continue
        (a,i),(b,j)=hits
        u=out[a]['ends'][1-i];v=out[b]['ends'][1-j]
        p=(x,y)
        first=dist(u,p);second=dist(v,p)
        if min(first,second)<.01 or abs(first+second-dist(u,v))>.002:continue
        margin=head+clear
        if sides is not None:
            sa,sb=sides[a],sides[b]
            if not sa and not sb:continue
            # One inside and one outside share the same painted triangle. Narrow external pairs
            # must also leave room for the opposite tip and the centred value.
            if sa!=sb:margin=float('inf')
            else:margin=2*(head+clear)
        if min(first,second)>=margin and (*a,i)not in blocked and (*b,j)not in blocked:continue
        out[a]['styles'][i]=out[b]['styles'][j]=3
    return [entry for entry in out.values()if 3 in entry['styles']]

def narrow_chains(o,*,head=4.08,clear=.3,obstructed=()):
    """Use after fitting arrow direction and refreshing native display data, only on an editable working file."""
    from turret_short import apply_dots,verify_dots
    items=[];sides={}
    for item in o.done:
        if item['kind']not in ('h','v') or item['opt'].get('fixed_head'):continue
        side=item['opt'].get('arrow')
        if side not in (0,1):continue
        sides[item['k'],item['n']]=int(side)
        d=int(item['kind']=='v')
        k=item['k']
        ends=[[o.loc(k,j,d),item['xy'][1-d]][::1-2*d]for j in item['ref']]
        items.append((k,item['n'],d,item['mm'],ends))
    plan=common_tips(items,head=head,clear=clear,obstructed=obstructed,sides=sides)
    for d in plan:d['arrow']=sides[d['view'],d['name']]
    if plan:
        apply_dots(o.batch,plan)
        verify_dots(o.V,plan)
    return plan

"""Do not use file stems, order numbers or screenshot examples as the part name."""
def design_identity(values,*,part_name=None,drawing_no=None,confirmed=False):
    def clean(t):return (str(t)if t is not None else '').strip()
    name=clean(values.get('名称'))
    number=clean(values.get('图号'))
    if name.startswith('$'):name=''
    if number.startswith('$'):number=''
    if drawing_no is not None:
        candidate=clean(drawing_no)
        if number and candidate and candidate!=number and not confirmed:raise ValueError('两处图号不一致')
        number=candidate or number
    if part_name is not None:
        proposed=clean(part_name)
        if name and proposed and proposed!=name and not confirmed:raise ValueError('需先核对模型中的正式名称')
        name=proposed or name
    if name==number and number and not part_name:name=''
    if not name and not number:raise ValueError('名称、图号均无依据，需确认其中一项')
    return {'名称':name,'图号':number}

def drawing_fields(files,prior,*,product_code='',designation='',drawing_number='',revision='',drawing_date='',kind='工装图'):
    """The product number at the front of 名称 and the fixture 图号 are separate, both opaque strings."""
    import xml.etree.ElementTree as ET
    from datetime import date
    prefix=str(product_code or '').strip()
    caption=str(designation or '').strip()
    if prefix and not caption.startswith(prefix):caption=prefix+caption
    number=str(drawing_number or '').strip()
    if not (caption or number):raise ValueError('至少需要已确认的产品图号、零件名称或工装图号')
    fields=ET.parse(files.properties)
    values={}
    for control in fields.iter('Control'):
        key=control.get('PropName')
        if not key:continue
        existing=str(prior.get(key)or '').strip()
        default=str(control.get('DefaultValue')or '').strip()
        active=existing or default
        if control.get('Mode')=='Date' and not active and drawing_date:
            active=drawing_date if isinstance(drawing_date,str)else drawing_date.strftime('%Y/%m/%d')
        if active:values[key]=active
    values['名称']=caption
    values['图号']=number
    from factory_identity import revision_text
    active=revision if revision is not None and str(revision).strip() else prior.get('版本','')
    if active is None or not str(active).strip() or str(active).startswith('$PRP'):active='00'
    values['版本']=revision_text(active)
    if not values.get('图类'):values['图类']=kind
    if not values.get('比例'):values['比例']='$PRP:"SW-图纸比例(Sheet Scale)"'
    return values

def write_form(drawing,values,*,owned=()):
    """Populate actual editable drawing properties. Keep every sheet note linked to its original property."""
    mgr=drawing.Extension.CustomPropertyManager('')
    prior=readproperties(drawing)
    for key,value in values.items():
        old=prior.get(key)
        if old==value:continue
        if key not in owned and old and not old.startswith('$PRPSHEET:'):
            raise ValueError('保留已有字段 '+key)
        if key in prior:mgr.Set2(key,value)
        else:mgr.Add3(key,30,value,2)
        require((drawing.CustomInfo2('',key)or '')==value,'自定义属性回读失败 '+key)
    return readproperties(drawing)
