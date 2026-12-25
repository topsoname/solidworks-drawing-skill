"""SOLIDWORKS 2021 geometric tolerance frames, preserving actual datum cells."""
import re
from math import isfinite
from association_guard import require

_FORM={'STRAIGHT','FLAT','CIRC','CYL'}
_DIRECTION={'PARA','PERP','ANGULAR'}
_RUN={'SRUN','TRUN'}
_PROFILE={'LPROF','SPROF'}
_SYMBOLS=_FORM|_DIRECTION|_RUN|_PROFILE|{'POSI','CONC','SYMMETRY'}
_SURFACE={'FLAT','CIRC','CYL'}|_RUN|_PROFILE
_DIAMETER={'STRAIGHT','POSI','CONC'}|_DIRECTION
_NUMBER=r'(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)'
_SPEC=re.compile(rf'(D?)({_NUMBER})(?:/({_NUMBER})(?:[x×]({_NUMBER}))?)?(?: CZ)?')


def label(s):
    require(isinstance(s,str) and re.fullmatch(r'(?:[A-Z]|([A-Z])\1)[0-9]*',s),
            '基准要素代号须为大写字母或重叠字母，可加数字')
    return s


def cells(ds):
    """A1-A2 is one common datum. ['A1','A2'] means two ordered datums."""
    if isinstance(ds,str):
        # Compatibility with old unnumbered shorthand such as "ABC".
        if not ds:return ()
        if re.fullmatch('[A-Z]{2,3}',ds):ds=list(ds)
        else:
            require(re.fullmatch(r'[A-Z][0-9]*(?:-[A-Z][0-9]*)*',ds),
                    '多格或多字母基准请逐格给出列表，共同基准在同一格用 - 连接')
            ds=[ds]
    require(isinstance(ds,(list,tuple)) and len(ds)<=3,'每行基准引用不超过三格，不能截断')
    used=set()
    for cell in ds:
        require(isinstance(cell,str) and cell,'基准格不得留空或跳格')
        for name in cell.split('-'):
            label(name)
            require(name not in used,'同一公差行重复引用基准要素 '+name)
            used.add(name)
    return tuple(ds)


def material_field(n):
    """The modifier is native frame data, not a suffix in the printed value."""
    if isinstance(n,str) and n.endswith((' M',' L')):
        return n[:-2],'<MOD-'+n[-1]+'MC>'
    return n,''


def normalize(frames,feature=None):
    """Validate a writer request only. Never infer a tolerance or a datum."""
    require(isinstance(frames,(list,tuple)) and frames,'公差框为空')
    if isinstance(frames[0],str):frames=[frames]
    require(len(frames)<=2,'SOLIDWORKS 2021 每个标注最多两行独立公差框')
    out=[]
    for row in frames:
        require(isinstance(row,(list,tuple)) and len(row)==3,'公差行须给出符号、数值和基准格')
        code,n,ds=row
        require(isinstance(code,str) and code in _SYMBOLS,'无法识别的几何公差符号')
        value,modifier=material_field(n)
        spec=_SPEC.fullmatch(value) if isinstance(value,str) else None
        if modifier:
            require(feature in (None,'axis') and code in _DIRECTION|{'POSI','STRAIGHT'} and
                    spec and value=='D'+spec[2],
                    '实体要求只支持已确认的圆柱尺寸要素轴线及单一直径公差带')
        require(spec and all(isfinite(float(x)) and
                (float(x)>0 or (modifier and not x.strip('0.'))) for x in spec.groups()[1:] if x),
                '几何公差需正数，特殊公差带及修饰符须先确认原生表达')
        refs=cells(ds)
        require(code not in _FORM or not refs,'直线度、平面度、圆度和圆柱度不引用基准')
        require(code not in _DIRECTION|_RUN|{'CONC','SYMMETRY'} or refs,
                '此方向、跳动或中心关系公差缺少基准')
        require(not spec[1] or code in _DIAMETER,'此公差带不应加直径符号')
        if feature=='axis':
            require(code not in _SURFACE|{'SYMMETRY'},'表面公差不得挂到孔轴线')
        elif feature=='median':
            require(code=='SYMMETRY' and len(refs)==1 and value==spec[2],
                    '槽中面仅支持已确认的单格基准对称度和两平行平面公差带')
        elif feature in ('face','surface','plane'):
            require(not spec[1] and code not in ('CONC','SYMMETRY'),
                    '实面公差与圆柱公差带或中心要素不符')
            if feature=='plane':
                require(code not in ('CIRC','CYL'),'平面不能指定圆度或圆柱度')
        elif feature=='edge':
            require(not spec[1] and code not in ('CONC','SYMMETRY'),'圆柱带和中心公差需引用对应尺寸，不能借轮廓代替轴线')
        elif feature is not None:
            require(False,'尚不能核实此被测要素类型')
        out.append((code,n,refs))
    return tuple(out)


