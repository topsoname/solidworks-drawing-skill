"""The geometry-to-report path must also work without OCP or SOLIDWORKS."""
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from test_solid_bores import part
import step_preflight as st


def stepped():
    model=part([(8,22,7,0,1),(4,7,0,1,2)],[(22,1,1500),(7,1,pi*48),(0,-1,1500)])
    model['faces'][1]['code'][2]=[-8,-8,7,8,8,7]
    return dict(model,source_unit='millimetre',volume_mm3=45500.,span=[84.,60.,22.])


class StepSummary(TestCase):
    def test_stages_keep_shoulder_not_through_depth(self):
        m=stepped()
        public=st.assess(m)
        self.assertEqual(public['bore_profiles'],{'stepped_through':1})
        self.assertNotIn('geometry',public)
        self.assertNotIn('45500',str(public))
        self.assertFalse(public['native_bindings'])
        data=st.assess(m,details=True)['geometry']
        bore,=data['profiles']
        self.assertEqual(bore['stages'],[dict(diameter=16,end='shoulder',cylinder_end_mm=15.),
                                         dict(diameter=8,end='open')])
        self.assertNotIn('targets',data)
        self.assertNotIn('face_key',str(data))
        self.assertNotIn('proposed_actions',str(data))

    def test_uncertain_not_silently_accepted(self):
        m=stepped()
        m['bores']={}
        result=st.assess(m,details=True)
        self.assertEqual(result['ambiguous_count'],2)
        self.assertTrue(all(r['kind']=='uncertain' and not r['stages']
                            for r in result['geometry']['profiles']))

    def test_private_batch_and_missing_dependency(self):
        items=['secret-name.step','alpha.stp','beta.stp']
        with mock.patch.object(st,'geometry',side_effect=[ValueError(items[0]),stepped(),ImportError()]):
            result=st.inspect_files(items)
        self.assertEqual([x['index'] for x in result],[1,2,3])
        self.assertEqual(['error' in x for x in result],[True,False,True])
        self.assertNotIn(items[0],str(result))
        self.assertIn('OCP',result[2]['error'])
        with self.assertRaises(ValueError):
            st.geometry('not-a-step.SLDPRT')


# Run additionally when the optional kernel is available. Nothing is checked in.
try:
    from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
    from OCP.TopoDS import TopoDS_Compound
    from OCP.BRep import BRep_Builder
    from OCP.OCP.collections import Sequence_TCollection_AsciiString
except ImportError:
    pass
else:
    class KernelUnits(TestCase):
        def test_actual_step_unit_scale_and_body_count(self):
            def cut(body,r,z,h):
                ax=gp_Ax2(gp_Pnt(10.,10.,z),gp_Dir(0.,0.,1.))
                tool=BRepPrimAPI_MakeCylinder(ax,r,h).Shape()
                return BRepAlgoAPI_Cut(body,tool).Shape()
            def save(body,path):
                writer=STEPControl_Writer()
                writer.Transfer(body,STEPControl_AsIs)
                writer.Write(str(path))
                return path.read_bytes()
            b=BRepPrimAPI_MakeBox(24.,20.,16.).Shape()
            b=cut(cut(b,2.,-2.,20.),5.,11.,6.)
            with TemporaryDirectory() as folder:
                file=Path(folder)/'同轴.step'
                data=save(b,file)
                self.assertIn(b'.MILLI.,.METRE.',data)
                for u,q in [(b'.MILLI.',1),(b'.CENTI.',10),(b'$',1000)]:
                    file.write_bytes(data.replace(b'.MILLI.,.METRE.',u+b',.METRE.'))
                    item=st.assess(st.geometry(file),details=True)['geometry']
                    self.assertEqual(item['span'],[24*q,20*q,16*q])
                    p,=item['profiles']
                    self.assertEqual(p['kind'],'stepped_through')
                    self.assertEqual(p['stages'][0]['cylinder_end_mm'],5*q)
                builder=BRep_Builder()
                both=TopoDS_Compound()
                builder.MakeCompound(both)
                builder.Add(both,b)
                builder.Add(both,BRepPrimAPI_MakeBox(gp_Pnt(45.,0.,0.),4.,4.,4.).Shape())
                save(both,file)
                with self.assertRaises(ValueError):
                    st.geometry(file)
