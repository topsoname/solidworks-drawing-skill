"""Link downstream diameter cards to the straight walls actually controlled by a rough drawing.

Use same-side coaxial overlaps and measured nearest-face pairs. A straight rough OD over a
deferred cone or groove must not pick up a coincident neighbouring journal or groove floor.
"""
from process_chain import fields, fmt, identifier, number, require
from process_diameter_schedule import diameter_schedule
from process_printed_chain import m_deviation


def _near(a, b):
    return abs(number(a)-number(b)) < number('.00001')


def wall_regions(rows, zones, pairs, deferred, route):
    """One entry per positive overlap. Retain isolated pieces of a shared dimension."""
    recesses = {g['product_face']: g for g in route.get('recesses', [])
                if g.get('role') in ('annular_groove', 'stepped_recess')}
    result = []
    for row in rows:
        face = row['face']
        pair = pairs.get(face, {})
        for z in zones[row['name']]:
            if z['face'] != face:
                continue
            target = z['target']
            a, b = z['diameters_mm']
            if face in deferred:
                role = 'deferred_taper'
            elif z['kind'] != 4002:
                role = 'transition'
            elif target in recesses:
                role = recesses[target]['role']
            elif target in pair.get('targets', ()) and _near(a, b) and _near(a, pair['finished_mm']):
                role = 'wall'
            else:
                role = 'other_overlap'
            item = dict(face=face, target=target, surface=row['side'], role=role,
                        rough_mm=row['printed_mm'], finished_mm=z['diameters_mm'],
                        interval_mm=z['interval_mm'])
            if 'view' in row:
                item.update(view=row['view'], name=row['name'])
            result.append(item)
    return sorted(result, key=lambda w: (w['face'], w['interval_mm'], w['target']))


def _across_groove(left, right, route):
    """Only bridge *selection* at the two measured lips of a filled, equal-OD groove."""
    if left['face'] != right['face'] or left['surface'] != 'outer':
        return False
    a, b = left['interval_mm'][1], right['interval_mm'][0]
    return any(g.get('role') == 'annular_groove' and g['same_diameter']
               and _near(a, g['lip_mm'][0]) and _near(b, g['lip_mm'][1])
               and _near(g['restore_diameter_mm'], left['finished_mm'][0])
               and _near(g['restore_diameter_mm'], right['finished_mm'][0])
               for g in route.get('recesses', []))


def _select(card, regions, route):
    surface = card['surface']
    require(surface in ('outer', 'inner'), '工序卡须说明内孔或外圆')
    diameter = card['stages'][-1]['nominal_mm']
    require(number(diameter) > 0, '末道直径必须为正')
    if 'rough_diameter_mm' in card:
        require(number(card['rough_diameter_mm']) > 0, '粗车直径必须为正')
    station = number(card['station_mm']) if 'station_mm' in card else None
    candidates, context = [], []
    for item in regions:
        if item['surface'] != surface:
            continue
        if 'rough_diameter_mm' in card and not _near(item['rough_mm'], card['rough_diameter_mm']):
            continue
        a, b = map(number, item['interval_mm'])
        matches = all(_near(d, diameter) for d in item['finished_mm'])
        if any(_near(d, diameter) for d in item['finished_mm']) or (station is not None and a <= station <= b):
            context.append(item)
        if item['role'] == 'wall' and matches and (station is None or a < station < b):
            candidates.append(item)
    if not candidates:
        at = context if station is None else [
            w for w in context if number(w['interval_mm'][0]) <= station <= number(w['interval_mm'][1])]
        evidence = at or context
        data = dict(kind='unmatched_card', candidates=evidence)
        if len({w['face'] for w in evidence}) == 1:
            data.update({k: evidence[0][k] for k in ('name', 'view', 'face') if k in evidence[0]})
        if station is not None and not at:
            data['reason'] = 'outside_straight_walls'
        elif station is not None and any(station in map(number, w['interval_mm']) for w in at):
            data['reason'] = 'station_on_boundary'
        elif len({w['role'] for w in evidence}) == 1 and evidence[0]['role'] != 'wall':
            data['reason'] = evidence[0]['role']
        else:
            data['reason'] = 'diameter_or_location'
        return [], data
    if not all(_across_groove(a, b, route) for a, b in zip(candidates, candidates[1:])):
        return [], dict(kind='ambiguous_card', candidates=candidates)
    return candidates, None


