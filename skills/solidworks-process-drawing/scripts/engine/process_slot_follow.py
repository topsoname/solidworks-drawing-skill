"""Verify the reconstructed slot plan against actual marks in the two native views."""
from math import dist, pi, remainder

from process_chain import require
from process_slot_leader import read_path


def _mm(p):
    return [x*1000 for x in p[:2]]


def _arrows(op, d):
    k = int(op['type']=='v')
    arrows = sorted(d['dd']['arrows'],key=lambda a:a[k])
    first = 1 if op['arrow']=='inside' else -1
    require(len(arrows)==2,'缺少一个原生端点')
    heads = []
    for h,sgn,kind,tip in zip(arrows,(first,-first),op['heads'],op['tips']):
        require(len(h)>=9 and dist(_mm(h),tip)<.003, '尺寸线端点或排列层级变化')
        require(h[8]==kind, '箭头或共端实心点样式变化')
        require(kind==3 or abs(h[3+k]-sgn)<.0001, '箭头内外方向变化')
        heads.append(int(h[8]))
    return heads


def _candidates(op, controls):
    for r in controls:
        if not (r['role']==op['role'] and r['view']==op['view'] and
                r.get('axis')==op.get('axis') and abs(r['value']-op['value_mm'])<.0001):
            continue
        if 'slot' in op and r.get('slot')!=op['slot']:
            continue
        if 'rim' in op and op['rim']!=r.get('rim'):
            continue
        if 'rims' in op and sorted(op['rims'])!=sorted(r.get('rims',[])):
            continue
        if 'tips' in op and (len(r['tips'])!=2 or any(
                abs(a[int(op['type']=='v')]-b[int(op['type']=='v')])>.003
                for a,b in zip(r['tips'],op['tips']))):
            continue
        yield r


def follow(plan, style, display, controls):
    """Actual geometry and joint membership have already passed blank_review."""
    problems, checked, seen = [], [], set()
    for op in plan['dimensions']:
        issue=dict(kind='slot_placement',view=op['view'],label=op['text'],
                   expected_mm=op['position_mm'],role=op['role'])
        try:
            candidates=list(_candidates(op,controls))
            require(len(candidates)==1 and candidates[0]['key'] not in seen,
                    '受控跨距、标注数量或所选代表槽改变')
            row=candidates[0]
            d=display[row['key']]
            seen.add(row['key'])
            issue.update(name=row['name'],key=row['key'],position_mm=d['position'][:2])
            require(dist(d['position'][:2],op['position_mm'])<.004,'尺寸位置变化')
            glyphs=d['dd']['display']
            require(glyphs and ''.join(d['text']).replace(' ','')==op['text'] and
                    all(abs(z[1]-style['height'])<.001 for z in glyphs),
                    '已有标注数量、数值或字高与本方案不同')
            if op['type'] in ('r','d'):
                adjacent = [(s[:2],s[3:5]) for r in controls if r['key']!=row['key']
                            and r['view']==op['view']
                            for s in display[r['key']]['dd'].get('segs',())]
                route = dict(leader=read_path(op,d['dd'],style,plan['rim_mm'],adjacent))
                heads = []
            else:
                route = {}
                heads = _arrows(op,d)
            checked.append(dict(name=row['name'],view=row['view'],role=row['role'],
                                heads=heads,position_mm=op['position_mm'],**route))
        except (ValueError,TypeError,KeyError,IndexError,OverflowError) as exc:
            problems.append(dict(issue,detail=str(exc)))
    if not problems and len(seen)!=len(controls):
        problems.append(dict(kind='slot_inventory',detail='存在多余原生尺寸'))
    for sym in plan['skins']:
        if sum(d['t']==7 and d.get('view',sym['view'])==sym['view'] and
               dist(d['position'][:2],sym['position_mm'])<.004 and
               abs(remainder(sym['angle']-d['angle'],2*pi))<.00002 for d in display.values())!=1:
            problems.append(dict(kind='slot_finish',detail='板面符号的位置或方向不一致',
                                 view=sym['view'],expected_mm=sym['position_mm']))
    return dict(complete=not problems,checked=checked,checkpoints=problems)
