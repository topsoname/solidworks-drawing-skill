"""Run the public API in a fresh interpreter to avoid sharing design modules or settings."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT/'skills'/'solidworks-process-drawing'


class EntryPointTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.design = self.work/'design'
        self.design.mkdir()
        self.sentinel = self.design/'settings.json'
        self.sentinel.write_text('intentionally invalid design file', encoding='utf8')
        self.home = self.work/'process'

    def run_cli(self, *args, home=None):
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT/'process.py'), *args],
                                text=True, capture_output=True, encoding='utf8', cwd=self.work,
                                env=dict(os.environ, SW_DRAWING_HOME=str(self.design),
                                         SW_PROCESS_HOME=str(home or self.home)), timeout=25)
        self.assertEqual(self.sentinel.read_text('utf8'), 'intentionally invalid design file')
        self.assertNotIn('Traceback', result.stderr)
        return result

    def test_rough_layout_independent_cli(self):
        file=self.work/'layout.json'
        picture=dict(features=['L','OD'],kind='main',box=[24,83,217,156])
        option=dict(paper='A4',frame=[7,67,281,179],readable=True,views=[picture])
        data=dict(units='mm',stage=dict(drawing_kind='rough',reference_order=['main'],finished_views=2),
                  required_features=['L','OD'],paper_options=[dict(option,isometric=[229,88,271,138]),option],
                  overall=dict(extents=dict(length=107,diameter=48),measurements=dict(L=107,OD=48),
                               bindings=dict(length='L',diameter='OD')))
        def run():
            file.write_text(json.dumps(data),encoding='utf8')
            return self.run_cli('rough-layout',file)
        out=run()
        self.assertEqual(out.returncode,0,out.stderr)
        result=json.loads(out.stdout)
        self.assertFalse(result['released'] or result['approved'])
        self.assertEqual(result['selected'],1)
        self.assertEqual(result['view_review']['count'],1)
        for scope in ('drilling','fixture','plate_blanking'):
            data['stage']['drawing_kind']=scope
            self.assertEqual(run().returncode,2)
        data['stage']['drawing_kind']='rough'
        picture['features']=['L']
        self.assertEqual(run().returncode,2)
        self.assertFalse(self.home.exists())

    def test_allowance_status_and_input_scope(self):
        file = self.work/'plan.json'
        data = dict(kind='turning', units='mm', max_offset_mm=0, left_mm=[1, 1],
                    rough=dict(outer=[[15, 24, 24]]), finish=dict(outer=[[13, 22, 22]]))
        for value, code in [(0, 0), (1.2, 3)]:
            data['max_offset_mm'] = value
            file.write_text(json.dumps(data), encoding='utf8')
            out = self.run_cli('allowance', file)
            self.assertEqual(out.returncode, code, out.stderr)
            review = json.loads(out.stdout)
            self.assertFalse(review['released'] or review['approved'])
            self.assertEqual(bool(review['issues']), code == 3)
        self.assertEqual(self.run_cli('allowance', file, '--source', file).returncode, 2)
        self.assertFalse(self.home.exists())

    def test_radial_diameter_plan_is_review_only(self):
        path = self.work/'radial.json'
        p = dict(kind='radial', units='mm', surface='inner', diameter_step_mm=.1,
                 stages=[dict(name='before', diameter_tolerance_mm=.15),
                         dict(name='after', ideal_diameter_mm=[24.01, 24.05],
                              max_offset_mm=.03, stock_mm=[.35, .6])])
        for limits, code in [([.35, .6], 0), ([.35, .4], 3), ([.4, .35], 2)]:
            p['stages'][1]['stock_mm'] = limits
            path.write_text(json.dumps(p), encoding='utf8')
            result = self.run_cli('allowance', path)
            self.assertEqual(result.returncode, code, result.stderr)
            if code != 2:
                data = json.loads(result.stdout)
                self.assertFalse(data['released'] or data['approved'] or data['applied'])
                self.assertEqual('proposals' in data, code == 0)
                if code == 0:
                    self.assertEqual(data['proposals'][0]['suggested_diameter_mm'], ['23.1', '23.25'])
        self.assertFalse(self.home.exists())

    def test_review_stock_bore_bounds_are_diametral_or_radial(self):
        path = self.work/'tube.json'
        pilot = dict(feature='p', diameter=[8, 8], min_wall=1.985)
        stock = dict(s=dict(kind='bar', axis='Z', xy=[0, 0], ends=['L', 'R'],
                            diameter=[20, 20], length=[48, 48], bore=pilot))
        step = dict(method='turn_step', feature='j', source='s', shoulder='K', end='R',
                    diameter=[12, 12], size=[20, 20], max_offset=.01, **{'from': 'R'})
        op = dict(id='T', locate=['L'], clamp=['s'], inspect_from=['R'], steps=[step])
        plan = dict(units='mm', stock=stock, operations=[op])
        for args, code in [({'coaxial_diameter': .01}, 0), ({'max_offset': .01}, 3),
                           ({'max_offset': 0, 'coaxial_diameter': .01}, 2)]:
            stock['s']['bore'] = dict(pilot, **args)
            path.write_text(json.dumps(plan), encoding='utf8')
            result = self.run_cli('review', path)
            self.assertEqual(result.returncode, code, result.stderr)
            if code == 0:
                bore = json.loads(result.stdout)['operations'][0]['outgoing']['p']
                self.assertEqual(bore['wall_transfer']['j']['least_wall'], '1.985')
                self.assertEqual(bore['stock_axis']['max_offset'], '0.005')
            if code == 3:
                self.assertIn('1.98', json.loads(result.stdout)['reason'])
        self.assertFalse(self.home.exists())

    def test_rough_rejects_wrong_input_types_before_dispatch(self):
        bad = self.work/'model.pdf'
        bad.touch()
        model = self.work/'model.SLDPRT'
        model.touch()
        for args, hint in [(('rough', bad), 'SLDPRT'), (('rough', model, '--finished', bad), 'SLDDRW')]:
            out = self.run_cli(*args)
            self.assertEqual(out.returncode, 2, out.stderr)
            self.assertIn(hint, out.stderr)
        self.assertFalse(self.home.exists())

    def test_design_file_or_design_action_never_draws(self):
        for args in [('part.SLDPRT',), ('draw', 'part.SLDPRT'), ('loop',), ('reproduce',)]:
            self.assertEqual(self.run_cli(*args).returncode, 2)
        self.assertFalse(self.home.exists())

    def test_scoped_root_does_not_read_design(self):
        out = self.run_cli('rules')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)['available'], [])
        for folder in [self.design, self.design/'nested', self.work]:
            bad = self.run_cli('rules', home=folder)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn('隔离', bad.stderr)

    def test_profile_checks_one_report_and_only_uses_explicit_levels(self):
        from .test_process_blank import part
        path = self.work/'profile.json'
        path.write_text(json.dumps(part(2)), 'utf8')
        args = ('project', str(path), '--front=+Z', '--up=+Y')
        result = self.run_cli(*args, '--profile', '--level-direction', 'vertical')
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['round_openings'][0]['center_mm'], [18, 6])
        self.assertEqual(data['level_direction'], 'vertical')
        self.assertFalse(data['released'])
        for bad in (('--profile', '--bores'), ('--profile', '--same-frame'), ('--profile', '--bodies'),
                    ('--profile', '--six-views'), ('--level-direction', 'vertical')):
            self.assertEqual(self.run_cli(*args, *bad).returncode, 2)
        self.assertFalse(self.home.exists())

    def test_flange_sections_compare_pair_without_starting_cad(self):
        from .test_process_flange_projection import models
        p, q = self.work/'blank.json', self.work/'flange.json'
        for path, report in zip((p, q), models()):
            path.write_text(json.dumps(report), 'utf8')
        args = ('project', str(p), str(q), '--flange', '--up=+Y', '--front=-Z')
        answer = self.run_cli(*args, '--same-frame')
        self.assertEqual(answer.returncode, 0, answer.stderr)
        row, = json.loads(answer.stdout)['stations']
        self.assertEqual(row['cut_length_mm'], 16)
        self.assertEqual([w['state'] for w in row['layers']], ['full', 'air', 'open'])
        self.assertEqual(self.run_cli(*args).returncode, 2)
        for bad in (('--bores',), ('--profile',), ('--native', str(p)), ('--front=-X',)):
            self.assertEqual(self.run_cli(*args, '--same-frame', *bad).returncode, 2)
        self.assertFalse(self.home.exists())

    def test_keyseat_section_rejects_axial_view_and_mismatched_model(self):
        from .test_process_keyseat_section import hub
        path = self.work/'hub.json'
        path.write_text(json.dumps(hub()), 'utf8')
        args = ('project', str(path), '--keyseat-section', '--up=+Y', '--front=+X')
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['section'], 'keyseat')
        self.assertEqual(data['across_bore_mm'], 12)
        self.assertEqual(data['junction_projection_mm'], 4)
        self.assertFalse(data['released'])
        part = self.work/'wrong.SLDPRT'
        part.write_bytes(b'different')
        for switches in (('--channel-section',), ('--half-section', 'right'),
                         ('--same-frame',), ('--six-views',), ('--native', str(part))):
            self.assertEqual(self.run_cli(*args, *switches).returncode, 2)
        self.assertEqual(self.run_cli(*args[:-1], '--front=+Z').returncode, 2)
        self.assertEqual(part.read_bytes(), b'different')
        self.assertFalse(self.home.exists())

    def test_channel_requires_a_single_scan_and_the_matching_part(self):
        from .test_process_channel import sample
        path = self.work/'channel.json'
        path.write_text(json.dumps(sample()), 'utf8')
        args = ('project', str(path), '--channel-section', '--up=+Z', '--front=-Y')
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['section'], 'channel')
        self.assertEqual(data['rear_chord_mm'], 6)
        self.assertEqual(len(data['rear_visible']), 9)
        self.assertNotIn('native', data)
        self.assertFalse(data['released'])
        part = self.work/'different.SLDPRT'
        part.write_bytes(b'wrong file')
        for switches in (('--half-section', 'right'), ('--profile',), ('--bodies',),
                         ('--bores',), ('--same-frame',), ('--six-views',),
                         ('--native', str(part)), (str(path),)):
            self.assertEqual(self.run_cli(*args, *switches).returncode, 2)
        self.assertEqual(self.run_cli(*args[:-1], '--front=-X').returncode, 2)
        self.assertEqual(part.read_bytes(), b'wrong file')
        self.assertFalse(self.home.exists())

    def test_half_section_requires_a_longitudinal_view_and_a_matching_model(self):
        from .test_process_half_section import fixture
        path = self.work/'turned.json'
        path.write_text(json.dumps(fixture('round')), 'utf8')
        args = ('project', str(path), '--front=-Y', '--up=+Z', '--half-section', 'right')
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['divider']['line_style'], 'thin_chain')
        self.assertEqual(data['section_boundary'][4]['kind'], 'quarter_arc')
        self.assertFalse(data['released'])
        self.assertNotIn('native', data)
        part = self.work/'different.SLDPRT'
        part.write_bytes(b'wrong file')
        for switches in (('--same-frame',), ('--bodies',), ('--bores',),
                         ('--native', str(part)), ('--native', str(part), '--six-views')):
            self.assertEqual(self.run_cli(*args, *switches).returncode, 2)
        self.assertEqual(self.run_cli(*args[:-1], 'bottom').returncode, 2)
        self.assertFalse(self.home.exists())

    def test_look_ahead_at_the_next_tap_never_turns_the_drilling_into_a_tap(self):
        from .test_process_tap_pilot import next_tap, blank_with_hole, plan, plate
        files = []
        for i, data in enumerate([next_tap(plan()), plate(), blank_with_hole()]):
            f = self.work/f'pilot-{i}.json'
            f.write_text(json.dumps(data), 'utf8')
            files.append(str(f))
        args = [files[0], 'A', *files[1:]]
        result = self.run_cli('stage', *args, '--same-frame', '--for-tap', 'thread')
        self.assertEqual(result.returncode, 0, result.stderr)
        proof = json.loads(result.stdout)
        self.assertEqual(proof['tap_pilots']['holes']['h']['diameter_mm'], '9.74')
        self.assertEqual(proof['control'], {'h': ['drill']})
        self.assertFalse(proof['released'])
        result = self.run_cli('views', *args, 'absent.SLDPRT', '--same-frame', '--for-tap', 'missing')
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)['status'], 'hold')
        self.assertFalse(self.home.exists())

    def test_two_body_review_requires_its_own_mode_and_two_solids(self):
        from .test_process_body_pair import fixture
        path = self.work/'pair.json'
        args = ('project', str(path), '--front=-Y', '--up=+Z')
        scan = fixture()
        for count in (1, 3, True, 2):
            path.write_text(json.dumps(dict(scan, solid_count=count)), 'utf8')
            result = self.run_cli(*args, '--bodies')
            self.assertEqual(result.returncode, 0 if count == 2 else 2, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['body_pairs'][0]['kind'], 'line')
        self.assertFalse(data['released'])
        for switches in ((), ('--bores',), ('--bores', '--bodies')):
            self.assertEqual(self.run_cli(*args, *switches).returncode, 2)
        compare = self.run_cli('compare', str(path), str(path), '--same-frame')
        self.assertEqual(compare.returncode, 2)
        self.assertIn('--bodies', compare.stderr)
        self.assertFalse(list(self.work.rglob('*.SLDDRW')))

    def test_projection_is_read_only_unless_a_matching_native_part_is_supplied(self):
        from .test_process_visibility import example
        first = self.work/'before.json'
        other = self.work/'after.json'
        first.write_text(json.dumps(example()), 'utf8')
        other.write_text(json.dumps(example(True)), 'utf8')
        args = ('project', str(first), str(other), '--front=-Y', '--up=+Z', '--same-frame')
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertNotIn('native', report)
        self.assertEqual(report['distinguishing_views'], ['R'])
        self.assertEqual(report['material']['added_mm3'], '924')
        self.assertEqual(report['material']['removed_mm3'], '0')
        self.assertEqual(report['material']['solids'][1]['faces'], 9)
        self.assertEqual(report['edge_projection']['counts'], {'same_extent': 15, 'new': 3})
        self.assertEqual(len(report['edge_projection']['edges']), 18)
        self.assertEqual(report['face_projection']['counts']['inclined'], 2)
        self.assertEqual(len(report['face_projection']['faces']), 9)
        invalid = self.run_cli(*args, '--six-views')
        self.assertEqual(invalid.returncode, 2)
        part = self.work/'wrong.SLDPRT'
        part.write_bytes(b'Not a native part')
        invalid = self.run_cli(*args, '--native', str(part))
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertIn('模型内容不符', invalid.stderr)
        invalid = self.run_cli('project', str(first), '--front=-Y', '--up=+Z',
                               '--bores', '--native', str(part))
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(part.read_bytes(), b'Not a native part')
        self.assertFalse(list(self.work.rglob('*.SLDDRW')))

    def test_bound_straight_wall_allowance_round_trip(self):
        from .test_process_outline import rectangular
        plan, source = rectangular()
        a, b = self.work/'plan.json', self.work/'source.json'
        a.write_text(json.dumps(plan), 'utf8')
        b.write_text(json.dumps(source), 'utf8')
        result = self.run_cli('allowance', a, '--source', b)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out['status'], 'review_only')
        self.assertEqual(out['outline']['gross_area_mm2'], ['684', '684'])
        self.assertFalse(out['released'] or out['approved'])
        plan['outline']['normal_stock_mm'].popitem()
        a.write_text(json.dumps(plan), 'utf8')
        self.assertEqual(self.run_cli('allowance', a, '--source', b).returncode, 2)
        self.assertFalse(self.home.exists())

    def test_documented_inputs_execute_without_cad(self):
        document = (SKILL/'references'/'operation-input.md').read_text('utf8')
        examples = re.findall(r'```json\n(.*?)```', document, re.S)
        covered = []
        for value in examples:
            data = json.loads(value)
            name = 'review' if 'operations' in data else ('fit' if 'method' in data else 'chain')
            if data.get('kind') in ('turning', 'position', 'centering', 'axial', 'radial', 'diameter_schedule', 'plunge', 'round_slot', 'shoulder_root', 'turn_arc', 'arc_slot', 'block', 'flats', 'corner', 'vee_bore', 'bore_cleanup', 'finish_window'):
                name = 'allowance'
            if 'cut_length' in data or 'axial' in data and 'kind' not in data and 'method' not in data:
                name = 'parting'
            if data.get('method') in ('undercut', 'drill_web', 'flange_exit', 'radial_blind', 'step_depth', 'orbit_chamfer', 'blind_stops', 'center_seat', 'groove_probe', 'thread_relief', 'keyway_exit'):
                name = 'access'
            if 'indirect' in data or data.get('method') in ('hole_spacing', 'cylinder', 'dovetail', 'offset_section', 'card_stage', 'setup_window', 'wall_pass', 'bar_dimensions', 'bar_passes', 'bore_passes', 'screw_seat', 'tolerance_center', 'pin_land', 'observed_setting', 'taper_transition', 'pitch_coordinates', 'stage_features'):
                name = 'recheck'
            covered.append(data.get('method', name))
            f = self.work/'工序 01.json'
            f.write_text(value, encoding='utf-8-sig')
            out = self.run_cli(name, str(f))
            self.assertEqual(out.returncode, 0, out.stderr)
            result = json.loads(out.stdout)
            if name == 'review':
                self.assertEqual(result['status'], 'review_only')
                row = result['operations'][-1]
                if row['id'] == '翻面加工轨面':
                    raw = result['operations'][0]['fixture']['rough_datums']['features']['轨面']
                    pads = raw['footprint']['pads']
                    self.assertEqual(pads[0]['clearance_to_exclusions']['浇口残迹'], ['0.5', '0.5'])
                    self.assertNotIn('rough_datums', row['fixture'])
                    self.assertEqual(row['changes'][0]['stock'], ['0.9', '1.2'])
                    data['operations'][0]['rough_supports']['轨面']['center_error'] = 1
                    f.write_text(json.dumps(data), 'utf8')
                    held = self.run_cli(name, str(f))
                    self.assertEqual(held.returncode, 3, held.stderr)
                    self.assertIn('浇口残迹', json.loads(held.stdout)['reason'])
                elif row['id'] == 'C1' and row['profile'] == 'blank':
                    self.assertEqual(row['outgoing']['S']['outline']['edges_kept'], ['C', 'D'])
                    self.assertEqual(row['control'], {'h': ['pierce'], 'S': ['blank']})
                    self.assertEqual(row['cutting']['factor'], '1.1')
                    self.assertEqual(row['outgoing']['S']['outline']['ligaments']['edge'], '1.7')
                elif row['id'] == 'grindHub':
                    k = row['outgoing']['K']
                    self.assertEqual(k['depth'], ['2.71', '2.89'])
                    self.assertEqual(k['axis_to_floor'], ['10.96', '11.04'])
                    self.assertEqual(k['across_bore'], ['19.11', '19.29'])
                    self.assertEqual(row['chains']['identity']['closed'], ['0', '0'])
                    target = data['operations'][-1]['steps'][0]['slot_target']
                    target['depth'] = [2.72, 2.9]
                    f.write_text(json.dumps(data), encoding='utf8')
                    held = self.run_cli(name, str(f))
                    self.assertEqual(held.returncode, 3, held.stderr)
                    self.assertIn('孔键槽理论深度', json.loads(held.stdout)['reason'])
                elif row['id'] == 'millEnd':
                    self.assertEqual(row['profile'], 'end_flat')
                    self.assertEqual(row['outgoing']['F']['end_contact'], ['tangent'])
                    self.assertEqual(row['outgoing']['F']['full_width_length'], ['4', '4'])
                    self.assertEqual(row['fixture']['grip']['offset_window'], ['1', '1'])
                elif row['id'] == 'OP30':
                    job = result['workpiece']
                    self.assertEqual(job['compared'], ['part', 'part_revision', 'material'])
                    self.assertEqual(job['holes'][0]['plan'], {'state': 'solid'})
                    wrong = json.loads(json.dumps(data))
                    record = wrong['workpiece_records']['试验工艺卡15版']
                    record.update(material='试料乙', initial_holes={'p': 'present'})
                    f.write_text(json.dumps(wrong), 'utf8')
                    blocked = self.run_cli(name, str(f))
                    self.assertEqual(blocked.returncode, 3)
                    conflict = json.loads(blocked.stdout)
                    self.assertEqual(conflict['operations'], [])
                    self.assertEqual(conflict['workpiece']['conflicts'], ['material'])
                    self.assertEqual(conflict['workpiece']['unresolved_holes'], [1])
                    hold = result['operations'][0]['fixture']['restraint']
                    self.assertEqual(hold['rank'], 6)
                    self.assertEqual(hold['contact_count'], 7)
                    self.assertEqual(hold['floating']['摇板']['local_rank'], 1)
                    self.assertEqual(hold['between_group_dependencies'], 0)
                    self.assertEqual(hold['overlaps'], [])
                    rocker = next(g for g in hold['constraint_groups'] if g['support'] == '摇板')
                    self.assertEqual(rocker['unique_rank'], 1)
                    spec = data['operations'][0]['restraint']
                    spec['floating']['摇板']['pivot_mm'][0] = 4
                    for point in spec['contacts']:
                        if point.get('support') == '摇板':
                            point['at'][0] = 4
                    f.write_text(json.dumps(data), encoding='utf8')
                    held = self.run_cli(name, str(f))
                    self.assertEqual(held.returncode, 3, held.stderr)
                    self.assertIn('Ry', json.loads(held.stdout)['reason'])
                elif row['id'] == 'seat':
                    self.assertEqual(row['chains']['land']['closed'], ['10.015', '10.075'])
                    info = row['outgoing']['H']['counterbore']
                    self.assertEqual(info['depth'], ['8.865', '9.245'])
                    self.assertIsNone(info['height_control']['fixed_depth_window'])
                    step = data['operations'][0]['steps'][0]
                    del step['compensation']
                    step['depth'] = [8.865, 9.245]
                    f.write_text(json.dumps(data), encoding='utf8')
                    held = self.run_cli(name, str(f))
                    self.assertEqual(held.returncode, 3, held.stderr)
                    self.assertIn('统一入口深度', json.loads(held.stdout)['reason'])
                elif row['id'] == 'B1':
                    self.assertEqual(row['profile'], 'sheet')
                    bend = row['outgoing']['S']['bend']
                    self.assertEqual(bend['bend_center'], ['58', '58'])
                    self.assertEqual(bend['holes']['b']['from_outer_plane'], ['30', '30'])
                    self.assertEqual(bend['holes']['b']['bend_gap_lower'], '21')
                elif row['id'] == 'K4':
                    self.assertEqual(row['profile'], 'fork')
                    self.assertEqual(row['outgoing']['cross']['from_bottom'], ['34.94', '35.06'])
                elif row.get('profile') == 'cross':
                    self.assertEqual(row['control'], {'b1': ['cross_bore']})
                    self.assertEqual(row['outgoing']['b1']['intersects'], 'b0')
                    self.assertEqual(row['outgoing']['b1']['end'], 'into_bore')
                    self.assertFalse(row['changes'][0]['tool_travel_verified'])
                    self.assertEqual(row['depths'], {})
                elif row['id'] == 'R2':
                    self.assertEqual(row['profile'], 'ring')
                    self.assertEqual(row['changes'][0]['index_station']['machine']['step_spaces'], 12)
                    first = result['operations'][0]['changes'][0]['radial_travel']
                    self.assertEqual(first['reference'], 'od_tangent')
                    self.assertEqual(first['mandrel']['status'], 'unknown')
                    pin = row['changes'][0]['radial_travel']['mandrel']
                    self.assertEqual(pin['nearest_section'], 'rim')
                    self.assertEqual(pin['clearance_lower'], '0.97')
                elif row['id'] == 'A3':
                    self.assertEqual(row['profile'], 'angle')
                    self.assertEqual(row['outgoing']['opening']['thickness'], ['8.98', '9.02'])
                    self.assertEqual(row['outgoing']['pivot']['root_distance'], ['23.96', '24.04'])
                elif row['id'] == 'M':
                    slab = row['fixture']['slab']
                    self.assertEqual(slab['obstacles']['jaw']['gap'], ['2.98', '4.02'])
                    self.assertEqual(slab['radial_depth'], ['1.97', '2.03'])
                elif row['id'] == 'P1':
                    self.assertEqual(row['profile'], 'panel')
                    self.assertEqual(row['outgoing']['cavity']['web'], ['8.98', '9.02'])
                    self.assertEqual(row['changes'][0]['tool']['swept_width']['X'], ['29.99', '30.01'])
                elif row['id'] == 'bore-cone':
                    self.assertEqual(row['profile'], 'taper')
                    readings = row['fixture']['taper_gauge']['inferred']
                    self.assertEqual(readings['small_diameter'], ['11']*2)
                    self.assertEqual(readings['large_diameter'], ['25']*2)
                elif row['id'] == 'T':
                    self.assertEqual(row['profile'], 'bar')
                    self.assertEqual(row['distances'][0]['size'], ['18.92', '19.08'])
                    self.assertEqual(row['outgoing']['s']['ends'], ['A', 'C'])
                    item = row['fixture']['surface_texture']['j1']
                    self.assertEqual(item['requirement']['upper']['rule'], 'maximum')
                    self.assertEqual(item['requirement']['lower']['rule'], '16_percent')
                    self.assertFalse(item['copy_checked'])
                elif row['id'] == 'tap-H':
                    diameters = row['changes'][0]['tap_diameters']
                    self.assertEqual(diameters['pilot'], ['9.7', '9.8'])
                    self.assertEqual(diameters['unverified'], ['thread'])
                    self.assertEqual(row['outgoing']['h']['thread']['minor_diameter'], ['9.67', '9.88'])
                    travel = row['changes'][0]['tap_travel']
                    self.assertEqual(travel['tip_window'], ['10.5', '11.2'])
                    self.assertEqual(travel['remaining'], ['0.8', '2'])
                    self.assertEqual(row['outgoing']['h']['thread']['depth'], ['7', '8'])
                elif row['id'] == 'drill-H':
                    self.assertEqual(row['depths']['H']['pilot']['min_clearance'], '28.492668839')
                    guide = row['changes'][0]['guide']
                    self.assertEqual(guide['radial_offset']['end'], '0.09696875')
                    self.assertEqual(guide['axis_drift'], '0.05321875')
                else:
                    self.assertEqual(row['changes'][0]['radial_stock'], ['0.08', '0.18'])
            elif data.get('method') == 'keyway_exit':
                self.assertEqual(result['slot']['corner_radius'], ['13', '13'])
                self.assertEqual(result['near']['gap_lower'], '0.2')
                data['exit']['diameter'] = [25, 25]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli('access', str(f))
                self.assertEqual(blocked.returncode, 3)
                report = json.loads(blocked.stdout)
                self.assertEqual(report['center_clearance_lower'], '0.5')
                self.assertEqual(report['issues'], ['insufficient_corner_clearance'])
            elif data.get('method') == 'thread_relief':
                self.assertEqual(result['depth'], ['1.99', '2.01'])
                self.assertEqual(result['radial_clearance'], ['0.29', '0.36'])
                self.assertEqual(result['full_thread']['available'], ['17.4', '18'])
                data['groove']['diameter'] = [29, 29]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertIn('槽深', json.loads(blocked.stdout)['reason'])
            elif data.get('method') == 'groove_probe':
                self.assertEqual(result['left']['bands'][1]['gap_lower'], '0.05')
                self.assertEqual(len(result['right']['bands']), 1)
                data['probe']['bands'][1]['max_thickness'] = 0.82
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertIn('左侧第 2 段', json.loads(blocked.stdout)['reason'])
            elif data.get('method') == 'center_seat':
                self.assertEqual(result['status'], 'review_only')
                self.assertAlmostEqual(float(result['axial_overlap'][0]), 2.946781107, places=7)
                self.assertEqual(result['trim_window'][0], '0')
                self.assertFalse(result['released'] or result['approved'] or result['applied'])
                data['trim'] = [1, 1.1]
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['seat_length'])
            elif data.get('method') == 'step_depth':
                self.assertEqual(result['actual']['exit_mm'], ['1', '1'])
                self.assertEqual(result['actual']['passes']['last_if_full_first_mm'], ['3', '3'])
                data['cut'] = {'basis': 'top', 'value_mm': [19, 19]}
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['no_common_setting', 'target'])
            elif data.get('method') == 'orbit_chamfer':
                self.assertEqual(result['geometry']['used_diameters_mm'], ['9.96', '14'])
                self.assertEqual(result['geometry']['radial_mm'], ['1.93', '2.02'])
                self.assertEqual(result['approach_gap_mm'], '0.98')
                data['tool']['documented_band_mm'][0] = 10
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['band_unverified'])
            elif data.get('method') == 'blind_stops':
                self.assertEqual(result['status'], 'review_only')
                self.assertEqual(result['stops']['pilot']['common_coordinate_window'], ['-20.36', '-20.09'])
                self.assertEqual(result['stops']['tap']['observed_from_entry'], ['11.73', '11.87'])
                self.assertEqual(result['unobserved'], [])
                self.assertEqual(result['temporary']['cleanup_lower'], '0.61')
                self.assertEqual(result['temporary']['retain_after'], ['M', 'R', 'I', 'F'])
                data['observed']['chamfer'] = [-6.58, -6.56]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli('access', str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertFalse(json.loads(blocked.stdout)['stops']['chamfer']['within'])
            elif data.get('method') == 'drill_web' and 'pockets' in data:
                self.assertEqual(result['final']['web_lower'], '6')
                self.assertEqual(result['final']['full_diameter_depth'], ['4', '4'])
                data['tool']['depth_to'] = 'shoulder'
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli('access', str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['final']['web_lower'], '2')
            elif data.get('method') == 'drill_web':
                self.assertEqual(result['final']['web_lower'], '2')
                self.assertEqual(result['radial_stock_lower'], '1.9')
                self.assertEqual(result['floor_stock_lower'], '0.5')
                window = result['pre_drill_window']
                self.assertEqual([window['lower'], window['upper']], ['2', '2.6'])
                data['pre_drill']['tool']['depth'][1] = 2.7
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli('access', str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                row = json.loads(held.stdout)
                self.assertTrue(row['pre_cut_contained'])
                self.assertFalse(row['pre_drill_window']['floor_stock_ok'])
                data['pre_drill']['tool']['depth'][1] = 3.1
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli('access', str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertIn('锥坑', json.loads(blocked.stdout)['reason'])
            elif data.get('method') == 'radial_blind':
                self.assertEqual(result['checks']['bore']['lower'], '2')
                self.assertEqual(result['checks']['between']['governing'], 'shoulder')
                data['depth'] = [15, 15]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['between'])
            elif data.get('method') == 'flange_exit':
                self.assertEqual(result['checks']['hub']['gap'], ['1.5', '2.5'])
                self.assertEqual(result['checks']['rim']['gap'], ['5.5', '6.5'])
                self.assertEqual(result['checks']['adjacent']['gap_lower'], '23.8')
                data['pitch_diameter'] = [58, 58]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['checks']['hub']['relation'], 'straddles')
            elif name == 'allowance' and data['kind'] == 'position':
                self.assertEqual(result['left_windows_mm'], [['1', '3']])
                self.assertEqual(result['setting']['suggested_left_mm'], '1.9')
                self.assertEqual(result['verification']['end_stock_mm']['right'], ['5.9', '6.2'])
                self.assertFalse(result['applied'])
                data['setting']['error_mm'] = [-1.2, 1]
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'][0]['kind'], 'no_setting')
            elif name == 'allowance' and data['kind'] == 'bore_cleanup':
                self.assertEqual(result['governing'], 'exit')
                self.assertEqual(result['entry']['least_stock_mm'], ['0.195']*2)
                self.assertTrue(result['exit']['sufficient'])
                data['minimum_mm'] = 0.19
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertIn('出口', json.loads(held.stdout)['reason'])
            elif name == 'allowance' and data['kind'] == 'finish_window':
                self.assertFalse(result['independent_fits'])
                if 'diameter_error_profile' in data:
                    self.assertTrue(result['chosen_fits'])
                    self.assertFalse(result['uniform_envelope']['chosen_fits'])
                    self.assertEqual(result['settings_mm'], ['14.006', '14.012'])
                    self.assertEqual(result['sections'][0]['chosen_actual_mm'], ['14.012', '14.014'])
                    self.assertEqual(result['sections'][1]['chosen_actual_mm'], ['14.011', '14.012'])
                else:
                    self.assertEqual(result['settings_mm'], ['14.008', '14.01'])
                data['chosen_diameter_mm'] = 14.009
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'][0]['kind'], 'off_grid')
            elif name == 'allowance' and data['kind'] == 'centering':
                self.assertEqual(result['feasible_indices'], [13, 19])
                self.assertEqual(result['evaluated_axis_mm'], ['1.6', '0'])
                self.assertEqual(result['margin_mm'], ['0.3', '0.3'])
                self.assertFalse(result['applied'])
                data['setting_error_mm'] = .39
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], [dict(kind='no_common_axis')])
            elif (name == 'allowance' and data['kind'] == 'flats'
                  and isinstance(data['across_mm'], dict)):
                self.assertFalse(result['sharp_covered'])
                self.assertEqual(result['on_grid_mm'], '25')
                self.assertEqual(result['least_radial_stock_mm'], ['0.25']*2)
                data['coverage']['corner_radius_mm'] = [0, 0]
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['on_grid_mm'], '26.5')
            elif (name == 'allowance' and data['kind'] == 'flats'
                  and 'finish_across_mm' in data['coverage']):
                self.assertFalse(result['sharp_covered'])
                self.assertEqual(result['coverage']['plane_gap_mm'], ['0.8', '1.4'])
                self.assertEqual(result['on_grid_mm'], '30.6')
                data['ideal_diameter_mm'][0] = 30.59
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                report = json.loads(held.stdout)
                self.assertTrue(report['coverage']['finish_corners_covered'])
                self.assertEqual(report['issues'], [dict(kind='insufficient_coverage')])
            elif name == 'allowance' and data['kind'] == 'flats':
                self.assertFalse(result['sharp_covered'] or result['applied'] or result['approved'])
                self.assertEqual(result['on_grid_mm'], '19.65')
                data['coverage'] = 'sharp'
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['on_grid_mm'], '20.1')
            elif name == 'allowance' and data['kind'] == 'block':
                self.assertEqual(result['axes']['X']['allocation']['fixed_minus_mm'], ['0.9', '1.1'])
                self.assertEqual(result['size_only_orders'], ['XZY'])
                self.assertEqual(result['unchecked_cuts'], ['Z'])
                self.assertFalse(result['approved'] or result['released'] or result['applied'])
                data['stock_axes'] = 'XYZ'
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertIn(dict(axis='Y', kind='too_small'), json.loads(held.stdout)['issues'])
            elif name == 'allowance' and data['kind'] == 'round_slot' and 'through' in data:
                self.assertEqual(result['through']['rough']['exit_mm'], ['0.6', '0.9'])
                self.assertNotIn('bottom_stock_mm', result)
                data['finish']['depth_mm'] = [18, 18]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['finish_exit_min'])
            elif name == 'allowance' and data['kind'] == 'round_slot':
                self.assertEqual(result['wall_bounds_mm'], ['0.5', '1'])
                self.assertEqual(result['rough']['center_distance_mm'], ['49', '49'])
                data['rough']['length_mm'] = [64, 64]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['wall_min', 'end'])
            elif name == 'allowance' and data['kind'] == 'shoulder_root':
                self.assertEqual(result['minimum']['stock_mm'], ['0.3']*2)
                self.assertEqual(result['maximum']['stock_mm'], ['0.5']*2)
                data['finish']['radius_mm'] = [2, 2]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['stock_min'])
            elif name == 'allowance' and data['kind'] == 'turn_arc':
                self.assertEqual(result['profile_diameter_mm'], ['30', '34'])
                self.assertEqual(result['radial_stock_mm'], ['1', '3'])
                data['source_diameter_mm'] = [33, 33]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['stock_min'])
            elif name == 'allowance' and data['kind'] == 'arc_slot':
                self.assertEqual(result['wall_bounds_mm'], ['1', '1'])
                self.assertEqual(result['bottom_stock_mm'], ['0.5', '0.5'])
                data['rough']['end_deg'] = [62, 62]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['wall_min'])
            elif name == 'allowance' and data['kind'] == 'plunge':
                self.assertEqual(result['on_grid_mm'], ['2.19', '2.21'])
                self.assertEqual(result['trial']['lands'][1]['stock_mm'], ['0.16', '0.26'])
                self.assertTrue(result['trial']['within'])
                self.assertFalse(result['trial']['applied'] or result['approved'] or result['released'])
            elif name == 'allowance' and data.get('input_mode') == 'diameters':
                self.assertEqual(result['stages'][1]['nominal_diameter_allowance_mm'], '0')
                self.assertEqual(result['cuts'][0]['radial_stock_mm'], ['0.09', '0.148'])
                self.assertEqual(result['cuts'][0]['cleanup'], dict(
                    state='all_pairs', best_mm='0.138', worst_input_best_target_mm='0.098', worst_mm='0.09'))
                data['stages'][0]['deviations_mm'] = [-.062, 0]
                f.write_text(json.dumps(data), encoding='utf-8')
                rejected = self.run_cli(name, str(f))
                self.assertEqual(rejected.returncode, 3)
                check = json.loads(rejected.stdout)
                self.assertEqual(check['cuts'][0]['cleanup']['state'], 'some_inputs_fail')
                self.assertFalse(check['approved'] or check['applied'] or check['released'])
            elif name == 'allowance' and data['kind'] == 'diameter_schedule':
                raw, rough, turn, finish = result['stages']
                self.assertEqual(raw['theoretical_nominal_mm'], '44.2')
                self.assertEqual(rough['nominal_diameter_allowance_mm'], '3.2')
                self.assertEqual(rough['to_final']['radial_stock_mm'], ['0.7495', '0.9425'])
                self.assertEqual(turn['limits_mm'], ['40.238', '40.3'])
                self.assertEqual(finish['limits_mm'], ['39.975', '39.991'])
                self.assertEqual(finish['setting']['actual_mm'], ['39.979', '39.988'])
                self.assertEqual(result['cuts'][-1]['radial_stock_mm'], ['0.1135', '0.1725'])
                self.assertEqual(result['cuts'][-1]['radial_width_mm'], '0.059')
                self.assertEqual(result['cuts'][-1]['diameter_difference_mm'], ['0.247', '0.325'])
                self.assertEqual(finish['reported']['removal']['width_mm'], '0.078')
                keyseat = result['keyseat']
                self.assertEqual(keyseat['result_mm'], ['35.8075', '35.9365'])
                self.assertEqual(keyseat['dimensional_window_mm'], ['35.9725', '36.0635'])
                self.assertEqual(keyseat['width_balance_mm'], '0.021')
                self.assertEqual(result['issues'], [])
                data['stages'][-1]['stock_mm'][0] = .12
                f.write_text(json.dumps(data), encoding='utf8')
                hold = self.run_cli(name, str(f))
                self.assertEqual(hold.returncode, 3)
                self.assertEqual(json.loads(hold.stdout)['issues'][0]['kind'], 'insufficient_stock')
            elif name == 'allowance' and data['kind'] == 'radial':
                self.assertEqual(result['overall']['radial_stock_mm'], ['2.005', '2.275'])
                self.assertEqual(result['proposals'][0]['allowed_lower_mm'], ['32.1', '32.3'])
                self.assertEqual(result['proposals'][1]['suggested_diameter_mm'], ['30.5', '30.62'])
                self.assertFalse(result['applied'])
            elif name == 'allowance' and data['kind'] == 'vee_bore':
                self.assertEqual(result['common_window']['permitted_mm'], ['40.06', '40.14'])
                self.assertEqual(result['grid_window']['permitted_mm'], ['40.1']*2)
                data['height_step_mm'] = .2
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3, blocked.stderr)
                self.assertCountEqual(json.loads(blocked.stdout)['issues'],
                                      [dict(reason='no_grid_point'), dict(reason='off_grid')])
            elif name == 'allowance' and data['kind'] == 'corner':
                self.assertEqual(result['status'], 'review_only')
                self.assertEqual(result['height_above_base_mm'], ['10', '10'])
                self.assertEqual(result['flats_mm']['top'], ['16', '16.4'])
                data['finish']['center_offset_mm'] = [2, 2]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3, blocked.stderr)
                self.assertEqual(json.loads(blocked.stdout)['issues'][0]['side'], 'top')
            elif name == 'allowance' and data['kind'] == 'axial' and 'radial_spans_mm' in data:
                self.assertEqual(result['status'], 'review_only')
                self.assertEqual(result['disjoint_projections'][0]['radial_clearance_mm'], '4')
                observed = [c['removal']['limits_mm'] for s in result['setups'] for c in s['cuts']]
                self.assertEqual(observed, [['1.15', '3.45'], ['1.25', '2.05'], ['4.4', '4.85'],
                                            ['0.35', '0.75']])
                self.assertEqual(result['checks'][-1]['limits_mm'], ['3.95', '4.2'])
                data['incoming']['H'] = [29.8, 32.2]
                f.write_text(json.dumps(data), encoding='utf8')
                bad = self.run_cli(name, str(f))
                self.assertEqual(bad.returncode, 3, bad.stderr)
                self.assertEqual(json.loads(bad.stdout)['issues'][0]['limits_mm'], ['-0.75', '4.05'])
            elif name == 'allowance' and 'joint_adjustment' in data:
                trial = result['joint_adjustment']
                self.assertTrue(trial['feasible_on_known_links'])
                self.assertFalse(trial['applied'])
                a, b = trial['choices']
                self.assertEqual(a['marginal_change_mm'], ['-0.1', '0.15'])
                self.assertEqual(b['marginal_change_mm'], a['marginal_change_mm'])
                self.assertEqual(b['conditional_change_mm'], ['0', '0'])
                self.assertEqual(trial['rechecked'][-1]['limits_mm'], ['12', '12.05'])
            elif name == 'allowance' and data['kind'] == 'axial':
                self.assertEqual(result['status'], 'review_only')
                steps = result['setups'][0]['cuts']
                self.assertEqual([cut['pass_id'] for cut in steps], ['R1', 'R2'])
                self.assertEqual([cut['removal']['limits_mm'] for cut in steps],
                                 [['0.18', '0.44'], ['0.16', '0.32']])
                self.assertEqual(result['setups'][-1]['cuts'][0]['removal']['limits_mm'], ['0.1', '0.2'])
                self.assertFalse(result['unknown_stock'])
            elif name == 'allowance':
                self.assertEqual(result['status'], 'review_only')
                self.assertEqual(result['end_stock_mm']['right'], ['0.8', '1.4'])
                self.assertEqual(result['shoulders'][0]['axial_mm'], ['0.8', '1.4'])
                self.assertFalse(result['unmatched_shoulders'])
            elif name == 'access':
                self.assertEqual(result['neck_gap_lower'], '0.5')
                self.assertEqual(result['max_center_offset'], ['3', '3'])
                data['cutter']['neck_length'] = [13, 13]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertIn('刀柄', json.loads(blocked.stdout)['reason'])
            elif name == 'parting' and 'axial' in data:
                self.assertEqual(result['status'], 'review_only')
                self.assertEqual(result['source'], 'station')
                self.assertEqual(result['cut_length'], ['53', '53'])
                self.assertEqual(result['far_edge'], ['56', '56'])
                self.assertEqual(result['to_remove'], ['1', '1'])
                self.assertEqual(result['pass_reach'], ['58', '58'])
            elif name == 'parting' and 'pickup' in data:
                self.assertEqual(result['scope'], 'pickup')
                self.assertEqual(result['contact_length'], ['8', '8'])
                self.assertEqual(result['nose_gap_window'], ['19', '25'])
                self.assertFalse(result['released'])
                data['pickup']['nose_gap'] = [18, 18]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                held = json.loads(blocked.stdout)
                self.assertEqual(held['contact_length'], ['6', '6'])
                self.assertIn('插入上限', held['reason'])
            elif name == 'parting' and 'batch' in data:
                row = result['by_source']['card']
                self.assertEqual((row['material_capacity'], row['setup_capacity']), (20, 19))
                self.assertEqual(row['bars_required'], 3)
                self.assertEqual(row['last_bar']['pieces'], 2)
                self.assertEqual(row['total_remnant'], ['552', '576.5'])
                data['batch']['available_bars'] = 2
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['by_source']['card']['shortage_bars'], 1)
            elif name == 'parting':
                self.assertEqual(result['pitch'], ['40.95', '41.35'])
                self.assertEqual(result['by_source']['card']['last_grip_margin'], ['0.45', '3.15'])
                data['pieces'] = 5
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['status'], 'hold')
            elif name == 'recheck' and data.get('method') == 'cylinder':
                self.assertEqual(result['required']['diameter'], '36.02')
                self.assertEqual(result['overall']['margin'], ['0', '0.01'])
                self.assertEqual(result['finding'], 'within_target')
                self.assertFalse(result['released'])
                data['readings']['local']['back'] = [36.01, 36.01]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                report = json.loads(blocked.stdout)
                self.assertEqual(report['finding'], 'outside_target')
                self.assertEqual(report['overall']['finding'], 'within_target')
            elif name == 'recheck' and data.get('method') == 'pin_land':
                self.assertEqual(result['guaranteed_pin_pitch_shift'], ['-0.01', '0'])
                self.assertEqual(result['capacity'], ['0.21', '0.21'])
                data['pitch_reserve'] = .041
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['guaranteed_pin_pitch_shift'],
                                 ['-0.009', '-0.001'])
            elif name == 'recheck' and data.get('method') == 'tolerance_center':
                self.assertEqual(result['items']['粗镗孔']['limits_mm'], ['42', '42.25'])
                outer = result['items']['外圆']['setting']
                self.assertEqual(outer['permitted_mm'], ['49.948', '49.98'])
                self.assertEqual(outer['actual_mm'], ['49.959', '49.989'])
                self.assertEqual(result['unresolved'], [])
                data['items']['外圆']['setting']['value_mm'] = 50
                f.write_text(json.dumps(data), 'utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3, blocked.stderr)
                self.assertEqual(json.loads(blocked.stdout)['unresolved'], ['外圆'])
            elif name == 'recheck' and data.get('method') == 'screw_seat':
                self.assertEqual(result['penetration'], ['10.42', '10.58'])
                self.assertEqual(result['engagement_lower'], '9.42')
                self.assertEqual(result['length_window'], ['17.93', '18.07'])
                data['seat'] = dict(depth=[3.16, 3.24], back_height=[6.78, 6.82])
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                report = json.loads(held.stdout)
                self.assertEqual(report['issues'], ['runout_at_entry', 'too_deep', 'head_level'])
            elif name == 'recheck' and data.get('method') == 'bar_passes':
                self.assertEqual(result['before_mm'], ['31', '31'])
                self.assertEqual(result['after_mm'], ['25', '25'])
                self.assertEqual(result['pass_count'], 5)
                data['groups'][1]['radial_mm'] = [.4, .4]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                report = json.loads(held.stdout)
                self.assertEqual(report['issues'], ['overcut'])
                self.assertEqual(report['unresolved'], [2])
                self.assertEqual(report['after_mm'], ['24.6', '24.6'])
            elif name == 'recheck' and data.get('method') == 'bore_passes':
                self.assertEqual(result['pilot_mm'], ['26', '26'])
                self.assertEqual(result['counterbore_mm'], ['34', '34'])
                data['schedule'][0]['groups'][0]['count'] = 1
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                report = json.loads(held.stdout)
                self.assertEqual(report['unresolved'], [1, 2])
                self.assertEqual(report['pilot_mm'], ['23.2', '23.2'])
                self.assertEqual(report['counterbore_mm'], ['31.2', '31.2'])
            elif name == 'recheck' and data.get('method') == 'bar_dimensions':
                self.assertEqual(result['missing'], [])
                self.assertEqual(result['items'][2]['derived_mm'], ['18.92', '19.08'])
                data['items'][2] = {'from': 'C', 'to': 'D', 'role': 'control',
                                    'limits_mm': [18.92, 19.08]}
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                conflict = json.loads(held.stdout)['items'][2]
                self.assertIn('closed_chain', conflict['issues'])
                self.assertCountEqual(conflict['cycle'], [1, 2, 3])
            elif name == 'recheck' and data.get('method') == 'wall_pass':
                self.assertEqual(result['unresolved'], [])
                ledge = result['walls']['ledge']
                self.assertEqual(ledge['contributors'], [[1, 1], [2, 1]])
                self.assertEqual(ledge['covered'], [['0', '22']])
                data['paths'][1][0][0] = 11
                f.write_text(json.dumps(data), 'utf8')
                blocked = self.run_cli(name, f)
                self.assertEqual(blocked.returncode, 3, blocked.stderr)
                question = json.loads(blocked.stdout)['walls']['ledge']
                self.assertEqual(question['issues'], ['reach_unverified'])
                self.assertEqual(len(question['unverified']), 1)
            elif name == 'recheck' and data.get('method') == 'stage_features' and isinstance(data['at'],dict):
                self.assertEqual(result['selection']['worked'], ['轴段'])
                self.assertEqual(result['selection']['solid'], ['环槽'])
                self.assertEqual(result['features']['轴段']['next_step'], '精车')
                data['records']=[dict(basis='核对',stage='S',step='精车',when='before',states={'环槽':'solid'})]
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name,str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['unresolved'], ['环槽'])
            elif name == 'recheck' and data.get('method') == 'stage_features':
                self.assertEqual(result['features']['侧孔']['after'], 'solid')
                self.assertEqual(result['features']['夹持台']['retain_for'][0]['stage'], 'A')
                data['records'][0]['states']['侧孔'] = 'finished'
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['unresolved'], ['侧孔'])
            elif name == 'recheck' and data.get('method') == 'pitch_coordinates':
                self.assertEqual(result['equal_symmetric']['half_width'], '0.007')
                self.assertTrue(result['direction_checked'])
                data['nominal'][0] = 12.002
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['pitch_high'])
            elif name == 'recheck' and data.get('method') == 'taper_transition':
                self.assertEqual(result['from_new_face'], ['10.6', '10.95'])
                self.assertEqual(result['trim_window'], ['0.15', '0.3'])
                del data['cone_run_min']
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['cone_unverified'])
            elif name == 'recheck' and data.get('method') == 'observed_setting':
                self.assertFalse(result['fixed']['feasible'])
                self.assertTrue(result['guaranteed'])
                self.assertEqual(result['current']['usable'], ['1.1', '1.15'])
                data['setting']['increment'] = .1
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                report = json.loads(held.stdout)
                self.assertEqual(report['grid_conflict']['bracketing_grid'], ['0.5', '0.6'])
                self.assertTrue(report['current']['feasible'])
            elif name == 'recheck' and data.get('method') == 'setup_window':
                self.assertEqual(result['common'], ['13.24', '13.45'])
                self.assertEqual(result['grid']['count'], 2)
                self.assertEqual(result['trial']['failed'], [])
                data['ranges']['end'] = [49.78, 50.18]
                f.write_text(json.dumps(data), 'utf8')
                blocked = self.run_cli(name, f)
                self.assertEqual(blocked.returncode, 3, blocked.stderr)
                problem = json.loads(blocked.stdout)
                self.assertEqual(problem['reason'], 'no_intersection')
                self.assertEqual(problem['gap'], '0.01')
            elif name == 'recheck' and data.get('method') == 'card_stage':
                self.assertEqual(result['unresolved'], [])
                self.assertEqual(result['items'][0]['methods'], ['drill'])
                self.assertEqual(result['finish']['unresolved'], [])
                self.assertEqual(result['finish']['items'][0]['last_direct']['operation'], 'A')
                upper = data['finish']['items'][0]['values']['diameter']
                upper[1] = 9.51
                f.write_text(json.dumps(data), 'utf8')
                narrow = self.run_cli(name, f)
                self.assertEqual(narrow.returncode, 3, narrow.stderr)
                terminal = json.loads(narrow.stdout)
                self.assertEqual(terminal['unresolved'], [])
                self.assertEqual(terminal['finish']['unresolved'], [1])
                self.assertEqual(terminal['finish']['items'][0]['ranges']['diameter'], 'overlap')
                upper[1] = 9.53
                data['items'][0]['values']['diameter'] = [9.5, 9.52]
                f.write_text(json.dumps(data), 'utf8')
                held = self.run_cli(name, f)
                self.assertEqual(held.returncode, 3, held.stderr)
                report = json.loads(held.stdout)
                self.assertEqual(report['unresolved'], [1])
                self.assertEqual(report['items'][0]['other_matches'], [
                    dict(when='later', operation='A', step=1, method='ream')])
            elif name == 'recheck' and data.get('method') == 'offset_section':
                self.assertEqual(result['unresolved'], [])
                self.assertEqual(result['turns'][0]['finding'], 'clear')
                self.assertEqual(result['readings'][2]['inside'], ['pass', 'recess'])
                self.assertEqual(result['readings'][2]['remaining_mm'], '0')
                data['readings'][2].update(feature='other', depth_mm=8)
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                row = json.loads(held.stdout)['readings'][2]
                self.assertEqual(row['issues'], ['not_cut', 'depth'])
                data['readings'].pop()
                data['features']['extra'] = dict(shape='circle', center_mm=[28, 16],
                                                diameter_mm=4, depth_mm=3)
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                out = json.loads(held.stdout)
                self.assertEqual(out['unresolved'], [])
                self.assertEqual(out['turns'][0]['finding'], 'incomplete_feature')
            elif name == 'recheck' and data.get('method') == 'dovetail':
                self.assertEqual(result['finding'], 'within_target')
                self.assertAlmostEqual(float(result['closed'][0]), 15.037009084755)
                data['flank_height_mm'][0] = 6
                f.write_text(json.dumps(data), encoding='utf8')
                held = self.run_cli(name, str(f))
                self.assertEqual(held.returncode, 3, held.stderr)
                self.assertEqual(json.loads(held.stdout)['issues'], ['flank_contact'])
            elif name == 'recheck' and data.get('method') == 'hole_spacing':
                self.assertEqual(result['closed'], ['44.984', '45.016'])
                self.assertFalse(result['released'] or result['contact_verified'])
                data['target'] = [44.99, 45.01]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['finding'], 'remeasure')
            elif name == 'recheck':
                self.assertEqual(result['closed'], ['4.9', '4.91'])
                self.assertEqual(result['finding'], 'within_target')
                self.assertFalse(result['released'])
                del data['readings']['overall']
                f.write_text(json.dumps(data), encoding='utf8')
                out = self.run_cli(name, str(f))
                self.assertEqual(out.returncode, 3)
                self.assertEqual(json.loads(out.stdout)['finding'], 'remeasure')
            elif name == 'chain' and 'definitions' in data:
                self.assertEqual(result['closed'], ['27.9', '28.28'])
                self.assertEqual(result['expansion']['cancelled'], ['face', 'before'])
                self.assertEqual(result['expansion']['if_separated']['extra_width'], '0.52')
                data['reported'] = dict(basis='manual check', closed=[27.64, 28.54])
                f.write_text(json.dumps(data), encoding='utf8')
                replay = self.run_cli(name, str(f))
                self.assertEqual(replay.returncode, 3, replay.stderr)
                self.assertTrue(json.loads(replay.stdout)['calculated_feasible'])
            elif name == 'chain' and 'statistics' in data:
                self.assertEqual(result['closed'], ['27.2', '28.8'])
                self.assertEqual(result['statistics']['interval'], ['27.61', '28.39'])
                self.assertFalse(result['statistics']['guaranteed'])
            elif name == 'chain':
                self.assertEqual(result['permitted'], ['27.9', '28.03'])
                self.assertEqual(result['reported']['recomputed_closed'], ['28.02', '28.18'])
                self.assertTrue(result['reported']['decision_matches'])
                transcribed = dict(data['reported'], ranges={'before': [24.68, 24.8]},
                                   marking=dict(nominal=28, upper=.01, lower=-.08))
                f.write_text(json.dumps(dict(data, reported=transcribed)), encoding='utf8')
                replay = self.run_cli(name, str(f))
                self.assertEqual(replay.returncode, 3)
                detail = json.loads(replay.stdout)['reported']
                self.assertEqual(detail['changed_ranges']['before']['closed_shift'], ['0', '0.01'])
                self.assertEqual(detail['as_printed']['closed'], ['28.02', '28.19'])
                self.assertTrue(detail['marking']['matches'])
                data['reported']['component'][1] = 28.04
                f.write_text(json.dumps(data), encoding='utf8')
                trial = self.run_cli(name, str(f))
                self.assertEqual(trial.returncode, 3)
                q = json.loads(trial.stdout)
                self.assertEqual(q['reported']['upper_margin'], '-0.01')
                self.assertTrue(q['calculated_feasible'])
                self.assertFalse(q['feasible'])
            elif result.get('chart') == 'Xbar-S':
                self.assertEqual(result['screening']['mean_std_mm'], ['0.01', '0.01'])
                self.assertEqual(result['screening']['historical_groups'], 3)
                data['reported_limits']['std_mm'].reverse()
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                issue = json.loads(blocked.stdout)['reported_limits']['mismatches'][0]
                self.assertEqual(issue['reason'], 'reversed_limits')
            elif result['method'] == 'samples':
                self.assertEqual(result['screening']['mean_range_mm'], '0.03')
                self.assertEqual(result['outside_spec'], [])
                data['groups_mm'][1][1] = 20.021
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['outside_spec'][0]['excess_mm'], '0.001')
            elif result['method'] == 'die_span':
                self.assertEqual(result['permitted_mate'], ['8.164', '8.173'])
                self.assertEqual(result['actual_per_side'], ['0.025', '0.0345'])
                data.pop('master_reading')
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertFalse(json.loads(blocked.stdout)['gap_checked'])
            elif result['method'] == 'sine_bar':
                self.assertEqual(result['height_difference_mm'], ['50', '50'])
                self.assertTrue(result['within_height_budget'])
                self.assertFalse(result['released'])
                data['max_error_mm'] = .0009
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertFalse(json.loads(blocked.stdout)['within_height_budget'])
            elif result['method'] == 'key_width':
                self.assertEqual(result['parts']['key']['product']['check'], 'matched')
                self.assertEqual(result['slot_minus_key']['shaft_slot']['gap_um'], ['-43', '27'])
                self.assertEqual(result['slot_minus_key']['hub_slot']['gap_um'], ['-21.5', '48.5'])
                self.assertFalse(result['released'])
                data['hub_slot']['deviations_um'] = [-21, 21]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertNotIn('hub_slot', json.loads(blocked.stdout)['slot_minus_key'])
            elif result['method'] == 'zone':
                self.assertEqual(result['table']['expected_deviations_um'], ['-12.5', '12.5'])
                self.assertTrue(result['table']['table_values_verified'])
                self.assertNotIn('gap_um', result)
            elif result['method'] == 'limits' and 'thermal' in data:
                self.assertEqual(result['gap_um'], ['60', '80'])
                self.assertEqual(result['thermal']['gap_um'], ['20.086', '40.108'])
                self.assertEqual(result['thermal']['upper_margin_mm'], '0.000892')
                data['thermal']['target_mm'][1] = .04
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                rejected = json.loads(blocked.stdout)
                self.assertEqual(rejected['thermal']['upper_margin_mm'], '-0.000108')
                self.assertIn('指定温度', rejected['reason'])
                self.assertEqual(rejected['status'], 'hold')
            elif result['method'] == 'limits' and result.get('gap_basis') == 'table_limits':
                self.assertEqual(result['gap_um'], ['16', '52'])
                self.assertEqual(result['gap_terms_um']['maximum'], ['18', '-34'])
                data['shaft']['table']['reference'] = 'GB/T 1800.2-2009'
                f.write_text(json.dumps(data), encoding='utf8')
                recheck = self.run_cli(name, str(f))
                self.assertEqual(recheck.returncode, 3)
                self.assertNotIn('gap_um', json.loads(recheck.stdout))
            elif result['method'] == 'limits':
                self.assertEqual(result['gap_um'], ['19', '60'])
                self.assertEqual(result['permitted_lower_deviations_um']['shaft'], ['-40', '-31'])
                self.assertFalse(result['hole']['table']['table_values_verified'])
            elif result['method'] == 'shims' and 'measurement' in result:
                self.assertEqual(result['measurement']['eligible_indices'], [1, 2])
                self.assertEqual(result['measurement']['covered'], [['4.998', '5.158']])
                data['groups'][1] = [5.04, 5.06]
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                r = json.loads(blocked.stdout)
                self.assertTrue(r['nominal_feasible'])
                self.assertFalse(r['measurement']['continuous'])
            elif result['method'] == 'step_repair':
                self.assertEqual(result['max_required_removal'], {'A': '0.03', 'B': '0.03'})
                self.assertEqual(result['after'], ['0.02', '0.06'])
                data['removals_mm']['B'][1] = .029
                f.write_text(json.dumps(data), encoding='utf8')
                blocked = self.run_cli(name, str(f))
                self.assertEqual(blocked.returncode, 3)
                self.assertEqual(json.loads(blocked.stdout)['shortfalls']['B'], '0.001')
            elif result['method'] == 'repair':
                self.assertEqual(result['max_required_removal'], '0.24')
            else:
                self.assertEqual(result['covered'], [['7', '7.24']])
                self.assertEqual(result['count'], 4)
        self.assertCountEqual(covered, ['allowance']*24 + ['review']*17 + ['chain']*3 + ['sine_bar', 'zone', 'key_width', 'limits', 'limits', 'limits', 'samples', 'samples', 'repair', 'step_repair', 'shims', 'shims', 'recheck', 'cylinder', 'hole_spacing', 'dovetail', 'offset_section', 'card_stage', 'setup_window', 'wall_pass', 'bar_dimensions', 'bar_passes', 'bore_passes', 'screw_seat', 'tolerance_center', 'pin_land', 'observed_setting', 'taper_transition', 'pitch_coordinates', 'stage_features', 'stage_features', 'parting', 'parting', 'parting', 'parting', 'undercut', 'flange_exit', 'radial_blind', 'drill_web', 'drill_web', 'step_depth', 'orbit_chamfer', 'blind_stops', 'center_seat', 'groove_probe', 'thread_relief', 'keyway_exit', 'die_span'])
        self.assertFalse(self.home.exists())

    def test_inner_steps_keep_their_operation_number(self):
        from .test_process_internal import turning, snapshots, blank, solid
        files = []
        for i, value in enumerate((turning(), blank(), solid(12), *snapshots())):
            path = self.work/f'case{i}.json'
            path.write_text(json.dumps(value), encoding='utf8')
            files.append(str(path))
        for kind in ('stage', 'sequence'):
            stage = kind == 'stage'
            args = [kind, files[0], *(['T'] if stage else []), *files[1:3], '--same-frame']
            self.assertEqual(self.run_cli(*args).returncode, 3)
            for filename in files[3:]:
                args.extend(['--intermediate', *([] if stage else ['T']), filename])
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            body = json.loads(result.stdout)
            row = body if stage else body['operations'][0]
            self.assertEqual([e['step'] for e in row['intermediate']], [1, 2, 3])
            self.assertFalse(body['released'])

    def test_sequence_consumes_stock_once_and_stops_on_missing_result(self):
        from .test_process_stage import plan, bore, plate
        args = ['sequence']
        for n, item in enumerate([plan(), plate(), plate(bore(4.87)),
                                  plate(bore(4.87), bore(4.87, x=14))]):
            path = self.work/f'state-{n}.json'
            path.write_text(json.dumps(item), encoding='utf8')
            args.append(str(path))
        self.assertEqual(self.run_cli(*args).returncode, 2)
        short = self.run_cli(*args[:-1], '--same-frame')
        self.assertEqual(short.returncode, 3, short.stderr)
        self.assertEqual(json.loads(short.stdout)['failed'], 'B')
        complete = self.run_cli(*args, '--same-frame')
        self.assertEqual(complete.returncode, 0, complete.stderr)
        out = json.loads(complete.stdout)
        self.assertEqual([s['after'] for s in out['states']], [None, 'A', 'B'])
        self.assertFalse(out['released'])
        self.assertFalse(self.home.exists())

    def test_duplicate_keys_and_non_finite_data_fail_closed(self):
        src = self.work/'in.json'
        for data in ('{"units":"mm","units":"in"}', '{"units":NaN}', 'null', '[]', '{'):
            src.write_text(data, encoding='utf8')
            self.assertEqual(self.run_cli('review', str(src)).returncode, 2)

    def test_unattainable_plan_exits_with_hold_without_starting_cad(self):
        src = self.work/'input.json'
        src.write_text(json.dumps(dict(terms=[['d', 1]], ranges={'d': [3, 5]}, target=[2, 4])),
                       encoding='utf8')
        out = self.run_cli('chain', str(src))
        self.assertEqual(out.returncode, 3)
        self.assertFalse(json.loads(out.stdout)['feasible'])
        self.assertFalse(self.home.exists())