def _check(card, walls):
    nominal = walls[0]['rough_mm']
    tol = m_deviation(nominal, 'linear')
    first = dict(name='@rough', nominal_mm=nominal, deviations_mm=['-'+tol, tol])
    return diameter_schedule(dict(kind='diameter_schedule', units='mm', input_mode='diameters',
                                  basis=card['basis'], surface=card['surface'],
                                  stages=[first, *card['stages']]))


def check_cards(cards, regions, route, gap, basis):
    """The measured rough state comes from the drawing. No default final tolerance or setup."""
    require(isinstance(cards, list) and cards, '工序卡须为非空列表')
    reports, points, covered = [], [], {}
    for i, card in enumerate(cards):
        fields(card, ('basis', 'surface', 'stages'),
               ('station_mm', 'rough_diameter_mm', 'finished_digest', 'finished_config'))
        identifier(card['basis'])
        steps = card['stages']
        require(isinstance(steps, list) and steps and all(isinstance(s, dict) for s in steps)
                and 'nominal_mm' in steps[-1], '按加工顺序给出粗车后的各道直径，末行对应成品面')
        label = dict(index=i, basis=card['basis'], surface=card['surface'],
                     nominal_mm=fmt(number(steps[-1]['nominal_mm'])))
        if 'station_mm' in card:
            label['station_mm'] = fmt(number(card['station_mm']))
        changed = [k for k in ('finished_config', 'finished_digest') if k in card and card[k] != gap[k]]
        if changed:
            points.append(dict(label, kind='card_product', fields=changed))
            continue
        walls, problem = _select(card, regions, route)
        if problem:
            points.append(dict(label, **problem))
            continue
        ref = {k: walls[0][k] for k in ('name', 'view', 'face') if k in walls[0]}
        label.update(ref, walls=walls)
        ids = [(w['face'], w['target']) for w in walls]
        other = sorted({covered[k] for k in ids if k in covered})
        if other:
            points.append(dict(label, kind='duplicate_card', previous=other))
            continue
        check = _check(card, walls)
        covered.update((k, i) for k in ids)
        reports.append(dict(label, schedule=check))
        if check['issues']:
            point = dict(label, kind='diameter_schedule', issues=check['issues'])
            if 'adjacent_matches' in check:
                point['adjacent_matches'] = check['adjacent_matches']
            comparisons = []
            for stage in check['stages']:
                detail = {k: stage[k] for k in ('conflicting_limits', 'diameter_from_reported_radius_mm',
                                                'card_arithmetic') if k in stage}
                candidate = stage.get('removal_comparison', {}).get('possible_convention')
                if candidate:
                    detail['possible_convention'] = candidate
                if 'conflicting_limits' in detail or 'card_arithmetic' in detail or candidate:
                    comparisons.append(dict(stage=stage['name'], **detail))
            if comparisons:
                point['comparisons'] = comparisons
            points.append(point)
    return dict(complete=not points, reports=reports, checkpoints=points, rough_basis=basis,
                finished_digest=gap['finished_digest'], finished_config=gap['finished_config'],
                scope='selected_straight_walls_parallel_axes', released=False, approved=False)


def before_drawing(cards, profile, report, gap, deferred, route, basis):
    """Run the same selection and limit checks before creating the first annotation."""
    from process_rough_limits import _correspondence, _wall_zones
    pairs, stage = _correspondence(profile, report, gap)
    rows, reserved = [], set()
    for land in profile['segments']:
        if 'diameter' not in land:
            continue
        face, side = land['wall_face'], land['side']
        d = land['diameter']
        if (side, tuple(land['ends']), d) in deferred:
            reserved.add(face)
        rows.append(dict(name=str(face), side=side, face=face, diameter=d,
                         straight=land['straight'], printed_mm=fmt(number(d))))
    _, zones = _wall_zones(rows, stage, gap['observed'], profile['axis'])
    regions = wall_regions(rows, zones, pairs, reserved, route)
    return check_cards(cards, regions, route, gap, basis)
