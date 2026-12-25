"""Axial positioning at either boundary of a new square-sided annular groove."""
from itertools import product
from unittest import TestCase

from process_axial import readback
from process_recheck import recheck
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_axial import screen
from .test_process_bar_dimensions import cut, data, ref
from .test_process_groove import combined, models, route
from .test_process_turning import bar


def locate_far():
    job = route()
    job['operations'][1]['steps'][0].update(to='B', size=[9.98,10.02])
    return job


class Flank(TestCase):
    def test_the_direct_control_does_not_inherit_width_error(self):
        r = locate_far()
        r['operations'][1]['distances'] = [{'from':'R','to':k} for k in 'AB']
        result = sequence(r,models(),same_frame=True)
        self.assertEqual(result['status'],'review_only',result.get('reason'))
        a = result['operations'][1]
        self.assertEqual(a['actual'][0]['face'],'B')
        checks = a['axial_history']
        self.assertEqual(checks['links']['2.1']['to'],'B')
        self.assertEqual(checks['links']['2.1.width']['origin'],'A')
        self.assertEqual(checks['links']['2.1.width']['to'],'B')
        near,far = checks['distances']
        self.assertEqual(near['terms'],{'2.1':1,'2.1.width':-1})
        self.assertEqual(near['limits'],['5.93','6.07'])
        self.assertEqual(far['terms'],{'2.1':1})
        self.assertEqual(far['limits'],['9.98','10.02'])
        self.assertNotIn('2.1.width',result['operations'][2]['axial_history']['distances'][1]['terms'])

    def test_driving_the_other_wall_fails_even_if_the_nominal_shape_is_the_same(self):
        width = cut('A','B',3.95,4.05)
        right = data(cut('R','B',9.98,10.02),width,ref('R','A',6),op='G1',plan=locate_far())
        self.assertEqual(recheck(right)['status'],'review_only')
        wrong = data(cut('R','A',5.93,6.07),width,op='G1',plan=locate_far())
        r = recheck(wrong)
        self.assertEqual(r['status'],'hold')
        self.assertEqual([(m['origin'],m['to']) for m in r['missing']],[('R','B')])
        self.assertEqual(r['unresolved'],[1])
        item = r['items'][0]
        self.assertEqual(item['issues'],['wrong_groove_flank'])
        wall = item['flank']
        self.assertEqual(wall['required']['to'],'B')
        self.assertEqual(wall['implied_mm'],['9.88','10.12'])
        self.assertEqual((wall['below_mm'],wall['above_mm']),('0.1','0.1'))
        self.assertFalse(wall['contained'])

    def test_reverse_subtraction_uses_the_printed_width_with_both_signs(self):
        r = data(cut('R','B',9.96,10.04),cut('A','B',3.98,4.01),op='G1',plan=route())
        effect = recheck(r)['items'][0]['flank']
        self.assertEqual(effect['required']['to'],'A')
        self.assertEqual(effect['implied_mm'],['5.95','6.06'])
        self.assertEqual((effect['below_mm'],effect['above_mm']),('0.03','0.04'))
        r['items'][0] = cut('R','B',10,10)
        effect = recheck(r)['items'][0]['flank']
        self.assertTrue(effect['contained'])
        self.assertEqual(effect['below_mm'],'0')
        self.assertEqual(recheck(r)['status'],'hold')
        r['items'].append(r['items'][1])
        self.assertNotIn('implied_mm',recheck(r)['items'][0]['flank'])
        del r['items'][1:]
        self.assertNotIn('implied_mm',recheck(r)['items'][0]['flank'])

    def test_real_axis_sign_is_independent_of_rotation_and_view_mirror(self):
        old,new = models()[1:3]
        for near,far,start,size in (('A','B','R',10),('B','A','S',17),('B','A','L',36.5)):
            d = route()
            d['operations'][1]['steps'][0].update(near=near,far=far,to=far,size=[size,size],**{'from':start})
            proof = stage(d,'G1',old,new,same_frame=True)
            self.assertEqual(proof['status'],'review_only',proof.get('reason'))
            for front,up in product(('+Y','-Y'),('+X','-X','+Z','-Z')):
                mat,visible = screen(proof,front,up)
                first,width = readback(proof,'F',mat,visible)['axial_paths']
                self.assertEqual((first['origin'],first['to']),(start,far))
                self.assertEqual((width['origin'],width['to']),(near,far))
                self.assertAlmostEqual(first['paper_delta_mm']/width['paper_delta_mm'],size/4.)

    def test_locating_both_grooves_from_fresh_flanks(self):
        scans = models()
        for origin,length in (('A',13),('B',9)):
            job = combined()
            first,second,third = job['operations'][1]['steps']
            first.update(to='B',size=[9.98,10.02])
            second.update(to='D',size=[length-.02,length+.02],**{'from':origin})
            third.update(to='F',size=[12.98,13.02])
            res = sequence(job,[scans[k] for k in (0,1,4,5)],same_frame=True)
            self.assertEqual(res['status'],'review_only',res.get('reason'))
            current = res['operations'][1]
            row = current['axial_history']['links']['2.2']
            self.assertEqual((row['origin'],row['origin_state'],row['to']),(origin,2,'D'))
            self.assertEqual(current['grip']['checks'][-1]['stop'],'F')

    def test_permitted_location_is_not_interchangeable_with_a_width_limit(self):
        spec = locate_far()
        before = models()[1]
        for b,a,issue in [(32.5,36.54,None),(32.46,36.5,'槽定位 R 到 B'),
                          (32.5,36.56,'槽宽 A 到 B')]:
            after = bar((0,19.5,b,a,42.5),[27,20,16,20])
            report = stage(spec,'G1',before,after,same_frame=True)
            if issue:
                self.assertEqual(report['status'],'hold')
                self.assertIn(issue,report['reason'])
            else:
                self.assertEqual(report['status'],'review_only',report.get('reason'))

    def test_target_must_exist_on_this_groove_and_leave_two_lands(self):
        for patch in (dict(to='R'),dict(to='C'),dict(to='neck'),dict(to=''),dict(to=None),
                      dict(size=[3.95,4.05])):
            req = locate_far()
            req['operations'][1]['steps'][0].update(patch)
            self.assertEqual(review(req)['failed'],'G1')
        a = route()
        a['operations'][1]['steps'][0]['to']='A'
        seq = sequence(a,models(),same_frame=True)
        other = sequence(route(),models(),same_frame=True)
        self.assertEqual(seq['operations'][1]['axial_history'],other['operations'][1]['axial_history'])
