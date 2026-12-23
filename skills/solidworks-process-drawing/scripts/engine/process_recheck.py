"""Distinguish a process window from evidence about one indirectly measured dimension."""
from process_chain import bounds, fields, fmt, identifier, inverse, links, pair, require, spread


def _overlap(window, current):
    if window is None:
        return None
    lo, hi = max(window[0], current[0]), min(window[1], current[1])
    return pair((lo, hi)) if lo <= hi else None


def _window(name, coeffs, limits, target):
    others = {k: value for k, value in coeffs.items() if k != name}
    return inverse(coeffs[name], spread(others, limits), target)


def _finding(actual, target):
    if target[0] <= actual[0] and actual[1] <= target[1]:
        return 'within_target'
    if actual[1] < target[0] or actual[0] > target[1]:
        return 'outside_target'
    return 'remeasure'


def recheck(data):
    """All intervals are closed. Never widen a batch tolerance from one set of readings."""
    if isinstance(data, dict) and data.get('method') == 'stage_features':
        from process_stage_features import stage_features
        return stage_features(data)
    if isinstance(data, dict) and data.get('method') == 'pitch_coordinates':
        from process_pitch_coordinates import pitch_coordinates
        return pitch_coordinates(data)
    if isinstance(data, dict) and data.get('method') == 'taper_transition':
        from process_taper_transition import taper_transition
        return taper_transition(data)
    if isinstance(data, dict) and data.get('method') == 'observed_setting':
        from process_observed_setting import observed_setting
        return observed_setting(data)
    if isinstance(data, dict) and data.get('method') == 'pin_land':
        from process_pin_land import pin_land
        return pin_land(data)
    if isinstance(data, dict) and data.get('method') == 'tolerance_center':
        from process_tolerance_center import tolerance_center
        return tolerance_center(data)
    if isinstance(data, dict) and data.get('method') == 'screw_seat':
        from process_screw_seat import screw_seat
        return screw_seat(data)
    if isinstance(data, dict) and data.get('method') == 'bore_passes':
        from process_bar_passes import bore_passes
        return bore_passes(data)
    if isinstance(data, dict) and data.get('method') == 'bar_passes':
        from process_bar_passes import bar_passes
        return bar_passes(data)
    if isinstance(data, dict) and data.get('method') == 'bar_dimensions':
        from process_bar_dimensions import bar_dimensions
        return bar_dimensions(data)
    if isinstance(data, dict) and data.get('method') == 'wall_pass':
        from process_wall_pass import wall_pass
        return wall_pass(data)
    if isinstance(data, dict) and data.get('method') == 'setup_window':
        from process_setup_window import setup_window
        return setup_window(data)
    if isinstance(data, dict) and data.get('method') == 'card_stage':
        from process_card_stage import card_stage
        return card_stage(data)
    if isinstance(data, dict) and data.get('method') == 'offset_section':
        from process_offset_section import offset_section
        return offset_section(data)
    if isinstance(data, dict) and data.get('method') == 'cylinder':
        from process_cylinder import cylinder
        return cylinder(data, _finding)
    if isinstance(data, dict) and data.get('method') == 'dovetail':
        from process_dovetail import dovetail
        return dovetail(data, _finding)
    if isinstance(data, dict) and data.get('method') == 'hole_spacing':
        from process_hole_spacing import spacing
        return spacing(data, _finding)
    fields(data, ('terms', 'ranges', 'target', 'indirect', 'readings'))
    coeffs, design = links(data)
    probe = identifier(data['indirect'])
    require(coeffs.get(probe), '间接量须是合并后系数非零的组成环')
    require(set(design) == set(coeffs)-{probe}, '除间接量外，各组成环需逐项给定原范围')
    target = bounds(data['target'])
    observed = data['readings']
    require(isinstance(observed, dict) and probe in observed, '需提供本件的间接测量范围')
    require(set(observed) <= set(coeffs), '复测量未与同一尺寸链逐项对应')
    readings = {k: bounds(v) for k, v in observed.items()}
    guaranteed, possible = _window(probe, coeffs, design, target)
    # Retain complete observations, even when they conflict with a planned range.
    # Clipping to a nominal interval could manufacture a false acceptance.
    conflicts = [k for k, (a, b) in readings.items()
                 if k != probe and not design[k][0] <= a <= b <= design[k][1]]
    current = {**design, **readings}
    actual = spread(coeffs, current)
    finding = _finding(actual, target)
    checks = {}
    if finding == 'remeasure':
        for key, (low, high) in current.items():
            if not coeffs[key] or low == high:
                continue
            all_pass, some_pass = _window(key, coeffs, current, target)
            checks[key] = dict(guaranteed=_overlap(all_pass, current[key]),
                               possible=_overlap(some_pass, current[key]))
    return dict(status='review_only' if finding == 'within_target' and not conflicts else 'hold',
                released=False, finding=finding, target=pair(target), closed=pair(actual),
                coefficients={k: fmt(v) for k, v in coeffs.items()}, indirect=probe,
                batch=dict(guaranteed=pair(guaranteed) if guaranteed is not None else None,
                           possible=pair(possible)),
                readings={k: pair(v) for k, v in readings.items()}, conflicts=conflicts,
                assumed={k: pair(v) for k, v in design.items() if k not in readings and coeffs[k]},
                further_checks=checks)
