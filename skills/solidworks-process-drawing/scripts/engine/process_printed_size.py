"""Read what is visible in a native proof of a rough or blanking drawing.

The printed number, its unit and feature class remain separate. A finished
engineering drawing with explicit deviations requires its own tolerance reader.
"""
from collections import defaultdict
from math import acos, dist, isfinite, pi, remainder, sqrt
import re

from process_chain import fields, fmt, identifier, number, require


def _finite(x):
    return type(x) in (int,float) and isfinite(x)


def _same(a,b,tol=.00011):
    return _finite(a) and _finite(b) and abs(a-b)<=tol


def _compare_lines(lines,segments):
    """Two readbacks of the very same object may list segments in reverse."""
    remaining=lines[:]
    require(remaining and len(remaining)==len(segments),'线段数量不一致')
    for s in segments:
        require(len(s)==6 and all(map(_finite,s)),'原生显示数据缺少线段端点')
        x,y=s[:2],s[3:5]
        for i,(a,b) in enumerate(remaining):
            if min(max(dist(a,x),dist(b,y)),max(dist(a,y),dist(b,x)))<.001:
                remaining.pop(i)
                break
        else:
            raise ValueError('显示线段与原生校核记录不符')


def _text(record,d):
    glyphs=d['dd']['display']
    labels=[s[0] for s in glyphs]
    require(labels and all(isinstance(s,str) and s for s in labels) and
            labels==d['text']==[s[0] for s in record['text']],'读回文字与实际显示不符')
    require(len(glyphs)==len(record['placement']),'文字数量或位置记录有缺失')
    for i,(_,height,point,angle) in enumerate(glyphs):
        p,a=record['placement'][i]
        require(dist(point,p)<.001 and abs(remainder(angle-a,2*pi))<.00002 and
                _same(height,record['text'][i][1],.001) and height>0,'显示文字位置或字高不一致')
    require(record['font'][0]==d['dd']['font'][0] and
            _same(record['font'][1],d['dd']['font'][1],.001),'显示字体或字高不一致')
    _compare_lines(record['lines'],d['dd']['segs'])
    return ''.join(labels).replace(' ','')


def _leg(record):
    """For a C callout, SW SystemValue is an angle, not a leg in metres."""
    dim=record['dimension']
    require(_same(dim['value'],pi/4,1.e-8) and dim['secondary']['tolerance']=={'type':0},
            'C 型倒角需确认 45 度及另一尺寸')
    edges=record['targets']
    require(len(edges)==2 and all(v[0]=='edge' and v[1][0]=='line' for v in edges),
            '倒角应关联实际斜边及相交直边')
    a,b=[v[1][1:3] for v in edges]
    require(min(dist(p,q) for p in a for q in b)<.0002,'倒角引线指向未相交的轮廓')
    def delta(pair):
        return [x-y for x,y in zip(*pair)]
    u,v=delta(a),delta(b)
    s,t=dist(*a),dist(*b)
    require(s>0 and t>0,'倒角轮廓退化')
    cosine=abs(sum(x*y for x,y in zip(u,v))/(s*t))
    require(abs(acos(min(1.,cosine))-pi/4)<.00001,'倒角几何角度不符')
    length=dim['secondary']['value']*1000
    require(_same(s,length),'倒角实长与原生线性分量不符')
    return s/sqrt(2.)


def _radius(record):
    arc,=record['targets']
    if arc[0]=='silhouette':
        require(arc[1]==3002 and arc[5][:2]==['face',4005],'缺少真实圆角轮廓')
        return arc[4][6]*1000
    require(arc[0]=='edge' and arc[1][0]=='circle' and 0<arc[1][4]<=2*pi+.00001,'缺少圆弧实边')
    return arc[1][3]


