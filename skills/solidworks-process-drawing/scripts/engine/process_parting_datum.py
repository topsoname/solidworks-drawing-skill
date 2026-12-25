"""Check where a separated bar end actually is in one signed work frame.

The datum is the finished free face of this setup. Subsequent end facing is
only on the separated side. Values describe effective planes, not commands.
"""
from fractions import Fraction
from process_chain import bounds,fields,identifier,interval_add,interval_sub,pair,require


def _distance(values,positive):
    a,b=bounds(values)
    return (a,b) if positive else (-b,-a)


def _width(band,factor):
    return tuple(t*factor for t in band)


def _inside(measurement,limits):
    return limits[0]<=measurement[0]<=measurement[1]<=limits[1]


def resolve(data):
    """Derive the piece band and the far side of the cut from one occurrence of the kerf."""
    spec=data['axial']
    fields(spec,('basis','toward_bar'),('pass_end','cut','end_facing'))
    sign=spec['toward_bar']
    require(sign in ('-Z','+Z'),'从本次自由端指向余料的轴向应为 +Z 或 -Z')
    checks=[]
    result=dict(basis=identifier(spec['basis']),toward_bar=sign,checkpoints=checks,
                scope='separation',units='mm',released=False)
    def flag(key,text):
        checks.append(dict(kind=key,detail=text))
    if 'pass_end' in spec:
        reach=_distance(spec['pass_end'],sign=='+Z')
        result['pass_reach']=pair(reach)
    saw=bounds(data['kerf'],True) if 'kerf' in data else None
    stated=bounds(data['cut_length'],True) if 'cut_length' in data else None
    cut=far=target=loss=None
    if 'end_facing' in spec:
        after=spec['end_facing']
        fields(after,('length',),('remove',))
        target=bounds(after['length'],True)
        result['after_facing']=pair(target)
        if 'remove' in after:
            loss=bounds(after['remove'])
            require(loss[0]>=0,'后序修端去量不能为负')
            result['required_removal']=pair(loss)
    if 'cut' in spec:
        edge=spec['cut']
        fields(edge,('station','reference'))
        ref=edge['reference']
        share={'piece':0,'centre':Fraction(1,2),'bar':1}
        require(isinstance(ref,str) and ref in share,'切断位置须说明取成件侧、切口中心还是余料侧')
        d=_distance(edge['station'],sign=='+Z')
        result.update(reference=ref,edge_distance=pair(d))
        if d[0]<=0:
            flag('direction','切断位置与本次自由端到余料的方向不符')
        if saw is None and ref!='piece':
            flag('missing_kerf','此刀口基准需要实际切断宽度才能还原成件侧')
        else:
            cut=d if ref=='piece' else interval_sub(d,_width(saw,share[ref]))
            if saw is not None:
                # Do not re-add an independent width to a cut that already
                # varies with this very same width.
                far=interval_add(d,_width(saw,1-share[ref]))
            result['source']='station'
    elif stated is not None:
        cut=stated
        result['source']='stated'
    elif loss is not None:
        cut=interval_add(target,loss)
        result['source']='facing_chain'
    else:
        flag('missing_cut','走刀终点不能确定分离面，应有切下长度、切断位置或修端尺寸链')
    if cut is not None:
        if cut[0]<=0:
            flag('piece_length','切下长度必须在全部极限下为正')
        result['cut_length']=pair(cut)
        if stated is not None:
            result['declared_length']=pair(stated)
            if not _inside(cut,stated):
                flag('declared_length','切断位置还原的单件长度超出指定范围')
        if far is None and saw is not None:
            far=interval_add(cut,saw)
        if far is not None:
            result['far_edge']=pair(far)
        if target is not None:
            amount=loss if result['source']=='facing_chain' else interval_sub(cut,target)
            result['to_remove']=pair(amount)
            if amount[0]<0:
                flag('short_length','切断后可能短于后续控长要求')
            if loss is not None and not _inside(amount,loss):
                flag('end_removal','修端去量超出本序指定的范围')
    result['status']='hold' if checks else 'review_only'
    return result


def pitch(source,face):
    """Facing loss is upstream, from the unfaced end to the common datum."""
    if source is None or 'far_edge' not in source:
        return None
    return interval_add(bounds(source['far_edge'],True),face)
