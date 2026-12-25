"""Keep direct wall requirements on the exposed part of a specific turning."""
import unittest
from copy import deepcopy
from math import pi
from test_turning import blank
from shop_actions import prepare, preflight
from association_guard import AssociationError
import journal_controls as jc


def trial(flip=False,length=23.):
    data,scan,tasks,_=blank(flip=flip,lengths=(length,12.,32.))
    tasks[1]['id']='main'
    key=tasks[0]['face']
    tasks+=[dict(kind='datum',label='A',dimension='main'),
            dict(kind='finish',ra=1.6,face=key,process=dict(ra_rule='max')),
            dict(kind='gtol',feature='surface',frames=[['SRUN','0.03','A']],face=key)]
    return data,scan,tasks


def wall(ref):
    return ['silhouette',3001,*ref['line'],[],['face',4002,ref['area'],ref['bounds'],
                                              [i/1000 for i in ref['params']]]]


class WallControls(unittest.TestCase):
    def test_measure_and_mark_in_one_view(self):
        for flip in (False,True):
            data,scan,ops=trial(flip)
            rows=prepare(data,scan,ops)
            preflight(data,scan,rows)
            one,two=rows[-2:]
            self.assertTrue(all(isinstance(r,jc.WallMark) for r in (one,two)))
            self.assertEqual([one['kind'],two['kind']],['finish','gtol'])
            self.assertEqual(4,one.ref['face'])
            self.assertEqual(one['view'],rows[0]['view'])
            self.assertEqual(one['pick'],one['xy'])
            self.assertEqual(one.ref['angle'],pi if one.ref['normal']==-1 else 0.)
            self.assertEqual(two['pick'][1],288.+12.*two.ref['normal'])
            self.assertTrue(jc._same(wall(one.ref),one.ref))
            other=deepcopy(wall(one.ref))
            other[2][2]+=.1
            self.assertFalse(jc._same(other,one.ref))
            other=deepcopy(wall(one.ref))
            other[-1][3][-1]+=2.
            self.assertFalse(jc._same(other,one.ref))

    def test_only_visible_length_and_plane_of_the_rim(self):
        data,scan,jobs=trial(length=52.)
        finish=jobs[-2]
        def via(a,b):
            return prepare(data,scan,[finish],wall_source=lambda view:{4:[(a,b)]})[0]
        r=via([0.,12.,3.],[0.,12.,17.])
        self.assertEqual(r.ref['limits'],[123.,137.])
        self.assertTrue(123.<r['pick'][0]<137.)
        self.assertEqual(r['pick'][1],300.)
        for b in ([0.,12.,54.],[.02,12.,17.],[0.,-12.,18.],[0.,12.,4.]):
            with self.assertRaises(AssociationError):
                via([0.,12.,3.],b)
        with self.assertRaises(AssociationError):
            prepare(data,scan,[finish],wall_source=lambda view:{6:[]})

    def test_fill_only_the_missing_side_and_validate_the_new_span(self):
        data,scan,jobs=trial(length=52.)
        done=[]
        def part(k):
            return {4:[([0.,-12.,0.],[0.,-12.,23.])]}
        def query(k,j,full):
            done.append((k,j,full['normal']))
            return [0.,12.,4.],[0.,12.,20.]
        part.supplement=query
        pick=prepare(data,scan,[jobs[-2]],wall_source=part)[0]
        self.assertEqual(done,[('L',4,1)])
        self.assertEqual(pick.ref['limits'],[124.,140.])
        part.supplement=lambda k,j,g:([1.,12.,1.],[1.,12.,19.])
        pick=prepare(data,scan,[jobs[-2]],wall_source=part)[0]
        self.assertEqual(pick.ref['angle'],pi)

    def test_unconfirmed_and_duplicate_requirements(self):
        data,scan,jobs=trial()
        finish,runout=jobs[-2:]
        for ops in ([finish,finish],[runout,runout],[dict(finish,xy=[2.,3.])],
                    [dict(runout,frames=[['FLAT','0.02',[]]])],
                    [dict(finish,process=dict(method='grind'))]):
            with self.assertRaises((ValueError,AssociationError)):
                prepare(data,scan,ops)
        with self.assertRaises(AssociationError):
            prepare(data,scan,[finish],auto_ra={4:3.2})
        scan.faces[4]['shop_stock']=True
        with self.assertRaises(AssociationError):
            prepare(data,scan,[finish])

    def test_no_leader_or_moved_tip_on_a_different_face(self):
        data,scan,jobs=trial()
        r=prepare(data,scan,[jobs[-1]])[-1]
        ref=r.ref
        x,y=r['pick']
        l,t=r['xy']
        b=t-7.
        right=l+24.
        xx=l if x<l else right
        lead=[xx/1e3,(t-3.5)/1e3,0.,x/1e3,(t-3.5)/1e3,0.,x/1e3,y/1e3,0.]
        lines=[[[i,b],[i,t]] for i in (l,right)]
        row=dict(position=[l,t],targets=[wall(ref)],frames=r['frames'],leaders=[lead],lines=lines)
        link=dict(kind=5,wall=ref,frames=r['frames'])
        jc.verify(row,link)
        bad=list(lead)
        bad[-6]+=.001
        for delta in [dict(leaders=[bad]),dict(leaders=[]),dict(lines=lines[:1]),
                      dict(position=[l+4.,t]),dict(lines=[[[l,t],[right,t]]])]:
            with self.assertRaises((AssociationError,ValueError)):
                jc.verify(dict(row,**delta),link)

    def test_silhouette_scale_is_local_to_the_view(self):
        # Both magnified and reduced views must preserve the sheet origin.
        raw=[0.,0.,0.,0.,-1.,2.,-1.,0.,2.,-.03,-.012,0.,.015,-.012,0.]
        for scale,ends in [(2/3,[[170.,102.],[200.,102.]]),(2.,[[130.,86.],[220.,86.]])]:
            lines=jc._segments_on_paper(raw,[.19,.11],scale)
            self.assertTrue(jc._unique_display(lines,dict(paper=ends)))
            self.assertFalse(jc._unique_display(lines,dict(paper=[[160.,98.],[205.,98.]])))
        for bad in [0.,-1.,float('nan'),float('inf')]:
            self.assertEqual(jc._segments_on_paper(raw,[.19,.11],bad),[])

    def test_display_crosscheck_uses_whole_segments(self):
        rail=dict(paper=[[110.,187.],[165.,187.]])
        line=[0.,0.,0.,0.,-1.,2.,-1.,0.,2.,.065,-.013,0.,.01,-.013,0.]
        arc=[1.,12.]+[0.]*12+line[2:]
        def read(values):
            return jc._segments_on_paper(values,[.1,.2])
        self.assertTrue(jc._unique_display(read(arc+line),rail))
        self.assertFalse(jc._unique_display(read(arc),rail))
        self.assertFalse(jc._unique_display(read(line*2),rail))
        self.assertFalse(jc._unique_display(read(line[:3]+[2.]+line[4:]),rail))
        self.assertFalse(jc._unique_display(read(line[:-3]+[.014,-.013,0.]),rail))
        for row in (line[:-1],arc+[0.],line+[1.,-2.]+[0.]*12):
            self.assertEqual(read(row),[])
        class Interrupted:
            def GetClosestPointOn(self,x,y,z):
                return (x,y+.001 if .004<x<.006 else y,z)
        self.assertFalse(jc._on_face(Interrupted(),dict(line=[[0.,0.,0.],[10.,0.,0.]])))
        self.assertTrue(jc._on_face(Interrupted(),dict(line=[[7.,0.,0.],[10.,0.,0.]])))
