"""The back-face marker belongs to the native counterbore paragraph, never to a sheet note."""
import re


def _require(test, why):
    if not test:
        raise ValueError(why)


# The default 2021 blind counterbore uses hw-diam/hw-depth. Some
# installations spell out the hole fields. Do not borrow another layer's depth.
_BLIND = {
    '<hw-diam>': '<hw-depth>',
    '<hw-holedia>': '<hw-holedepth>',
}
_THROUGH = {'<hw-thruholedia>', '<hw-holedia>', '<hw-diam>'}


def counterbore_text(raw, *, rear=True, kind=None):
    """Validate both paragraphs before changing only the counterbore prefix."""
    _require(isinstance(rear, bool), '需由实体核实沉孔所在面')
    _require(isinstance(raw, str), '缺少大小格原文')
    lines = re.split(r'(\r\n|\r|\n)', raw)
    _require(len(lines)==3, '底孔和沉孔须各有一行原生标注')
    pilot, newline, spot = lines
    first = re.fullmatch(
        r'[ \t]*<MOD-DIAM>[ \t]*(<hw-[a-z]+>)[ \t]*(?:(<HOLE-DEPTH>)[ \t]*)?(<hw-[a-z]+>)[ \t]*',
        pilot, re.I)
    _require(first, '底孔直径、终止或深度必须使用对应的原生变量')
    diameter, marker, end = first.groups()
    diameter, end = diameter.lower(), end.lower()
    if marker:
        _require(_BLIND.get(diameter)==end, '底孔直径和盲孔深度变量不匹配')
        actual = 'blind_cb'
    else:
        _require(diameter in _THROUGH and end=='<hw-thru>', '底孔缺少贯通变量')
        actual = 'cb'
    _require(kind is None or kind==actual, '底孔终止变量与当前实体不符')
    # A rear view in 2021 can regenerate a single far-side label on rebuild.
    if '远端' in spot:
        _require(rear and spot.count('远端')==1 and spot.rstrip().endswith('远端'),
                 '远端标记重复、位置错误或与进刀面冲突')
    second = re.fullmatch(
        r'([ \t]*)(?:(?:背面|反面)[ \t]*)?'
        r'(<HOLE-SPOT>[ \t]*<MOD-DIAM>[ \t]*<hw-cbdia>[ \t]*<HOLE-DEPTH>[ \t]*<hw-cbdepth>(?:[ \t]+远端)?[ \t]*)',
        spot, re.I)
    _require(second, '沉孔行的方向、直径或深度变量不符')
    return pilot+newline+second[1]+('背面' if rear else '')+second[2]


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
            if g.get('cb') or g.get('kind') in ('cb','blind_cb'):
                _require(g.get('kind') in ('cb','blind_cb') and (g.get('cb') or 0)>0
                         and isinstance(g.get('reverse'),bool) and (g.get('cb_depth') or 0)>0,
                         '未完成沉孔分层')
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
