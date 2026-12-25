"""Real-size synthetic pitches, independent of any customer model."""
from types import SimpleNamespace as NS
import unittest
from math import pi,cos,sin,dist
from pitch_space import arrange_wizard, _room
from sheet_layout import overlap


def task(pitches,limits=(12,12,388,344),blocked=(),rim=56.,s=1.,calls=True):
    edges={}
    def hole(x,y,d):
        j=len(edges)
        tip=[x+d*s/2,y,0.]
        edges[j]=[j,'c',x,y,d,360.,0.,tip,tip,[(x-180)/s,(y-160)/s,0.]]
        return j
    hole(180.,160.,rim*2.)
    hole(180.,160.,38.)
    openings=[]
    grouped=[]
    rows=[]
    for r,rot,d in pitches:
        ids=[]
        for j in range(4):
            a=rot*pi/180+j*pi*.5
            i=hole(180+r*s*cos(a),160+r*s*sin(a),d)
            ids.append(i)
            openings.append(dict(edge=i,operation=d))
        rows.append(dict(view='F',center=[180.,160.],diameter=2*r,members=ids,even=True))
        if calls:grouped.append(dict(view='F',value=d,center=edges[ids[0]][2:4],rows=['4-M8']))
    data=NS(G={'F':edges},views={'F':dict(outline=(108,88,252,232),scale=s)})
    issues=[]
    arrange_wizard(rows,grouped,data,{'F':openings},[],limits,issues,blocked)
    return rows,grouped,issues,data


class PitchSpace(unittest.TestCase):
    def test_clear_boss_and_real_inner_outer_references(self):
        rows,labels,issues,data=task([(38,45,6),(46,0,10)])
        self.assertFalse(issues)
        self.assertEqual([len(p['clocking']) for p in rows],[1,0])
        spec,=rows[0]['clocking']
        self.assertGreaterEqual(spec['radius'],62.)
        self.assertIn(spec['edges'][0],rows[1]['members'])
        self.assertIn(spec['edges'][1],rows[0]['members'])
        self.assertAlmostEqual(spec['span'],pi/4)
        boxes=[]
        from leader_space import label
        for p in [*rows,*labels]:
            x,y=p['xy']
            w,b,t=label(p['rows'])
            box=(x-w/2,y-b,x+w/2,y+t)
            for r in (38,46,56):
                self.assertTrue(_room(box,[180,160],r))
            self.assertFalse(any(overlap(box,z) for z in boxes))
            boxes.append(box)

    def test_reposition_tight_clocking_at_two_scales(self):
        for scale in (.5,1.):
            rows,_,issues,_=task([(41,25,10)],s=scale)
            self.assertFalse(issues)
            p=rows[0]['clocking'][0]
            a=p['start']+.5*p['span']
            r=p['radius']
            x=180+r*cos(a)
            y=160+r*sin(a)
            again,_,issues,_=task([(41,25,10)],s=scale,blocked=[(x-4,y-2,x+4,y+2)])
            self.assertFalse(issues)
            q=again[0]['clocking'][0]
            self.assertAlmostEqual(q['span'],p['span'])
            self.assertGreater(abs(q['radius']-r),4.)
            self.assertEqual(q['edges'],p['edges'])

    def test_overlapping_angle_intervals_do_not_share_lane(self):
        rows,_,issues,_=task([(30,35,4),(44,18,8)])
        self.assertFalse(issues)
        a,b=[p['clocking'][0]for p in rows]
        self.assertGreaterEqual(abs(a['radius']-b['radius']),6.)
        self.assertAlmostEqual(a['span'],35*pi/180)
        self.assertAlmostEqual(b['span'],18*pi/180)

    def test_unplaceable_circle_reported_instead_of_marked_complete(self):
        rows,_,issues,_=task([(45,0,6)],blocked=[(5.,5.,390.,350.)],calls=False)
        self.assertFalse(rows)
        self.assertTrue(any('空白' in r[0] for r in issues))
