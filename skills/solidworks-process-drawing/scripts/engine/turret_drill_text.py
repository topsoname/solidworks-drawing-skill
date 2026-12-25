"""工程图孔标注字段。区分孔向导联动项、不同孔口及同轴油道的真实起算面。"""
from math import isfinite
D='<MOD-DIAM>'
Z='<HOLE-DEPTH>'
SP='<HOLE-SPOT>'
TAP=D+'<hw-tapdrldia>'+Z+'<hw-tapdrldepth>'
THRU=D+'<hw-diam>'
PASS=' 通孔'
OPEN_PILOT='底孔'+D+'<hw-tapdrldia>'+PASS
DCB=SP+D+'<hw-cbdia>'+Z+'<hw-cbdepth>'
def number(x):
    if x is None or not isfinite(float(x)) or float(x)<=0:raise ValueError('没有有效的正尺寸')
    return f'{x:.4f}'.rstrip('0').rstrip('.')
def qty(n,live=True):
    if int(n)!=n or n<1:raise ValueError('孔数无效')
    return ('<NUM_INST>-'if live else f'{n}-')if n>1 else ''
def layers(data):
    return '\r\n'.join(data)
def thread(rows,*,combined=False,uniform=False):
    keys={(t['kind'],t['spec'],t['diameter'],t.get('tap_through'),t.get('bore_through'),
           t.get('nominal_thread_depth'),t.get('nominal_bore_depth'))for t in rows}
    if len(keys)!=1 or rows[0]['kind']!='thread':raise ValueError('不同要求的孔不能共用攻丝参数')
    r=rows[0]
    head=qty(len(rows),not combined)+'<hw-threaddesc>'
    if not r.get('tap_through'):
        number(r.get('nominal_thread_depth'))
        head+=Z+'<hw-threaddepth>'
    else:head+=' 攻通'
    if uniform:head+=' 均布'
    if r.get('bore_through'):return head,OPEN_PILOT
    number(r.get('nominal_bore_depth'))
    return head,TAP
def plain(n,through=False,both=False,*,opening=None,included_angle=None):
    line=qty(n)+THRU+(PASS if through else '')
    if both:
        if not through:raise ValueError('两端埋头必须明确贯穿')
        return line,'两端<HOLE-SINK>'+D+number(opening)+'×'+number(included_angle)+'<MOD-DEG>'
    return '',line if through else line+Z+'<hw-depth>'
def depth_at_entry(actual):
    """从最终孔口量深，已知钻尖/退出面优先，跨孔接通按设计起算换算。"""
    actual_depth=actual.get('bore_depth')
    if actual_depth is not None:return actual_depth
    if actual.get('bore_through'):return None
    intended=actual.get('nominal_bore_depth')
    if intended is None or actual.get('entry_offset') is None:raise ValueError('实际起点或终点未知')
    depth=intended-actual['entry_offset']
    if depth<=0:raise ValueError('孔深小于孔口改变量')
    return depth
def pipe(spec,n=1,*,recess=None,steps=(),each_group=False,changed_pilot=None,dynamic_spot=False):
    if not spec.startswith('Rc'):raise ValueError('缺少管螺纹规格')
    head=qty(n,not each_group)+spec
    body=[TAP if changed_pilot is None else D+number(changed_pilot[0])+Z+number(changed_pilot[1])]
    if recess:
        size,depth=recess
        spot=SP+D+number(size)+(Z+number(depth)if depth is not None else '')
        body.append(spot)
    if dynamic_spot:body.append(DCB)
    for dia,deep in steps:body.append(D+number(dia)+Z+number(deep))
    return head,layers(body)
