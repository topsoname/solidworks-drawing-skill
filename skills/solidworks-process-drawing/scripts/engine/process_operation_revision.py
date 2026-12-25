"""Keep the actual drawing number and its approved revision independent.

The model signature invalidates cached checks. It never assigns a new revision.
"""
import hashlib
import json
import math
import re


def _normalized(value):
    if isinstance(value,dict):
        if not all(isinstance(k,str) for k in value):
            raise ValueError('工序模型证据的字段名应为文字')
        return {k:_normalized(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):
        return [_normalized(v) for v in value]
    if isinstance(value,bool) or value is None or isinstance(value,str):
        return value
    if isinstance(value,(int,float)) and math.isfinite(value):
        return float(value) or 0.
    raise ValueError('模型证据中存在无法复核的值')


def version(number, *, geometry, material, configuration, prior=None):
    """Initialize new drawings at 00 and retain a supplied same-number revision."""
    if not all(isinstance(s,str) and s and s.strip()==s and s.isprintable()
               for s in (number,material,configuration)):
        raise ValueError('缺少实际图号、材料或工序配置')
    if not isinstance(geometry,(tuple,list,dict)) or not geometry:
        raise ValueError('缺少已核对的模型几何')
    data=_normalized([geometry,material,configuration])
    signature=hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,
                            separators=(',',':')).encode('utf8')).hexdigest()
    rev=0
    if prior is not None:
        if not (isinstance(prior,dict) and prior.get('number')==number and
                isinstance(prior.get('revision'),str) and re.fullmatch('[0-9]{2,}',prior['revision']) and
                isinstance(prior.get('signature'),str) and re.fullmatch('[0-9a-f]{64}',prior['signature'])):
            raise ValueError('上一版的图号、版本或模型证据无效')
        rev=int(prior['revision'])
    return dict(number=number,revision=f'{rev:02d}',signature=signature)


def identify(values, expected):
    """Read back independently from each native property source."""
    for key in ('number','revision'):
        if values.get(key)!=expected[key]:
            raise ValueError('图号或版本与已核对的工序模型不一致')
    return True
