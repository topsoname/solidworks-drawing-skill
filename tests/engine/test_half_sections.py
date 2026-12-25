"""Symmetry, half-cut side and center marks are independent checks."""
import math
import unittest
from types import SimpleNamespace as Obj
from itertools import product

from association_guard import AssociationError
import half_sections as hs


def box():
    bounds = [10, -19, 32, 90, 11, 63]
    faces = []
    for a in range(3):
        for sign in (1, -1):
            n, b = [0, 0, 0], bounds.copy()
            n[a] = sign
            b[a] = b[a+3] = bounds[a+3 if sign > 0 else a]
            area = math.prod(b[i+3]-b[i] for i in range(3) if i != a)
            faces.append(dict(j=len(faces),props=n,code=[4001,area,b]))
    return faces


def cameras():
    x,y,z=(1,0,0),(0,1,0),(0,0,1)
    minus=lambda p:tuple(-a for a in p)
    base=dict(F=(x,y,z),B=(minus(x),y,minus(z)),R=(minus(z),y,x),L=(z,y,minus(x)),
              U=(x,minus(z),y),D=(x,z,minus(y)))
    return {k:[p for row in zip(*triple) for p in row]+[.32,.24,.02,.5,0,0,0]
            for k,triple in base.items()}


def tag(f):
    return str(f['j'])


