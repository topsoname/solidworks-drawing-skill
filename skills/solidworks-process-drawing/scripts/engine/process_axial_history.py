"""Resolve an axial chain against the stations that existed when each cut was made."""
from process_chain import bounds, fmt, pair, require, spread, number
from process_groove import control_face


def _station(state, face):
    require(face in state and 'coordinate' in state[face], f'{face} 缺少实际端面位置')
    return number(state[face]['coordinate'])


def _closure(terms, links, actual, planned):
    require(terms and set(terms) <= set(links), '缺少上道工序轴向组成环')
    ranges = {k: links[k]['interval'] for k in terms}
    low, high = spread(terms, ranges)
    require((low, high) == bounds(planned), '工序尺寸链与当时的组成环极限不符')
    measured = sum(coefficient*links[k]['reading'] for k, coefficient in terms.items())
    require(low <= actual == measured <= high, '按各工序读回的组成环复算结果与实际尺寸矛盾')
    return dict(terms=terms, size=fmt(actual), limits=pair((low, high)))


def step(stock, index, proof, prior):
    """Return only the new links and checks. The caller commits them with this stage."""
    old, new = proof['incoming'], proof['outgoing']
    links = dict(prior)
    records, removed, distances = {}, {}, []

    def register(token, basis, start, first, finish, last, reading, interval):
        lo, hi = bounds(interval, True)
        require(token not in links and lo <= reading <= hi, '轴向组成环重复或超限')
        links[token] = dict(interval=(lo, hi), reading=reading)
        records[token] = dict(basis=basis, origin=start, origin_state=first, to=finish,
                              destination_state=last, size=fmt(reading), limits=pair((lo, hi)))

    if index == 0:
        left, right = stock['ends']
        length = _station(old, right)-_station(old, left)
        register('stock', 'length', left, 0, right, 0, length, stock['length'])
    actual = proof['geometry']['actual']
    require(len(actual) == len(proof['changes']), '本序轴向变化记录不完整')
    updated = set()
    for c, observed in zip(proof['changes'], actual):
        face = control_face(c)
        if 'reference' in c:
            ref = c['reference']
            changed = ref in updated
            length = abs(_station(new, face)-_station(new if changed else old, ref))
            require(observed['reference'] == ref and observed['face'] == face
                    and length == number(observed['size']), '本序实测起算面或尺寸不符')
            register(c['term'], 'distance', ref, index+int(changed), face, index+1,
                     length, c['size'])
            updated.add(face)
        if 'far_shoulder' in c:
            near, far = c['shoulder'], c['far_shoulder']
            width = abs(_station(new, far)-_station(new, near))
            require(observed['far_shoulder'] == far and width == number(observed['width']),
                    '槽宽实测与槽壁位置不符')
            register(c['width_term'], 'groove_width', near, index+1, far, index+1,
                     width, c['width'])
            updated.update((near, far))
        if 'stock' in c:
            sign = 1 if new[face]['normal'][0] == '+' else -1
            quantity = sign*(_station(old, face)-_station(new, face))
            require(observed['feature'] == face and quantity == number(observed['stock']),
                    '本序端面去量与模型不符')
            if 'removal' in c:
                register(c['term'], 'removal', face, index, face, index+1, quantity, c['removal'])
                updated.add(face)
            removed[face] = _closure(c['stock_terms'], links, quantity, c['stock'])
    for d in proof['distances']:
        a, b = d['origin'], d['to']
        length = abs(_station(new, b)-_station(new, a))
        distances.append(dict(origin=a, to=b, **_closure(d['terms'], links, length, d['size'])))
    return links, dict(links=records, face_stock=removed, distances=distances)