def read_size(record,d,*,linear_groups=False,diameter_groups=False,matrix=None):
    """Read a linear, diameter, R or C callout without explicit deviations."""
    dim=record['dimension']
    kind=dim['type']
    require(record['kind']==d['t']==4 and d['type']==kind and not dim['hole'] and
            record['name']==d['name'] and d.get('view',record['view'])==record['view'],
            '尺寸种类、标识或视图不一致')
    require(record['visible']==1 and d['override'] is False and d['dangling'] is False and
            record['targets'],'隐藏、悬空、替换数值或无关联')
    require(dim['tolerance']=={'type':0},'此尺寸自带公差，不能按未注公差读取')
    bore = linear_groups and kind==6
    require(dim['precision']==d['prec'] and dim['fields']==[d['prefix'],d['suffix'],'',''] and
            (d['suffix'] in ('贯穿','通孔') if bore else not d['suffix']),'主值前后文字或精度不一致')
    require(_finite(dim['value']) and dim['value']>0 and _same(d['value'],dim['value']*1000,.000002),
            '原生量取值不一致')
    text=_text(record,d)
    literal=text
    if dim['par']:
        require(text.startswith('(') and text.endswith(')'),'参考尺寸未显示括号')
        literal=text[1:-1]
    quantity=1
    native=dim['value']*1000
    prefix=d['prefix'].replace(' ','')
    if bore:
        require(not dim['par'] and literal.endswith(d['suffix']) and len(record['targets'])==1,
                '实际显示缺少贯穿说明或不是单一孔口')
        literal=literal[:-len(d['suffix'])]
        m=re.fullmatch(r'(?:([1-9][0-9]*)-)?<MOD-DIAM>',prefix)
        edge=record['targets'][0]
        require(m and m.group(1)!='1' and edge[0]=='edge' and edge[1][0]=='circle'
                and _same(edge[1][4],2*pi,.000001) and _same(_radius(record)*2,native),
                '整圆孔原生直径或数量前缀不符')
        quantity=int(m.group(1) or '1')
        role='bore'
    elif kind==5:
        role='radius'
        m=re.fullmatch(r'(?:([1-9][0-9]*)-)?R',prefix)
        require(m and _same(_radius(record),native),'圆弧前缀或实测半径不符')
        quantity=int(m.group(1) or '1')
    elif kind==10:
        role='chamfer'
        if prefix:
            require(re.fullmatch(r'[1-9][0-9]*-',prefix),'倒角只允许增加重复数量')
            quantity=int(prefix[:-1])
            require(quantity>1,'重复倒角至少应有两处')
        prefix+='C'
        from process_chamfer_outline import outlined,size as outlined_size
        native=outlined_size(record,d,matrix) if outlined(record) else _leg(record)
    elif diameter_groups and kind in (2,11,12) and re.fullmatch(r'[1-9][0-9]*-<MOD-DIAM>',prefix):
        quantity=int(prefix.split('-',1)[0])
        require(quantity>1,'重复槽底直径至少两处')
        role='diameter'
    elif diameter_groups and kind in (2,11,12) and re.fullmatch(r'[1-9][0-9]*×',prefix):
        quantity=int(prefix[:-1])
        require(quantity>1 and not dim['par'],'重复槽宽数量须大于一且为控制尺寸')
        role='length'
    elif linear_groups and kind==2 and re.fullmatch(r'[1-9][0-9]*-',prefix):
        quantity=int(prefix[:-1])
        require(quantity>1,'重复尺寸数量应大于一')
        role='length'
    else:
        require(kind in (2,11,12) and prefix in ('','<MOD-DIAM>'),'不支持的线性标注形式')
        role='diameter' if prefix else 'length'
    ends=d['dd']['arrows']
    if kind==10 and ends==[]:
        from process_chamfer_path import edge_record
        edge_record(record,d,matrix)
    else:
        require(isinstance(ends,(list,tuple)) and len(ends)==(1 if bore or kind in (5,10) else 2),
                '显示端点数量不符')
    require(literal.startswith(prefix),'实际显示缺少尺寸前缀')
    raw=literal[len(prefix):]
    require(re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',raw),'可见主值不唯一或缺少数值')
    printed=number(raw)
    require(printed>0 and _same(float(printed),native,.000002),'工序图可见值与实际量取值不符')
    return dict(view=record['view'],name=record['name'],kind=role,text=text,quantity=quantity,
                printed_mm=fmt(printed),native_mm=round(native,7),reference=bool(dim['par']),
                **({'suffix':d['suffix']} if bore else {}))


def printed_sizes(data):
    """Require a bijection between proof and display at (native view, name)."""
    fields(data,('stage','units','proof','display'))
    require(data['stage'] in ('rough_turning','plate_blanking') and data['units']=='mm',
            '需要粗车或板件下料的原生毫米制读回记录')
    proof=data['proof']
    rows=data['display']
    require(isinstance(rows,dict) and isinstance(proof,dict),'缺少显示或关联记录')
    lookup=defaultdict(list)
    records={}
    for record in proof['records']:
        if record['kind']!=4:
            continue
        name=identifier(record['name'])
        view=identifier(record['view'])
        require(view in proof['views'] and (view,name) not in records,'原生视图不存在或同视图内尺寸重名')
        lookup[name].append(view)
        records[view,name]=record
    require(records,'工程图没有原生尺寸')
    sizes=[]
    issues=[]
    for label,d in rows.items():
        if d.get('t')!=4:
            continue
        try:
            name=identifier(d['name'])
            candidates=lookup[name]
            if 'view' in d:
                view=identifier(d['view'])
            else:
                require(len(candidates)==1,'同名尺寸必须同时提供原生视图名')
                view=candidates[0]
            require((view,name) in records,'显示尺寸没有唯一对应的原生对象')
            rec=records.pop((view,name))
            drawing_view=proof['views'][view]
            matrix=drawing_view.get('transform') if d['type']==10 and isinstance(drawing_view,dict) else None
            size=read_size(rec,d,linear_groups=data['stage']=='plate_blanking',matrix=matrix,
                           diameter_groups=data['stage']=='rough_turning')
            sizes.append(dict(key=label,**size))
        except (ValueError,KeyError,TypeError,IndexError,OverflowError,AttributeError) as exc:
            issues.append(dict(kind='printed_size',key=label,detail=str(exc)))
    for view,name in sorted(records):
        issues.append(dict(kind='missing_display',view=view,name=name))
    return dict(status='hold' if issues else 'review_only',complete=not issues,
                released=False,approved=False,sizes=sizes,checkpoints=issues)