class Symmetry(unittest.TestCase):
    def test_off_origin(self):
        ff = box()
        self.assertEqual([r['offset'] for r in hs.candidates(ff)],[50,-4,47.5])
        self.assertTrue(hs.check_plane(ff,0,49)['unmatched'])
        # An area-only change on one of the paired faces is not safe.
        ff[1]['code'][1] -= 1
        self.assertEqual(hs.check_plane(ff,0)['unmatched'],[0,1])
        # Identical boxes from two instances must not be paired by enumeration.
        ff = box()
        ff.append(dict(ff[1],j=6))
        self.assertIn(0,hs.check_plane(ff,0)['unmatched'])

    def test_partial_cylinder_and_parameter_direction(self):
        ff = box()
        ff.extend([dict(j=6,props=[34,2,0,0,0,1000,4],code=[4002,75,[30,-2,33,38,2,50]]),
                   dict(j=7,props=[66,2,40,0,0,-1000,4],code=[4002,75,[62,-2,33,70,2,50]])])
        self.assertFalse(hs.check_plane(ff,0)['unmatched'])
        ff[-1]['props'][1] *= -1
        self.assertEqual(hs.check_plane(ff,0)['unmatched'],[6,7])
        ff[-1]['code'][0]=4010
        self.assertFalse(hs.candidates(ff))

    def test_all_directions_and_halves(self):
        mats = cameras()
        for view, side in product(mats, ('left','right','top','bottom')):
            with self.subTest(view=view,side=side):
                p = hs.propose(box(),dict(view=view,side=side),mats,tag)
                base = mats[p['base']]
                a,b,c,d = p['line']
                # The first leg must be completely outside, and both outer
                # legs point the same way toward the selected cut half.
                self.assertGreater(hs.dot((b[0]-a[0],b[1]-a[1]),(d[0]-c[0],d[1]-c[1])),0)
                self.assertEqual(hs.dot((b[0]-a[0],b[1]-a[1]),(b[0]-c[0],b[1]-c[1])),0)
                def back(q,axis):
                    return sum(q[i]*hs.dot(axis,base[i:9:3]) for i in (0,1))
                self.assertAlmostEqual(back(c,p['normal']),p['through'])
                self.assertAlmostEqual(back(c,p['opening']),p['center'])
                self.assertGreater(back(b,p['normal']),hs._extents(box(),p['normal'])[1])
                self.assertGreater(back(d,p['opening']),hs._extents(box(),p['opening'])[1])

    def test_path_uses_view_transform_and_model_origin(self):
        mats=cameras()
        for view,side in product(mats,('left','right','top','bottom')):
            direct=hs.propose(box(),dict(view=view,side=side),mats,tag)
            path=direct['line'][1:]
            rule=dict(view=view,parent=direct['base'],cut_path=path)
            recovered=hs.propose(box(),rule,mats,tag)
            self.assertEqual(direct,recovered)
            reversed_rule=dict(rule,cut_path=path[::-1])
            self.assertEqual(hs.propose(box(),reversed_rule,mats,tag),direct)
            shifted=[(x+1.,y-1.) for x,y in path]
            with self.assertRaises(AssociationError):
                hs.propose(box(),dict(rule,cut_path=shifted),mats,tag)
            with self.assertRaises(AssociationError):
                hs.choice(dict(rule,side=side))

    def test_round_hub_requires_the_correct_half_on_each_depth(self):
        p=hs.propose(box(),dict(view='R',side='top'),cameras(),tag)
        def arc(x,sign):
            cy,cz=-.004,.0475
            def point(t,n=0):return (x,cy+.017*math.sin(t),cz+.017*math.cos(t))
            start=2*math.pi if sign>0 else math.pi
            curve=Obj(IsCircle=True,CircleParams=(x,cy,cz,1.,0.,0.,.017),Evaluate2=point)
            params=Obj(StartPoint=point(start),EndPoint=point(start+math.pi),
                       UMinValue=start,UMaxValue=start+math.pi)
            def on_edge(x,y,z):
                return (x,y,z) if sign*(y-cy)>0 else point(start)
            return Obj(GetCurve=curve,GetCurveParams3=params,GetClosestPointOn=on_edge)
        edges={0:[0,'c'],1:[1,'c']}
        faces={0:arc(.05,1),1:arc(.09,-1)}
        call=lambda x:x
        for i in range(2):
            trial=dict(faces)
            trial[i]=arc(.05,-1) if not i else arc(.09,1)
            with self.assertRaises(AssociationError):
                hs._valid_shape(edges,dict(p),trial,call)
        hs._valid_shape(edges,p,faces,call)
        self.assertEqual(p['arc_proof'],[[50.,-4.,47.5,17.],[90.,-4.,47.5,-17.]])
        with self.assertRaises(AssociationError):
            hs._valid_shape(edges,p,{0:faces[0],1:arc(.088,-1)},call)

    def test_true_axis_only(self):
        f = box()
        opt = dict(view='D',side='left',through='0')
        with self.assertRaises(AssociationError):
            hs.propose(f,opt,cameras(),tag)
        f.append(dict(j=6,code=[4002,63,[45,-7,32,55,3,62]],props=[50,-2,0,0,0,1000,5]))
        p = hs.propose(f,dict(opt,through='6'),cameras(),tag)
        self.assertEqual(p['through'],2)
        with self.assertRaises(AssociationError):
            hs.propose(f,dict(opt,view='F',through='6'),cameras(),tag)

    def test_same_area_different_trim(self):
        cp = Obj(StartPoint=(.01,.005,.033),EndPoint=(.01,.005,.05))
        edge = Obj(GetCurve=Obj(IsLine=True),GetCurveParams3=cp)
        f=box()
        scan=Obj(faces=f,face_at=lambda i: Obj(GetEdges=[edge]),adj=lambda e:[0,1])
        with self.assertRaises(AssociationError):
            hs.verify_borders(scan,hs.check_plane(f,0),lambda x:x)

    def test_cut_hatch_sides(self):
        p=hs.propose(box(),dict(view='D',side='left'),cameras(),tag)
        face=Obj(GetBox=[.01,-.004,.032,.05,-.004,.063],GetArea=.0003)
        v=Obj(GetFaceHatches=[Obj(Face=face,Pattern='p',Angle=0,Scale2=1,SolidFill=False)])
        self.assertEqual(len(hs._hatches(v,p,lambda x:x)),1)
        face.GetBox[3]=.051
        with self.assertRaises(AssociationError):
            hs._hatches(v,p,lambda x:x)
        face.GetBox[3]=.05
        face.GetBox[1]=face.GetBox[4]=-.003
        with self.assertRaises(AssociationError):
            hs._hatches(v,p,lambda x:x)

    def test_unverified_depth_or_new_structure(self):
        ff=box()
        ff[2]['code'][1] -= 6
        with self.assertRaises(AssociationError):
            hs.propose(ff,dict(view='D',side='right'),cameras(),tag)
        with self.assertRaises(AssociationError):
            hs.choice(dict(view='L',side='left',override=True))

    def test_mark_must_keep_original_arc_and_both_arms(self):
        m=cameras()['D']
        meta=dict(mat=m)
        arc=['circle',[0,-19,0],[0,1,0],12,math.pi/2,[12,-19,0],[0,-19,12]]
        arms=[[320,241,320,265],[320,240,309,240]]
        record=dict(native_center=dict(extensions=True,font=True,strokes=arms),targets=[['edge',arc]])
        plan=dict(arc_endpoints=[[326,240],[320,246]],divider=arms)
        hs.verify_mark(record,meta,plan)
        arc[-1]=[0,-19,-12]
        with self.assertRaises(AssociationError):
            hs.verify_mark(record,meta,plan)
        arc[-1]=[0,-19,12]
        record['native_center']['strokes']=arms[:1]
        with self.assertRaises(AssociationError):
            hs.verify_mark(record,meta,plan)

    def test_bridge_and_quadrant_cannot_replace_whole_outline(self):
        p=hs.propose(box(),dict(view='D',side='left'),cameras(),tag)
        line=lambda x,y:[0,'l',0,0,0,0,0,0,(x,y,32),(x,y,53)]
        edges={1:line(10,-4),2:line(90,-19)}
        hs._valid_shape(edges,p)
        self.assertTrue(hs._divider(line(50,-4),p))
        self.assertFalse(hs._divider(line(50.1,-4),p))
        for row in ({1:line(10,-4)},{1:line(10,-19),2:line(90,-4)}):
            with self.assertRaises(AssociationError):
                hs._valid_shape(row,p)
