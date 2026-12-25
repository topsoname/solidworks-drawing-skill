"""New dimensions on true projected rims, including separate equal diameters."""
from types import SimpleNamespace as NS
import unittest
from math import pi, tau
from copy import deepcopy

from shop_rules import face_key
from shop_actions import prepare, preflight
from association_guard import AssociationError
import turning
from bore_actions import readback


def blank(lengths=(23.,12.,32.),diameters=(24.,36.,24.),flip=False):
    z=0.
    n=1 if not flip else -1
    mat=[0.,0.,-n,0.,1.,0.,n,0.,0.,.12,.288,0.,1.,0.,0.,0.]
    meta=dict(type=7,mat=mat,scale=1.,outline=[45.,260.,200.,310.])
    geos,adj,faces={},{},[]
    planes=[]
    stations=[0.]
    for length in lengths:stations.append(stations[-1]+length)
    for i,at in enumerate(stations):
        r=max(diameters[max(0,i-1):i+1])/2
        bounds=[-r,-r,at,r,r,at]
        direction=-1. if i==0 or (i<len(diameters) and diameters[i-1]<diameters[i]) else 1.
        face=dict(j=i,props=[0.,0.,direction],code=[4001,pi*r*r,bounds],rev=True)
        planes.append(face_key(face))
        faces.append(face)
    actions=[]
    for i,(length,d) in enumerate(zip(lengths,diameters)):
        r=d/2
        cap=z+length
        wall=len(faces)
        face=dict(j=wall,props=[0.,0.,z,0.,0.,1000.,r],rev=False,
                  code=[4002,pi*d*length,[-r,-r,z,r,r,cap]])
        faces.append(face)
        for p,t in [(i,z),(i+1,cap)]:
            j=len(geos)
            x=120.+n*t
            geos[j]=[j,'c',x,288.,d,360.,0.,[x,288.,-r],[x,288.,-r],[0.,0.,t]]
            adj[j]=[p,wall]
        actions.append(dict(kind='journal',face=face_key(face)))
        z=cap
    return NS(G={'L':geos},A={'L':adj},views={'L':meta}),NS(faces=faces),actions,planes


