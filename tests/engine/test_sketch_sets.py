"""Use generated crops only. Keep exam pages out of the repository."""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import json

READER=all(find_spec(name) for name in ('cv2','numpy','PIL'))


def crop(first=False):
    import numpy as np
    import cv2
    paper=np.full((419,527),255,'uint8')
    f=30 if first else 249
    u=209 if first else 25
    for x,y,w,h in [(26,f,244,132),(319,f,173,132),(26,u,244,173)]:
        cv2.rectangle(paper,(x,y),(x+w,y+h),0,3)
        cv2.line(paper,(x,y+h),(x+w,y),0,3)
    return paper


def ramp():
    """Triangular extrusion with a short, lowered front half."""
    import cv2
    import numpy as np
    page=np.full((425,517),255,'uint8')
    def draw(x,y,seq):
        for a,b in zip(seq,seq[1:]):
            cv2.line(page,(a[0]+x,y-a[1]),(b[0]+x,y-b[1]),0,3)
    draw(35,392,[(0,0),(120,160),(240,0),(0,0)])
    draw(35,392,[(60,80),(180,80)])
    draw(316,392,[(0,0),(0,80),(72,80),(72,160),(156,160),(156,0),(0,0)])
    draw(35,183,[(0,0),(240,0),(240,156),(0,156),(0,0)])
    draw(35,183,[(60,0),(60,72),(180,72),(180,0)])
    draw(35,183,[(120,72),(120,156)])
    return page


def stairs(warp=4):
    import cv2
    import numpy as np
    page=np.full((590,609),255,'uint8')
    def plot(pts):
        for a,b in zip(pts,pts[1:]):cv2.line(page,a,b,0,5)
    plot([(30,190),(330,190),(330,28),(30,28),(30,190)])
    for x in (130,230):plot([(x,28),(x,190)])
    plot([(30,540),(330,540),(330,440),(230,440),(230,340),
          (130+warp,340),(130+warp,240),(30,240),(30,540)])
    plot([(378,540),(540,540),(540,240),(378,240),(378,540)])
    for y in (440,340):plot([(378,y),(540,y)])
    return page


