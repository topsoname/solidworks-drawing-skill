from unittest import TestCase
from types import SimpleNamespace
from copy import deepcopy
from keyways import _requests, _long, recognize, suggestions
from shop_rules import face_key
from association_guard import AssociationError

try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
except ImportError:
    pass
else:
    from step_preflight import solid_geometry
    from math import pi

    def spindle(left=True,bevel=0,closed=False):
        def axis(x):return gp_Ax2(gp_Pnt(x,0,0),gp_Dir(1,0,0))
        def join(a,b):
            op=BRepAlgoAPI_Fuse(a,b)
            op.SimplifyResult()
            return op.Shape()
        a,b=(bevel,62) if left else (0,62-bevel)
        m=BRepPrimAPI_MakeCylinder(axis(a),12,b-a).Shape()
        if bevel:
            shape=(axis(0),12-bevel,12) if left else (axis(b),12,12-bevel)
            m=join(m,BRepPrimAPI_MakeCone(*shape,bevel).Shape())
        flat=36 if left else 26
        def cutter(x):
            return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,0,8),gp_Dir(0,0,1)),4,11).Shape()
        x,u=((8 if closed else -2),flat) if left else (flat,64)
        tool=join(BRepPrimAPI_MakeBox(gp_Pnt(x,-4,8),gp_Pnt(u,4,19)).Shape(),cutter(flat))
        if closed:tool=join(tool,cutter(x))
        op=BRepAlgoAPI_Cut(m,tool)
        op.SimplifyResult()
        q=solid_geometry(op.Shape(),'mm',1.)
        return SimpleNamespace(faces=q['faces'],bores=q['bores'])

    class OpenEnd(TestCase):
        def test_open_slot_both_directions_with_and_without_a_bevel(self):
            for left in (True,False):
                for ch in (0,1.5):
                    sample=spindle(left,ch)
                    keys={f['j']:face_key(f)for f in sample.faces}
                    h,=recognize(sample.faces,sample.bores)
                    public,=suggestions(sample.faces,sample.bores,keys)
                    self.assertEqual(h['mouth']['index'],0 if left else 1)
                    self.assertEqual('bevel' in public['mouth'],bool(ch))
                    self.assertEqual(public['mouth']['face'],keys[h['mouth']['face']])
                    self.assertEqual((h['length'],h['width'],h['span']),(40,8,20))
                    task=dict(kind='keyway',floor=public['floor'],carrier=public['carrier'])
                    self.assertIn('mouth',_requests([task],sample)[0])
                    with self.assertRaises(AssociationError):
                        _requests([dict(task,from_face=public['mouth']['face'])],sample)
                    for j in (h['mouth']['face'],h['walls'][0],h['floor']):
                        ff=deepcopy(sample.faces)
                        next(f for f in ff if f['j']==j)['code'][1]-=.2
                        self.assertFalse(recognize(ff,sample.bores))
                    if ch:
                        ff=deepcopy(sample.faces)
                        next(f for f in ff if f['j']==h['mouth']['bevel'])['props'][7]*=.85
                        self.assertFalse(recognize(ff,sample.bores))

        def test_missing_closed_end_does_not_make_it_open(self):
            sample=spindle(closed=True)
            h,=recognize(sample.faces,sample.bores)
            self.assertNotIn('mouth',h)
            sample.bores.pop(str(h['ends'][0]))
            self.assertFalse(recognize(sample.faces,sample.bores))

        def test_only_slot_side_of_verified_annulus_is_a_datum(self):
            sample=spindle(closed=True)
            h,=recognize(sample.faces,sample.bores)
            h.update(origin=0.,datum=9)
            face=dict(code=[4001,pi*(12*12-7*7),[0,-12,-12,0,12,12]])
            def edge(p,q):return [0,'l',0,0,0,0,0,0,[p[0],0,p[1]],[q[0],0,q[1]]]
            cuts={0:edge((4,12),(4,8)),1:edge((40,12),(40,8)),2:edge((4,8),(40,8)),
                  3:edge((0,-12),(0,-7)),4:edge((0,7),(0,12))}
            data=SimpleNamespace(views=dict(b=dict(mat=[1,0,0,0,0,-1,0,1,0],type=2)),
                G=dict(b=cuts),A=dict(b={i:[-2,-2]for i in cuts}))
            self.assertEqual(list(_long(data,h,{9:face})),[('b',[0,1],4)])
            cuts[3]=edge((0,-11),(0,-7))
            self.assertFalse(list(_long(data,h,{9:face})))