class Turning(unittest.TestCase):
    def test_equal_sizes_are_separate_walls_and_use_linear_tool(self):
        for flip in (False,True):
            data,scan,jobs,planes=blank(flip=flip)
            jobs[0]['spec']=dict(pair=dict(nominal=24.,hole=dict(fit='H7',limits=[0.,.021]),
                                                        shaft=dict(fit='g6',limits=[-.020,-.007])))
            rows=prepare(data,scan,jobs)
            self.assertEqual([x['value'] for x in rows],[24.,36.,24.])
            self.assertEqual([x['axis'] for x in rows],['v']*3)
            self.assertEqual([x['proof']['face'] for x in rows],[4,5,6])
            self.assertEqual(rows[0]['spec']['fit'],'g6')
            self.assertNotIn('fit',rows[-1]['spec'])
            self.assertEqual(len(preflight(data,scan,rows)),3)
            for q in rows:self.assertAlmostEqual(q['xy'][1],288.)

    def test_keep_both_shoulder_dimensions_and_overall_but_catch_closure(self):
        data,scan,jobs,p=blank()
        def span(i,j):return dict(kind='shaft_length',faces=[p[i],p[j]])
        jobs.extend([span(1,0),span(2,3),span(0,3)])
        result=prepare(data,scan,jobs)
        preflight(data,scan,result)
        self.assertEqual([q['value'] for q in result[-3:]],[23.,32.,67.])
        self.assertEqual(result[-3]['xy'][1],result[-2]['xy'][1])
        self.assertLess(result[-1]['xy'][1],result[-2]['xy'][1])
        jobs.append(span(1,2))
        with self.assertRaises(AssociationError):
            preflight(data,scan,prepare(data,scan,jobs))
        jobs[-1]['spec']=dict(reference=True)
        preflight(data,scan,prepare(data,scan,jobs))

    def test_invalid_station_projection_and_doubled_diameter_are_rejected(self):
        data,scan,jobs,p=blank()
        with self.assertRaises(AssociationError):prepare(data,scan,[dict(jobs[0],value=48.)])
        with self.assertRaises(AssociationError):prepare(data,scan,jobs+[jobs[0]])
        g=data.G['L'][0]
        edge=dict(faces=[p[0],jobs[0]['face']],center=g[9],diameter=24.)
        old=dict(kind='size',edges=[edge],view='L',axis='d',value=24.,xy=[90.,288.])
        with self.assertRaises(AssociationError):preflight(data,scan,[old])
        g[6]=2.
        data.G['L'][1][5]=180.
        with self.assertRaises(AssociationError):prepare(data,scan,jobs)
        data,scan,jobs,p=blank()
        scan.faces[4]['shop_stock']=True
        with self.assertRaises(AssociationError):prepare(data,scan,jobs)

    def test_trimmed_rim_requires_both_witnesses_even_if_nominal_circle_agrees(self):
        d,s,a,p=blank()
        g=d.G['L'][5]
        del d.G['L'][4]
        angle=240.
        g[5]=angle
        h=6*3**.5
        g[7:9]=[[187.,288.-h,-6.],[187.,288.+h,-6.]]
        t,=prepare(d,s,[a[-1]])
        self.assertEqual(t['value'],24.)
        self.assertEqual(t['proof']['sweep'],angle)
        c=t['proof']
        e=['circle',c['center'],[0.,0.,1.],12.,angle*pi/180,*c['ends']]
        dim=dict(type=2,axis='v',hole=False,fields=['<MOD-DIAM>'],value=.024)
        row=dict(kind=4,dimension=dim,targets=[['edge',e,[['face',4002,0.,c['bounds']]]]])
        turning.readback(row,c)
        e[5]=[10,10,67.]
        with self.assertRaises(AssociationError):turning.readback(row,c)
        # Rotate the missing cap onto a diameter extremum.
        g[7:9]=[[187.,294.,-h],[187.,294.,h]]
        with self.assertRaises(AssociationError):prepare(d,s,[a[-1]])
        length=dict(kind='shaft_length',faces=[p[0],p[-1]])
        self.assertAlmostEqual(prepare(d,s,[length])[0]['value'],67.)
        g[7][0]+=2
        with self.assertRaises(AssociationError):prepare(d,s,[length])

    def test_revolved_shaft_centerline_keeps_opposed_generators(self):
        from shaft_centers import generators
        from turret_sw_centers import verify_plans
        d,s,a,p=blank()
        row,=turning.axis_members(d,s,dict(kind='shaft_axis',view='L',faces=[a[0]['face']]))
        f=s.faces[4]
        refs=generators(row,d.views['L']['mat'],f)
        self.assertEqual(len(refs),2)
        surf=['face',4002,f['code'][1],f['code'][2],[v/1000 for v in f['props']]]
        refs_raw=[['silhouette',3001,*r['line'][::-1],[],surf]for r in refs[::-1]]
        item=dict(row,name='CL',generators=refs,line=[118,288,145,288])
        aux=dict(kind=15,name='CL',view='testView',targets=refs_raw,
                 native_center=dict(axis=[[118,288],[145,288]]))
        args=(dict(records=[],auxiliary=[aux]),{'L':{'n':'testView'}},[item])
        self.assertEqual(verify_plans(*args),1)
        aux['targets']=[refs_raw[0],refs_raw[0]]
        with self.assertRaises(ValueError):verify_plans(*args)
        aux['targets']=refs_raw
        refs_raw[1][2]=[0,12,8]
        with self.assertRaises(ValueError):verify_plans(*args)
        aux['targets']=[surf]
        with self.assertRaises(ValueError):verify_plans(*args)


    def test_temporary_chamfer_endpoints_never_become_an_axis_receipt(self):
        from types import SimpleNamespace
        from shaft_centers import generators,matched
        from journal_controls import pickable
        d,s,a,p=blank()
        row,=turning.axis_members(d,s,dict(kind='shaft_axis',view='L',faces=[a[0]['face']]))
        f=s.faces[4]
        refs=generators(row,d.views['L']['mat'],f)
        surf=['face',4002,f['code'][1],f['code'][2],[v/1000 for v in f['props']]]
        real=[['silhouette',3001,*r['line'],[],surf] for r in refs]
        # Stale start point on an adjacent bevel. A real object must have
        # both full generators after the native insertion.
        ref=refs[0]
        stale=list(real[0])
        stale[2]=[0.,10.,-2.]
        spans=[r['paper'] for r in refs]
        face=SimpleNamespace(GetClosestPointOn=lambda *p:p)
        self.assertTrue(pickable(stale,ref,face,lambda:spans))
        self.assertFalse(matched([stale,real[1]],refs))
        self.assertTrue(matched(real,refs))
        for bad in ([],spans*2,spans[1:]):
            self.assertFalse(pickable(stale,ref,face,lambda:bad))
        self.assertFalse(pickable(stale[:-1]+[surf[:2]+[0.]+surf[3:]],ref,face,lambda:spans))
        face.GetClosestPointOn=lambda *p:None
        self.assertFalse(pickable(stale,ref,face,lambda:spans))

    def test_plane_on_chamfer_is_an_axial_witness_only(self):
        d,s,a,p=blank()
        left=s.faces[0]
        left['code'][2]=[-10,-10,0,10,10,0]
        wall=s.faces[4]
        wall['code'][2][2]=2.
        wall['code'][1]-=2*pi*24
        cone=dict(j=len(s.faces),props=[0.,0.,2.,0.,0.,-1000.,12.,250*pi],
                  code=[4003,44*pi*2**.5,[-12,-12,0,12,12,2]],rev=False)
        s.faces.append(cone)
        d.A['L'][0]=[0,cone['j']]
        g=d.G['L'][0]
        g[4]=20.
        g[7][2]=g[8][2]=-10.
        job=dict(kind='shaft_length',faces=[face_key(left),p[-1]])
        t,=prepare(d,s,[job])
        self.assertEqual(t['value'],67)
        self.assertEqual(len(preflight(d,s,[t])),1)
        with self.assertRaises(AssociationError):
            prepare(d,s,[dict(kind='journal',face=face_key(cone))])
        # At the same station a different radius is not this chamfer.
        g[4]=22.
        g[7][2]=g[8][2]=-11.
        with self.assertRaises(AssociationError):prepare(d,s,[job])

    def test_split_rims_select_by_3d_ends_and_do_not_suggest_a_diameter(self):
        d,s,a,p=blank()
        g=d.G['L'][5]
        g[5]=120.
        h=6*3**.5
        g[7:9]=[[187.,288.-h,-6.],[187.,288.+h,-6.]]
        d.G['L'][6]=list(g)
        d.G['L'][6][0]=6
        d.G['L'][6][7:9]=[[187.,288.-h,6.],[187.,288.+h,6.]]
        d.A['L'][6]=list(d.A['L'][5])
        t,=prepare(d,s,[dict(kind='shaft_length',faces=[p[0],p[-1]])])
        edges=t['edges']
        self.assertEqual(t['value'],67.)
        self.assertIn('arc_ends',edges[1])
        chosen=preflight(d,s,[t])[0][-1]
        d.G['L'][5],d.G['L'][6]=d.G['L'][6],d.G['L'][5]
        self.assertNotEqual(chosen,preflight(d,s,[t])[0][-1])
        d.G['L'][4][5]=60.
        with self.assertRaises(AssociationError):prepare(d,s,[a[-1]])

    def test_joined_segments_cover_every_journal(self):
        data,scan,jobs,_=blank()
        cmd=dict(kind='shaft_axis',view='L',faces=[j['face'] for j in jobs])
        rows=turning.axis_members(data,scan,cmd)
        self.assertEqual(len(rows),3)
        pieces=[dict(line=[155.,288.,118.,288.]),dict(line=[155.,288.,189.,288.])]
        turning.verify_range(rows,pieces)
        with self.assertRaises(AssociationError):turning.verify_range(rows,pieces[:1])
        pieces[1]['line'][0]+=1.
        with self.assertRaises(AssociationError):turning.verify_range(rows,pieces)
        pieces[1]['line']=[155.,289.,190.,289.]
        with self.assertRaises(AssociationError):turning.verify_range(rows,pieces)

    def test_reread_includes_station_axis_and_own_cylinder(self):
        data,scan,jobs,_=blank()
        request=prepare(data,scan,jobs)[0]
        link=dict(request['proof'],binding=('Side','RD1'))
        target=['edge',['circle',link['center'],[0,0,1],12.,tau],
                [['face',4002,1.,link['bounds']]]]
        row=dict(kind=4,dimension=dict(value=.024,axis='v',type=2,hole=False,fields=['<MOD-DIAM>']),
                 targets=[target])
        def verify(r):return readback({tuple(link['binding']):r},[link],[])
        verify(row)
        bad=deepcopy(row)
        bad['targets'][0][1][1][2]=35.
        with self.assertRaises(AssociationError):verify(bad)
        for overrides in [dict(type=6),dict(fields=['']),dict(value=.048),dict(axis='h')]:
            with self.assertRaises(AssociationError):
                verify(dict(row,dimension=dict(row['dimension'],**overrides)))
