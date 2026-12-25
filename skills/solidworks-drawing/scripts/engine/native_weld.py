"""Capture native SOLIDWORKS weld symbols including sides, flag, tail and actual glyphs."""
from collections import Counter
from association_guard import require

def capture(ann,call,*,ink=None):
    s=call(ann.GetSpecificAnnotation)
    require(s and call(s.IsAttached) and not ann.IsDangling and ann.GetLeaderCount,
            '焊缝符号缺少接头关联或箭头')
    if ink is None:
        data=call(ann.GetDisplayData)
        ink=[data.GetTextAtIndex(i)for i in range(data.GetTextCount)]
    fields=[s.GetText(i)or '' for i in range(1,10)]
    glyphs=[f for f in fields[1:6:4]if f]
    require(glyphs and all(f.startswith('<WELD-') and f.endswith('>') for f in glyphs),
            '未读到有效原生焊缝基本符号')
    require(not (Counter(glyphs)-Counter(ink)), '焊缝符号字段存在但图面没有实际符号')
    tail=bool(call(s.GetProcess))
    if tail:require(fields[8].strip() and fields[8].strip() in [t.strip()for t in ink],'缺少焊缝尾注')
    return dict(fields=fields,side=int(call(s.GetSymmetric)),contour=[s.GetContour(k)for k in (True,False)],
                peripheral=bool(call(s.GetPeripheral)),field=int(call(s.GetFieldWeld)),
                stagger=bool(call(s.GetStagger)),tail=tail,reference=bool(call(s.GetProcessReference)))
