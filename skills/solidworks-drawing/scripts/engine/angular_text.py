"""Native angular text orientation. Never change a sheet template or overwrite a value."""
from math import isfinite, remainder, tau

from association_guard import require

GB='GB/T 4458.4-2003'
TEMPLATE='template'
BROKEN_HORIZONTAL=2  # swDisplayDimensionLeaderText_e.swBrokenLeaderHorizontalText


def select_standard(name):
    require(name in (GB,TEMPLATE),'未实现此角度尺寸制式，先核实项目要求')
    return name


def fixed_text(di,model):
    """Read the effective *angle* option even when the local property returns -1."""
    style=(model.Extension.GetUserPreferenceInteger(372,201)
           if di.GetUseDocBrokenLeader else di.GetBrokenLeader2)
    return style in (BROKEN_HORIZONTAL,4)


def set_angle(di,standard=GB):
    """Call for a newly created angular dimension before positioning its text."""
    if select_standard(standard)==TEMPLATE:
        return False
    require(di.Type2==3 and not di.GetOverride,'只调整受模型驱动的角度尺寸')
    if not di.GetUseDocBrokenLeader and di.GetBrokenLeader2==BROKEN_HORIZONTAL:
        return False
    value=di.GetDimension2(0).SystemValue
    di.SetBrokenLeader2(False,BROKEN_HORIZONTAL)
    require(not di.GetUseDocBrokenLeader and di.GetBrokenLeader2==BROKEN_HORIZONTAL
            and not di.GetOverride and abs(di.GetDimension2(0).SystemValue-value)<1.e-9,
            '角度文字未水平设置或实测夹角改变')
    return True


def verify_text(record,standard=GB):
    """Check actual glyphs after redraw or reopen. The setting alone is insufficient."""
    if select_standard(standard)==TEMPLATE:
        return
    key=(record.get('view'),record.get('name'))
    items=record.get('text',())
    locations=record.get('placement',())
    require(record.get('dimension',{}).get('type')==3 and items and len(items)==len(locations),
            str(key)+' 缺少角度尺寸的实测字向')
    numbers=[i for i,item in enumerate(items) if any(ch.isdigit() for ch in item[0])]
    require(numbers,str(key)+' 角度尺寸没有数字')
    for i in numbers:
        rot=locations[i][1]
        require(rot is not None and isfinite(rot) and abs(remainder(rot,tau))<1.e-6,
                str(key)+' 角度尺寸数字未水平正向显示')
