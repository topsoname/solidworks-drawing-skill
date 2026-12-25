"""Axial turning and grinding of a coaxial stepped bar or sleeve with square shoulders."""
from collections import Counter
from copy import deepcopy

from process_chain import bounds, difference, fields, fmt, identifier, number, pair, require, spread
from process_fixture import vector
from process_projection import frames
from process_wall_limits import evaluate as wall_limits, stock_offset


class Bar:
    """Keep an exact signed expression for each station, including superseded datums."""

    def __init__(self, stock):
        require(len(stock) == 1, '阶梯轴或轴套需从一根圆料开始')
        name, spec = next(iter(stock.items()))
        fields(spec, ('kind', 'axis', 'xy', 'ends', 'diameter', 'length'), ('bore', 'parting'))
        require(spec['axis'] in ('X', 'Y', 'Z'), '棒料轴向无效')
        self.axis, self.center = spec['axis'], pair(vector(spec['xy'], 2))
        require(isinstance(spec['ends'], list) and len(spec['ends']) == 2,
                '需按模型坐标递增方向给出棒料两端')
        a, b = map(identifier, spec['ends'])
        require(len({identifier(name), a, b}) == 3, '端面、轴段须分别命名')
        self.faces = [a, b]
        self.chamfers = {}
        self.flat = None
        self.journals = [name]
        self.diameters = {name: bounds(spec['diameter'], True)}
        self.ranges = {'stock': bounds(spec['length'], True)}
        self.parting = None
        if 'parting' in spec:
            from process_parting import plan
            self.parting = plan(spec['parting'], spec['length'])
        self.position = {a: Counter(), b: Counter(stock=1)}
        self.offsets = {name: {}}
        self.bore = None
        self.bore_offset = number(0)
        self.stock_axis = None
        if 'bore' in spec:
            hole = spec['bore']
            fields(hole, ('feature', 'diameter'), ('min_wall', 'max_offset', 'coaxial_diameter'))
            self.bore_offset, self.stock_axis = stock_offset(hole)
            self.bore = identifier(hole['feature'])
            require(self.bore not in (name, a, b), '通孔不能与轴段或端面重名')
            self.inside = bounds(hole['diameter'], True)
            self.minimum = number(hole.get('min_wall', 0))
            require(self.minimum >= 0, '最小壁厚不能为负')

    def _difference(self, first, second):
        return difference(self.position[second], self.position[first])

    def dimension(self, first, second):
        require(first in self.faces and second in self.faces and first != second,
                '轴向尺寸须引用两个现存的不同端面或轴肩')
        if self.faces.index(first) > self.faces.index(second):
            first, second = second, first
        terms = self._difference(first, second)
        limits = spread(terms, self.ranges)
        require(limits[0] > 0, f'{first} 与 {second} 可能重合或倒序')
        return dict(ends=[first, second], terms=terms, size=pair(limits))

    def normal(self, face):
        i = self.faces.index(face)
        if i in (0, len(self.journals)):
            return ('+' if i else '-')+self.axis
        left, right = self.journals[i-1:i+1]
        a, b = self.diameters[left], self.diameters[right]
        p, q = self.offsets[left], self.offsets[right]
        shift = sum(abs(p.get(k, 0)-q.get(k, 0)) for k in p.keys() | q.keys())
        require(max(a[0]-b[1], b[0]-a[1]) > 2*shift,
                f'{face} 相邻轴径可能相交或台肩高度不足')
        return ('+' if a[0] > b[1] else '-')+self.axis

    def describe(self):
        state = {f: dict(kind='shoulder' if f in self.faces[1:-1] else 'plane',
                         normal=self.normal(f)) for f in self.faces}
        for i, j in enumerate(self.journals):
            ends = self.faces[i:i+2]
            state[j] = dict(kind='journal', ends=ends, axis=self.axis, xy=self.center,
                            diameter=pair(self.diameters[j]),
                            length=self.dimension(*ends)['size'])
        from process_chamfer import decorate
        edge_loss = decorate(self, state)
        if self.bore:
            ends = [self.faces[0], self.faces[-1]]
            walls, transfers = {}, {}
            for key in self.journals:
                # OD and ID cuts may shift in opposite directions relative to the stock axis.
                offset = sum(self.offsets[key].values(), self.bore_offset)
                flat_distance = None
                if self.flat and self.flat[1]['source'] == key:
                    flat_distance = number(self.flat[1]['axis_distance'][0])
                wall, transfers[key] = wall_limits(self.diameters[key], self.inside, offset,
                                                    edge_loss.get(key, 0), self.minimum,
                                                    flat_distance)
                require(wall > 0 and wall >= self.minimum, f'{key} 通孔剩余壁厚不足 {fmt(wall)} mm')
                walls[key] = dict(max_offset=fmt(offset), minimum=fmt(wall))
            state[self.bore] = dict(kind='through_bore', ends=ends, axis=self.axis, xy=self.center,
                                    diameter=pair(self.inside), length=self.dimension(*ends)['size'],
                                    min_wall=fmt(self.minimum), walls=walls,
                                    wall_transfer=transfers)
            if self.stock_axis is not None:
                state[self.bore]['stock_axis'] = dict(self.stock_axis)
        if self.flat:
            name, plane = self.flat
            state[name] = deepcopy(plane)
            wall = state[plane['source']]
            wall['end_flat'] = dict(feature=name, end=plane['end'], length=plane['length'])
        return state

    def _write_station(self, face, step, term):
        ref = identifier(step['from'])
        require(ref in self.faces and ref != face, '轴向起算面无效')
        sign = 1 if self.faces.index(face) > self.faces.index(ref) else -1
        self.ranges[term] = bounds(step['size'], True)
        self.position[face] = self.position[ref].copy()
        self.position[face][term] = sign
        return dict(reference=ref, size=pair(self.ranges[term]), term=term)

    def face(self, name, step, term):
        require(name in self.faces, '未找到车削或磨削的平面')
        require(not any(c['end'] == name for c in self.chamfers.values()),
                '切除已有倒角所在端面需另核剩余轮廓')
        prior = self.position[name].copy()
        sign = 1 if self.normal(name)[0] == '+' else -1
        if 'removal' in step:
            # The former surface is gone. Keep its shared links in the new
            # station without using it as a dimension on the finished model.
            fields(step, ('method', 'feature', 'removal'), ('allowance',))
            self.ranges[term] = bounds(step['removal'], True)
            self.position[name][term] = -sign
            info = dict(term=term, removal=pair(self.ranges[term]))
        else:
            fields(step, ('method', 'feature', 'from', 'size'), ('allowance',))
            info = self._write_station(name, step, term)
        terms = difference(prior, self.position[name], sign)
        stock = spread(terms, self.ranges)
        require(stock[0] > 0, f'{name} 不能保证有端面余量，范围 {pair(stock)} mm')
        if 'allowance' in step:
            low, high = bounds(step['allowance'])
            require(0 <= low <= stock[0] and stock[1] <= high, '端面余量超限')
        return dict(info, stock=pair(stock), stock_terms=terms)

    def radial(self, name, step, term):
        from process_route import _allowance
        common = ('method', 'feature', 'diameter', 'max_offset')
        change = {}
        if step['method'] == 'turn_step':
            fields(step, (*common, 'source', 'end', 'shoulder', 'from', 'size'), ('allowance',))
            source, end, face = (identifier(step[k]) for k in ('source', 'end', 'shoulder'))
            require(source in self.journals, '需指定待分段的已有外圆')
            require(name != face and not {name, face}.intersection(self.journals+self.faces+[self.bore]),
                    '新轴段与轴肩应分别命名且不能重名')
            i = self.journals.index(source)
            require(end in self.faces[i:i+2], '待车削一端不属于指定轴段')
            self.journals.insert(i+int(end == self.faces[i+1]), name)
            self.faces.insert(i+1, face)
            self.offsets[name] = dict(self.offsets[source])
            change.update(source=source, shoulder=face, end=end)
            change.update(self._write_station(face, step, term))
        else:
            fields(step, common, ('allowance',))
            require(name in self.journals, '没有对应的已加工轴段')
            require(not any(c['source'] == name for c in self.chamfers.values()),
                    '已有倒角的轴段改径需另核剩余轮廓')
            source = name
        change['input_diameter'] = pair(self.diameters[source])
        change.update(_allowance(change['input_diameter'], step['diameter'], step, False))
        self.diameters[name] = bounds(step['diameter'], True)
        self.offsets[name][term] = number(step['max_offset'])
        return change

    def internal(self, name, step, term):
        """A full length hole in the stock frame. The route supplies tool direction."""
        from process_route import _allowance
        common = ('method', 'feature', 'diameter', 'entry', 'max_offset')
        face = identifier(step.get('entry'))
        require(face in (self.faces[0], self.faces[-1]), '通孔进刀需指定真实端面')
        offset = number(step.get('max_offset'))
        require(offset >= 0, '最大径向偏移应非负')
        change = dict(entry=face, direction=self.normal(face), max_offset=fmt(offset))
        if step['method'] == 'drill':
            fields(step, (*common, 'end'), ('min_wall',))
            require(step['end'] == 'through', '轴类首钻限完整贯通孔')
            require(self.bore is None and name not in self.faces+self.journals, '已有通孔或要素重名')
            self.bore = name
            self.minimum = number(step.get('min_wall', 0))
            require(self.minimum >= 0, '最小壁厚不能为负')
        else:
            fields(step, common, ('allowance',))
            require(name == self.bore, '本工步需要已有同名通孔')
            change['input_diameter'] = pair(self.inside)
            change.update(_allowance(change['input_diameter'], step['diameter'], step, True))
        self.inside = bounds(step['diameter'], True)
        self.bore_offset += offset
        return change

    def distances(self, items):
        require(isinstance(items, list), '轴向校核项需为数组')
        records = []
        for item in items:
            fields(item, ('from', 'to'), ('target', 'statistics'))
            a, b = identifier(item['from']), identifier(item['to'])
            result = dict(self.dimension(a, b), origin=a, to=b)
            if 'target' in item:
                x, y = bounds(item['target'], True)
                lo, hi = bounds(result['size'])
                require(x <= lo and hi <= y, f'{a} 与 {b} 间距范围 {pair((lo, hi))} mm 超限')
                result['target'] = pair((x, y))
            if 'statistics' in item:
                from process_statistics import estimate
                result['statistics'] = estimate(result['terms'], item['statistics'], target=item.get('target'))
            records.append(result)
        return records

    def operation(self, op, ordinal):
        from process_route import _references
        fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps'),
               ('distances', 'setup_view', 'shaft_view', 'highlight', 'grip', 'surface_texture'))
        require(not self.flat, '铣扁后外圆不再完整，后续工序需另核接触与残余轮廓')
        before = self.describe()
        locate = _references(op['locate'], before, '装夹定位')
        clamp = _references(op['clamp'], before, '夹紧接触')
        require(isinstance(op['steps'], list) and op['steps'], '工序没有工步')
        controls, changes, fixture, display = {}, [], {}, {}
        snapshots = []
        divided = set()
        recut = False
        if 'grip' in op:
            from process_grip import begin, advance
            fixture['grip'] = begin(op['grip'], clamp, before)
        if 'setup_view' in op:
            require(isinstance(op['setup_view'], dict), '需指定装夹方向')
            frames(op['setup_view'])
            fixture['setup_view'] = deepcopy(op['setup_view'])
        for index, step in enumerate(op['steps'], 1):
            try:
                require(isinstance(step, dict), '工步需要对象')
                method, name = identifier(step.get('method')), identifier(step.get('feature'))
                term = f'{ordinal}.{index}'
                normals = {k: self.normal(k) for k in self.faces}
                if method in ('face', 'grind_face'):
                    require(all(c.get('reference') != name for c in changes),
                            f'{name} 已作本序轴向起点，后续再加工该面需分开核实')
                    change = self.face(name, step, term)
                elif method == 'mill_flat':
                    from process_end_flat import cut
                    require(len(op['steps']) == 1, '轴端铣扁需单独分序')
                    change = cut(self, name, step, before, locate+clamp, fixture.get('grip'))
                elif method == 'chamfer_od':
                    from process_chamfer import cut
                    change = cut(self, name, step)
                elif method == 'turn_groove':
                    from process_groove import cut
                    change = cut(self, name, step, term)
                    divided.update((change['source'], change['land']))
                elif method in ('drill', 'enlarge', 'bore', 'ream', 'grind_id'):
                    change = self.internal(name, step, term)
                else:
                    require(method in ('turn_step', 'turn', 'grind_od'), '未支持的阶梯轴工步')
                    if name in divided:
                        recut = True
                    change = self.radial(name, step, term)
                state = self.describe()
                require(all(normals[k] == self.normal(k) for k in normals), '原轴肩方向发生逆转')
                targets = [name]
                targets.extend(change[k] for k in ('shoulder', 'far_shoulder') if k in change)
                for target in targets:
                    require(target not in locate+clamp, f'{target} 与本次装夹面重叠')
                    require(target not in controls or target == self.bore,
                            f'{target} 同一工序重复加工需另核分步状态')
                    controls.setdefault(target, []).append(method)
                snapshots.append(state)
                if 'grip' in fixture:
                    advance(fixture['grip'], state, index, targets)
                changes.append(dict(method=method, feature=name, result=state[name], **change))
            except ValueError as exc:
                raise ValueError(f'工步 {index} · {exc}') from exc
        inspect_from = _references(op['inspect_from'], state, '检验起点')
        if 'shaft_view' in op:
            end = identifier(op['shaft_view'])
            require(end in (self.faces[0], self.faces[-1]), '轴端观察方向需指定真实端面')
            display['shaft_view'] = end
        if self.flat:
            target = self.flat[1]['end']
            require(display.get('shaft_view', target) == target, '铣扁端视须从加工端观察')
            require('highlight' not in op, '铣扁后轮廓不再是整圆，不可按车削轮廓着色')
        if self.bore in controls:
            cuts = [c for c in changes if c['feature'] == self.bore]
            require(display.get('shaft_view', cuts[-1]['entry']) == cuts[-1]['entry'],
                    '轴端观察方向须能正视最后一次孔加工的进刀端')
            if len(cuts) > 1:
                display['intermediate_states'] = snapshots[:-1]
        if recut:
            # Once a split land is re-turned, the last scan no longer proves
            # the diameter that originally survived on both sides of the groove.
            display['intermediate_states'] = snapshots[:-1]
        if 'highlight' in op:
            require(op['highlight'] == 'red_thick' and 'shaft_view' in display,
                    '阶梯轴突出加工边需指定轴端及 red_thick')
            display['highlight'] = op['highlight']
        profile = 'end_flat' if self.flat else 'bar'
        return dict(id=op['id'], profile=profile, locate=locate, clamp=clamp, inspect_from=inspect_from,
                    incoming=before, outgoing=state, control=controls, changes=changes, fixture=fixture,
                    context_only=[k for k in state if k not in controls],
                    distances=self.distances(op.get('distances', [])), **display)