@skipUnless(READER,'optional exercise image libraries')
class Reader(TestCase):
    def test_recover_acute_junction_only_from_continuous_ink(self):
        import numpy as np
        from sketch_scan import _follow
        mask=np.zeros((54,125),'uint8')
        mask[24:31,17:78]=1
        mask[24:31,84:]=1
        p=_follow(mask,np.array([64.,27.]),np.array([1.,0.]),np.array([0.,1.]),7.)
        self.assertEqual(p.tolist(),[77.,27.])

    @skipUnless(find_spec('OCP'),'optional OCP')
    def test_grid_regularization_is_conditional_and_never_votes_for_an_answer(self):
        from projection_sets import solve
        from sketch_sets import equal_spacing
        from PIL import Image
        q=dict(image='steps.png',layout=[['a']],method='third')
        with TemporaryDirectory() as folder:
            def run(x):
                Image.fromarray(stairs(x)).save(Path(folder)/q['image'])
                return solve(q,folder=folder,sheet=True)
            plain,_=run(0)
            self.assertEqual(plain['witnessed'],['a'])
            out,drawing=run(4)
            self.assertEqual(out['conditional'],['a'])
            self.assertEqual(out['witnessed'],[])
            self.assertEqual(out['review'],['a'])
            self.assertEqual(out['state'],'review')
            self.assertIn('check-station',drawing)
            row=out['sets']['a']
            self.assertGreater(row['conditional']['raw'][0]['error_length_px'],0)
            self.assertNotIn('proofs',row)
            data=row['reading']
            self.assertEqual(data['misaligned']['axis'],'x')
            self.assertGreater(data['pitch_trial']['max_move_px'],3)
            before=deepcopy(data['observed'])
            self.assertIsNotNone(equal_spacing(data))
            self.assertEqual(data['observed'],before)
            far,_=run(9)
            self.assertFalse(far.get('conditional'))
            self.assertEqual(far['review'],['a'])
            self.assertIsNone(equal_spacing(far['sets']['a']['reading']))

    def test_opposite_sides_and_inverted_pair_are_not_interchangeable(self):
        from sketch_scan import review
        page=crop()
        d=review(page,method='third')
        self.assertEqual(d['state'],'traced',d['issues'])
        self.assertEqual(set(d['observations']['given']),{'F','R','U'})
        self.assertGreater(min(p[1] for l in d['observations']['given']['U']['visible'] for p in l),-1)
        self.assertEqual(review(page)['state'],'review')
        top=review(page[:,:295],method='third',pair='FU')
        self.assertEqual(top['observations']['output'],['R'])
        self.assertEqual(review(page[218:],method='third',pair='FR')['observations']['output'],['U'])
        self.assertEqual(review(page[218:],method='third',pair='FL')['state'],'review')
        old=review(crop(first=True))
        self.assertEqual(old['state'],'traced')
        self.assertIn('L',old['registration'])

    def test_station_fit_keeps_raw_signed_irregular_positions(self):
        from sketch_sets import register
        obs={v:dict(visible=[[[o,0.],[v1,77.]],[[v1,77.],[101.,0.]],
                              [[101.,0.],[245.,77.]]],hidden=[])
             for v,o,v1 in (('F',0.,50.7),('U',0.,50.2))}
        before=deepcopy(obs)
        given,info=register(obs,4)
        self.assertEqual(obs,before)
        self.assertEqual(info['axes']['x']['stations_px'],[0.,50.5,101.,245.])
        self.assertEqual(given['F']['visible'][0][1][0],50.5)
        self.assertLess(info['max_move_px'],.4)
        obs['F']['visible'][1][0][0]=53.
        with self.assertRaises(ValueError):register(obs,4)

    def test_crop_layout_is_explicit_and_never_uses_solutions(self):
        from sketch_sets import scan
        q=dict(image='input.png',layout=[['a']],method='third')
        for edit in [dict(image='../outer.png'),dict(answer='A'),dict(method=None),
                     dict(layout=[['A','A']]),dict(sets={}),dict(epsilon=6)]:
            with self.assertRaises(ValueError):scan(dict(q,**edit),'.')

    @skipUnless(find_spec('OCP'),'optional OCP')
    def test_board_and_preserved_source_coordinates(self):
        from projection_sets import solve
        from sketch_sets import scan
        from PIL import Image
        import numpy as np
        import cv2
        q=dict(image='本地.png',layout=[['a','b'],['c','d']],method='third',expect='one_invalid')
        with TemporaryDirectory() as path:
            def run(image,job=q):
                Image.fromarray(image).save(Path(path)/q['image'])
                return solve(job,folder=path)
            page=np.tile(crop(),(2,2))
            out,_=run(page)
            self.assertEqual(out['witnessed'],list('abcd'),out['review'])
            self.assertEqual(out['state'],'question_conflict')
            row=out['sets']['d']
            self.assertGreater(row['reading']['registration']['U']['origin'][0],527)
            self.assertGreater(row['reading']['registration']['F']['origin'][1],419)
            self.assertGreater(row['reading']['raw_checks']['matched'],0)
            self.assertIn('volume_px3',row['proofs'][0])
            self.assertNotIn('volume_mm3',json.dumps(out,allow_nan=False))
            # Lost grouping holds every item. Unread inner geometry only holds its group.
            self.assertEqual(run(page,dict(q,layout=[['a','b']]))[0]['review'],['a','b'])
            cv2.circle(page,(527+81,419+97),19,0,3)
            d,_=run(page)
            self.assertEqual(d['review'],['d'])
            self.assertNotIn('hold',d)
            self.assertEqual(d['state'],'review')
            s=scan(q,path)
            self.assertTrue(s['d']['issues'])

    @skipUnless(find_spec('OCP'),'optional OCP')
    def test_original_observations_can_reject_a_fitted_solid(self):
        from sketch_sets import recheck
        from projection_witnesses import search
        from view_envelope import prepare
        from sketch_scan import review
        rows=review(crop(),method='third')['observations']['given']
        from sketch_sets import register
        fitted,_=register(rows,5.)
        fits=search(prepare(fitted,.001)[0],.001)
        self.assertTrue(fits)
        job=dict(observed=rows,fit=dict(residual_tolerance_px=.9))
        self.assertTrue(recheck(fits,job))
        rows['F']['hidden'].append([[42.,0.],[42.,130.]])
        self.assertFalse(recheck(fits,job))

    @skipUnless(find_spec('OCP'),'optional OCP')
    def test_triangle_without_vertical_sides_and_mark_just_the_suspect_edge(self):
        from xml.etree import ElementTree
        import cv2
        import numpy as np
        from PIL import Image
        from projection_sets import solve,_try_envelope
        a=ramp()
        b=a.copy()
        cv2.line(b,(95,183),(215,111),0,3)
        q=dict(image='ramps.png',layout=[['plain','changed']],method='third',expect='one_valid')
        with TemporaryDirectory() as folder:
            Image.fromarray(np.hstack([a,b])).save(Path(folder)/q['image'])
            report,svg=solve(q,folder=folder,sheet=True)
        doc=ElementTree.fromstring(svg)
        self.assertIn('投影交集试算',list(doc.itertext()))
        self.assertEqual(report['witnessed'],['plain'])
        self.assertEqual(report['review'],['changed'])
        self.assertEqual(report['state'],'review')
        r=report['sets']['changed']['reading']['envelope_trial']
        marks=r['source_marks']
        self.assertEqual(len(marks),1)
        self.assertEqual(marks[0]['view'],'U')
        self.assertEqual(marks[0]['candidate'],'missing')
        self.assertAlmostEqual(min(p[0] for p in marks[0]['ends']),a.shape[1]+95,delta=2)
        self.assertEqual(set(r['projected']),{'U'})
        rd=report['sets']['plain']['reading']
        self.assertTrue(_try_envelope(rd['given'],.001,rd))
        self.assertTrue(rd['raw_checks']['envelope_matched'])
        self.assertNotIn('envelope_trial',rd)
