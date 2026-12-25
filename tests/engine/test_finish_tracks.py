from unittest import TestCase
from test_finish_coverage import stepped
from turret_surfaces import analyze_surfaces
from finish_tracks import reaches


class Coverage(TestCase):
    def test_actual_witness_across_gaps_reset_on_a_short_visible_line(self):
        args=stepped()
        args[4]['left'].clear()
        req={823:.8,31:'0.80',32:.8}
        planned,=analyze_surfaces(*args,requirements=req)['additions']
        pos=planned['xy']
        self.assertIn(planned['edge'],(46,96))
        outside=pos[1]<118.
        self.assertEqual(planned['edge'],96 if outside else 46)
        far=176 if outside else 133
        lines=[[320.,pos[1],320.,far]]
        native=dict(n='shared',t=7,kind=1,p=[*pos,0],line=lines,targets=[planned['edge']],
                    text=[['0.8',pos[0]-3,pos[1],0,3.5,0]])
        args[4]['section'].append(native)
        row=analyze_surfaces(*args,requirements=req)
        self.assertEqual(row['coverage']['verified'],sorted(req))
        self.assertFalse(row['additions'])
        native['targets']=[46 if outside else 96]
        lines[0][-1]=118 if outside else 191
        row=analyze_surfaces(*args,requirements=req)
        self.assertEqual(row['coverage']['verified'],[823 if outside else 32])
        self.assertEqual(len(row['coverage']['outstanding']),2)

    def test_blocked_track_never_hides_uncovered_faces(self):
        args=stepped()
        args[4]['left'].clear()
        req={31:.8,32:.8}
        row=analyze_surfaces(*args,requirements=req,exclusions=[(319,166,321,168)])
        self.assertFalse(row['coverage']['verified'])
        self.assertEqual(len(row['additions']),2)
        self.assertFalse(any(len(r['faces'])>1 for r in row['additions']))

    def test_disconnected_fragment_is_not_a_shared_extension(self):
        first=[0,'l',30,20,20,20]
        last=[1,'l',70,20,90,20]
        mark={'p':[10,20], 'line':[[10,20,20,20],[70,20,78,20]]}
        self.assertFalse(reaches(mark,first,last,1))
        mark['line']+=[[60,20,40,20],[40,20,30,20],[60,20,70,20]]
        self.assertTrue(reaches(mark,first,last,1))
        mark.update(process={},line=[])
        self.assertFalse(reaches(mark,first,last,1))

    def test_post_rebuild_uses_display_extension_and_same_model_depth(self):
        from finish_tracks import receipt,verify
        from association_guard import AssociationError
        g={6:[6,'l',40,12,60,12,5,5,[15,0,5],[35,0,5]],
           8:[8,'l',10,12,25,12,5,5,[-15,0,5],[0,0,5]]}
        mark=dict(n='surface',p=[5,12,5],line=[[3,12,40,12]])
        planned=receipt('F',mark,6,[6,8],lambda k,j:j,g,'front')
        record=dict(view='front',name='surface',kind=7,position=[5,12],
                    targets=[['edge',['line',[35,0,5],[15,0,5]],[]]],lines=[[[3,12],[40,12]]])
        verify(dict(records=[record]),[planned])
        record['lines'][0][1][0]=25
        with self.assertRaises(AssociationError):verify(dict(records=[record]),[planned])
        record['lines'][0][1][0]=40
        record['targets'][0][1][1][-1]=20
        with self.assertRaises(AssociationError):verify(dict(records=[record]),[planned])

    def test_post_rebuild_branch_return_to_corner(self):
        from finish_tracks import verify
        from association_guard import AssociationError
        expected=[dict(name='surface',view='A',tips=[[71,10],[31,10]])]
        r=dict(name='surface',view='A',kind=7,targets=['E1','E2'],tips=[[31,10],[71,10]])
        verify(dict(records=[r]),expected)
        r['tips'][0][0]+=6
        with self.assertRaises(AssociationError):verify(dict(records=[r]),expected)
