"""The back-face marker belongs to the native counterbore paragraph, never to a sheet note."""
import re


def _require(test, why):
    if not test:
        raise ValueError(why)


def counterbore_text(raw, *, rear=True):
    """Protect every Hole Wizard variable and symbol, including the depth termination."""
    _require(isinstance(rear, bool), '需由实体核实沉孔所在面')
    _require(isinstance(raw, str) and raw.count('<HOLE-SPOT>') == 1, '未识别到唯一沉孔段')
    lower = raw.lower()
    parts = raw.split('<HOLE-SPOT>')
    _require('<hw-cbdia>' in parts[1].lower() and '<hw-cbdepth>' in parts[1].lower()
             and '<HOLE-DEPTH>' in parts[1], '沉孔直径或深度未关联模型')
    _require(re.search(r'<hw-(?:thruholedia|holedia|tapdrldia|thrutapdrldia)>', parts[0], re.I)
             and ('<hw-thru>' in lower or '<HOLE-DEPTH>' in parts[0]), '底孔标注未关联模型')
    _require(re.search(r'(?:\r\n|\r|\n)[ \t]*(?:背面|反面)?[ \t]*$',parts[0]),
             '核实沉孔行起始位置')
    _require(raw.count('背面') + raw.count('反面') <= 1, '重复方向标识')
    base = re.sub(r'(?:背面|反面)[ \t]*$', '',parts[0])
    _require('背面' not in base+parts[1] and '反面' not in base+parts[1], '方向标记不在沉孔前')
    return base+('背面' if rear else '')+'<HOLE-SPOT>'+parts[1]


def size_groups(rows, anchors, rear_by_tag):
    """Return merged ranges only when the entire size group agrees on the operation side."""
    _require(rows and len(set(rows.values()))==len(rows) and set(rows)==set(anchors)
             and set(rows.values())==set(rear_by_tag), '孔位标签与进刀面清单不符')
    groups={}
    for row,tag in sorted(rows.items()):
        _require(isinstance(rear_by_tag[tag],bool), '缺少实体方向')
        groups.setdefault(anchors[row],[]).append(row)
    result=[]
    for master,items in groups.items():
        _require(items==list(range(master,master+len(items))), '合并大小格的行范围异常')
        sides={rear_by_tag[rows[r]] for r in items}
        _require(len(sides)==1, '同一大小格合并了正反面孔，须按实际入口拆组')
        if True in sides:
            result.append((master,items[-1],tuple(rows[r] for r in items)))
    return result


def validate_size(shown, *, rear):
    """Read the evaluated master cell. Only the actual counterbore may carry this prefix."""
    _require(isinstance(rear,bool) and isinstance(shown,str),'未核实进刀面')
    _require('反面' not in shown and shown.count('背面')==int(rear),'大小格的背面标记遗漏或重复')
    _require(shown.count('<HOLE-SPOT>')==1 and re.search(
        r'(?:\r\n|\r|\n)[ \t]*'+('背面' if rear else '')+r'<HOLE-SPOT>\s*<MOD-DIAM>',shown),
        '背面应在大小格沉孔行的原生符号前')
    _require('<HOLE-DEPTH>' in shown.split('<HOLE-SPOT>')[1], '缺少沉孔深度')
    return True


def table_sides(pack, by_tag, view):
    """Bind entry side to the live hole rim, even after sorting, array or letter changes."""
    _require(isinstance(by_tag,dict) and by_tag and len(set(by_tag.values()))==len(by_tag),'实体孔口重复')
    _require(not pack.get('issues'),'孔组有未决事项')
    by_rim={}
    for g in pack['groups']:
        if g.get('table') and g['view']==view:
            if g.get('cb'):
                _require(isinstance(g.get('reverse'),bool) and g.get('cb_depth',0)>0,'未完成沉孔分层')
            for rim in g['rims']:
                _require(rim not in by_rim,'同一孔口属于多个孔组')
                by_rim[rim]=bool(g.get('cb') and g['reverse'])
    _require(set(by_tag.values())==set(by_rim),'孔表与当前实体不对应')
    return {tag:by_rim[rim] for tag,rim in by_tag.items()}


def reconcile(read, write, rear_by_tag, *, verify_only=False):
    """Read labels, merge anchors and evaluated text. Apply at most one native edit per group.
    'write' opens the native Size PropertyManager and preserves variable text. Rebuild upstream.
    """
    rows,anchors,cells=read()
    groups=size_groups(rows,anchors,rear_by_tag)
    expected=dict(cells)
    changes=[]
    for first,last,tags in groups:
        body=cells[first]
        if '背面' not in body and '反面' not in body:
            _require(not verify_only, '背面沉孔在重建后丢失')
            expected[first]=body.replace('<HOLE-SPOT>','背面<HOLE-SPOT>')
            changes.append((first,last,tags))
        validate_size(expected[first],rear=True)
    for root in set(anchors.values()):
        if not rear_by_tag[rows[root]] and '<HOLE-SPOT>' in cells[root]:
            validate_size(cells[root],rear=False)
    for first,last,tags in changes:
        prior,actual=write(first,last)
        _require(counterbore_text(prior)==actual,'标注尺寸文字中存在手写数值或变量变更')
    if changes:
        final_rows,final_anchors,values=read()
        _require(rows==final_rows and anchors==final_anchors and expected==values,'孔组、位置或原生尺寸发生额外变化')
    return {'checked':sum(len(q[2]) for q in groups),'groups':len(groups),'edited':len(changes)}


def through_pilot_text(raw):
    """A fully broken-through pilot can still carry a finite thread. Preserve live thread and drill values."""
    _require(isinstance(raw,str) and raw.count('<hw-threaddepth>')==1 and raw.count('<hw-threaddesc>')==1,
             '不是带有效牙深的原生螺纹文字')
    parts=raw.splitlines()
    _require(len(parts)==2 and '<hw-threaddesc>' in parts[0] and '<hw-threaddepth>' in parts[0]
             and parts[0].count('<HOLE-DEPTH>')==1 and parts[1].count('<hw-tapdrldia>')==1,
             '牙深段或底孔变量不符')
    _require(re.fullmatch(r'\s*<MOD-DIAM>\s*<hw-tapdrldia>\s*(?:<HOLE-DEPTH>\s*<hw-tapdrldepth>|通孔|完全贯穿|<hw-thru>)\s*',parts[1]),
             '保留其他已编辑的底孔信息，交工艺核实')
    return re.sub(r'<HOLE-DEPTH>\s*<hw-tapdrldepth>(?=\s*$)','通孔',raw)
