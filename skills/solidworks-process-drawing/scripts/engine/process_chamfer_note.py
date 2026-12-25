"""Read a visible general chamfer requirement on the current operation sheet."""
import re
from math import isfinite
from process_chain import require

_HEAD=re.compile(r'技术\s*要求\s*[：:]?')
_LABEL=re.compile(r'未\s*注\s*倒\s*角')
_NOTE=re.compile(r'(?:[0-9]+\s*[.．、]\s*)?未\s*注\s*倒\s*角\s*[Cc]\s*'
                 r'([0-9]+(?:[.][0-9]+)?)\s*[。；;.]?')


def general_note(proof):
    """Recognize only a complete note. Deburring alone specifies no C dimension."""
    found=[]
    for item in proof.get('auxiliary',[]):
        if item.get('kind')!=6 or not isinstance(item.get('text'),str):
            continue
        heading=False
        for line in item['text'].splitlines():
            line=line.strip()
            if _HEAD.fullmatch(line):
                heading=True
                continue
            if not _LABEL.search(line):
                continue
            match=_NOTE.fullmatch(line)
            require(match and not item.get('view') and item.get('visible')==1 and heading,
                    '未注倒角应为本张图上可见且明确的技术要求')
            leg=float(match.group(1))
            require(isfinite(leg) and leg>0,'未注倒角数值无效')
            found.append(dict(leg_mm=leg,name=item.get('name')))
    require(len(found)<=1,'未注倒角技术要求重复或冲突')
    return found[0] if found else None
