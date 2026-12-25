"""Scales for single-scale shop drawings. Paper dimensions stay in millimetres."""
from fractions import Fraction
from math import isfinite
from re import fullmatch
from process_chain import number, require, fmt


def _positive(x):
    n=x if type(x) is Fraction else number(x)
    require(n>0,'比例及有效尺寸必须为正值')
    return n


def factor(pair):
    require(isinstance(pair,(list,tuple)) and len(pair)==2,'请给出图上长度与实物长度的比')
    a,b=map(_positive,pair)
    return a/b


def lettering(pair):
    k=factor(pair)
    return '1:'+fmt(1/k) if k<1 else fmt(k)+':1'


def _series(bound):
    """GB/T 14690, tables 1 and 2. Derive decades instead of fixing stock sizes."""
    yield Fraction(1),1
    decade=1
    while decade<=bound:
        for q in (2,5,10):
            yield Fraction(1,q*decade),1
            yield Fraction(q*decade),1
        for q in (15,25,30,40,60):
            yield Fraction(10,q*decade),2
        for q in (25,40):
            yield Fraction(q*decade,10),2
        decade*=10


def choices(minimum, maximum, *, extra=True):
    """Return largest first. Minimum is a legibility limit, maximum a geometric bound."""
    low,high=map(_positive,(minimum,maximum))
    require(type(extra) is bool,'需明确是否允许第二表')
    if high<low:
        return []
    out=[(k,t) for k,t in _series(max(high,1/low)) if low<=k<=high and (extra or t==1)]
    result=[]
    for k,t in sorted(out,reverse=True):
        a,b=(Fraction(1),1/k) if k<1 else (k,Fraction(1))
        result.append(dict(ratio=[float(a),float(b)],title=lettering([a,b]),
                           factor=float(k),table=t))
    return result


def fit_rectangles(model,usable,*,fixed=(0,0)):
    """Bound a uniform scale by both template axes, excluding fixed-size detail.

    'model' may include several views in the same projection row. Fixed paper
    text and inter-view spaces are subtracted before scaling the model.
    """
    require(all(isinstance(z,(list,tuple)) and len(z)==2 for z in (model,usable,fixed)),
            '须给出模型、可用区和固定占位的宽与高')
    limits=[]
    for extent,available,paper in zip(model,usable,fixed):
        m,a=_positive(extent),_positive(available)
        b=number(paper)
        require(0<=b<a,'固定标注已占满可用区')
        limits.append((a-b)/m)
    return min(limits)


def _text_scale(raw):
    require(isinstance(raw,str),'缺少标题栏的实显比例')
    m=fullmatch(r'\s*(\d+(?:\.\d+)?)\s*[:∶：]\s*(\d+(?:\.\d+)?)\s*',raw)
    require(m,'标题栏应给出可读的数字比例')
    return factor(m.groups())


def read_scale(pair,*,sheet,title,views):
    """Check the actual title, sheet, ratios and orientation matrices independently.

    Only intended for a single planned scale with no magnified auxiliary views.
    The caller validates which views must be present and their relationships.
    """
    wanted=factor(pair)
    require(choices(wanted,wanted),'图纸比例不属于指定的制图比例系列')
    require(views and isinstance(views,dict),'缺少实际视图及比例')
    wrong=[]
    def compare(kind,v,name=None):
        if abs(float(v-wanted))>float(wanted)*1.e-7:
            wrong.append(dict(kind=kind,view=name,observed=float(v),required=float(wanted)))
    compare('sheet_scale',factor(sheet))
    try:
        seen=_text_scale(title)
    except ValueError as exc:
        wrong.append(dict(kind='title_scale',observed=title,required=lettering(pair),detail=str(exc)))
    else:
        compare('title_scale',seen)
    readings=[]
    for name,row in views.items():
        require(isinstance(name,str) and name and isinstance(row,dict),'实际视图名错误')
        mat=row['matrix']
        require(isinstance(mat,(tuple,list)) and len(mat)>=13 and
                all(type(q) in (float,int) and isfinite(q) for q in mat[:13]),'视图变换无效')
        current=_positive(row['scale'])
        actual=_positive(mat[12])
        compare('view_scale',current,name)
        compare('transform_scale',actual,name)
        if 'ratio' in row:
            compare('view_ratio',factor(row['ratio']),name)
        readings.append(dict(view=name,scale=float(current),transform=float(actual)))
    return dict(complete=not wrong,checkpoints=wrong,title=title,views=readings)


def native_scale(sheet,views,title,pair):
    """Read the current native sheet and projected views without changing settings."""
    props=sheet.GetProperties2
    actual={}
    for v in views:
        name=v.GetName2
        require(name not in actual,'实际视图名重复')
        actual[name]=dict(scale=v.ScaleDecimal,ratio=list(v.ScaleRatio),
                          matrix=list(v.ModelToViewTransform.ArrayData))
    return read_scale(pair,sheet=list(props[2:4]),title=title,views=actual)


def print_widths(extension):
    """SW 2021 document settings for unmodified visible edges and dimensions.

    swLineFont*Thickness is a pen index, not a millimetre value. User-defined
    widths (swLW_CUSTOM) have their own preference keys. Check native overrides
    separately when layers, individual edges or component fonts are changed.
    """
    def width(pen,custom):
        index=extension.GetUserPreferenceInteger(pen,0)
        require(type(index) is int and (0<=index<=7 or index==10),'线型采用图层或其他绘制设置，请量取实际线宽')
        key=custom if index==10 else 48+index
        size=extension.GetUserPreferenceDouble(key,0)
        require(type(size) in (float,int) and isfinite(size) and size>0,'未能读取文档打印线宽')
        return 1000*size
    return dict(line_mm=width(53,89),dimension_mm=width(63,94))