def capture(gt,call):
    """Store both values, all datum cells and all modifiers, even for legacy marks."""
    count=call(gt.GetFrameCount)
    require(count in (1,2),'原生公差框行数异常')
    rows=[]
    for j in range(1,count+1):
        syms=gt.GetFrameSymbols3(j)
        vals=gt.GetFrameValues(j)
        dia=gt.GetFrameDiameterSymbols(j)
        require(syms and len(syms)==6 and vals and len(vals)==5 and dia and len(dia)==2,
                '原生公差框的数值、基准或修饰符不完整')
        rows.append(dict(symbol=syms[0],values=list(vals[:2]),datums=list(vals[2:]),
                         diameter=[bool(x)for x in dia],modifiers=list(syms[1:])))
    return rows


def expected(prepared):
    result=[]
    for code,n,ds in prepared:
        value,modifier=material_field(n)
        result.append(dict(symbol='<IGTOL-'+code+'>',values=[value.removeprefix('D'),''],
                      datums=list(ds)+['']*(3-len(ds)),diameter=[value.startswith('D'),False],
                      modifiers=[modifier,'','','','']))
    return result


def write(gt,prepared,call):
    for j,r in enumerate(expected(prepared),1):
        mods=r['modifiers']
        gt.SetFrameSymbols2(j,r['symbol'],r['diameter'][0],mods[0],False,*mods[1:])
        require(gt.SetFrameValues2(j,*r['values'],*r['datums']),'原生公差框写入失败')
    require(capture(gt,call)==expected(prepared),'原生公差框符号、数值、直径或基准分格与指定内容不符')


def slot_width(proof):
    """Only a single native width from two proved flanks defines this median plane."""
    if proof.get('measure')!='width' or proof.get('axis') not in ('h','v'):return False
    if proof.get('role')=='keyway':
        pair=proof.get('geometry',())
        return (len(pair)==2 and all(q and q[0]=='line' for q in pair)
                and pair[0]!=pair[1])
    if proof.get('role')=='obround' and proof.get('count')==1:
        pair=proof.get('refs',())
        return len(pair)==2 and pair[0]!=pair[1]
    return False


def preflight(actions):
    """Check relationships before the first native annotation is written."""
    dimensions={}
    for i in actions:
        op=i['kind']
        if op=='size' and i.get('id'):
            require(i['id'] not in dimensions,'本件尺寸代号重复')
            dimensions[i['id']]=i
        if op not in ('gtol','datum'):continue
        ref=i.get('dimension')
        require(bool(ref)!=('edge' in i),'须在本视图明确唯一的尺寸或投影边')
        if ref:
            require(ref in dimensions and dimensions[ref]['view']==i['view'],'引用尺寸未先建立或与标注不在同一视图')
        if op=='datum':
            label(i.get('label'))
            continue
        feature=i.get('feature','edge')
        require((feature in ('axis','median'))==bool(ref),'轴线和槽中面需实测尺寸，面公差独立引出')
        if feature=='median':
            parent=dimensions[ref]
            require(slot_width(parent.get('proof',{})) and not parent.get('spec',{}).get('reference'),
                    '对称度必须引用本槽的两侧壁宽度，不可引用参考尺寸')
        prepared=normalize(i.get('frames'),feature)
        if any(material_field(n)[1] for _,n,_ in prepared):
            parent=dimensions[ref]
            spec=parent.get('spec',{})
            require(not spec.get('reference') and spec.get('tol')!=1 and 'limits' in spec,
                    '实体要求须能核对已确认的极限尺寸，参考尺寸和理论正确尺寸不能补偿')
            role=parent.get('proof',{}).get('role')
            require(parent.get('axis')=='d' or role in ('journal','diameter','section_diameter'),
                    '实体要求需要明确的圆柱直径')


def review_items(actions):
    """Report all independent conflicts, even if the first one prevents a CAD write."""
    from association_guard import AssociationError
    for j,item in enumerate(actions):
        if not isinstance(item,dict) or item.get('kind') not in ('datum','gtol'):continue
        try:
            if item['kind']=='datum':
                label(item.get('label'))
            else:
                feature=item.get('feature','edge')
                require((feature in ('axis','median'))==bool(item.get('dimension')),
                        '轴线和槽中面应引用实测尺寸，面公差应单独引至实面')
                normalize(item.get('frames'),feature)
        except AssociationError as exc:
            yield ['公差框',dict(operation=j,view=item.get('view'),id=item.get('id'),
                reason=str(exc),request={k:item[k] for k in ('feature','frames','label','dimension')
                                         if k in item})]
