"""Bore axes must share the actual pair selected for a diameter."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from association_guard import AssociationError
from bore_actions import axes_for,section_centers
from shop_actions import prepare
from test_bore_actions import model,CANVAS


def setup(kind):
    scan,h,data,op=model(kind)
    if kind=='through':h['section_diameter']=True
    if kind=='stepped_blind':op['depth_origin']='entry'
    rows=prepare(data,scan,[op],limits=CANVAS,profiles=[h])
    return data,rows


class ControlAxes(TestCase):
    def test_width_only(self):
        for kind,widths in [('through',[8.]),('blind',[8.]),('stepped',[16.,8.]),('stepped_blind',[16.,8.])]:
            data,rows=setup(kind)
            axes=list(axes_for(data,rows+rows))
            self.assertEqual([x['diameter'] for x in axes],widths)
            self.assertTrue(all(p[1]==150. for x in axes for p in x['axis']))
            self.assertEqual(list(axes_for(data,list(map(dict,rows)))),[])

    def test_rejects_shortened_projected_chord(self):
        data,rows=setup('through')
        data.G['a'][1][3]-=.12
        data.G['a'][1][5]-=.12
        with self.assertRaises(AssociationError):list(axes_for(data,rows))

    def test_one_axis_per_pair_keeps_earlier_marks(self):
        data,rows=setup('stepped')
        native=[NS(GetType=15,GetName='old')]
        axis=[]
        verified=[]
        b=NS(V={'a':NS(GetAnnotations=native)})
        batch=NS(b=b,verify_edge=lambda k,i:verified.append((k,i)))
        def insert(b,k,spec):
            name='real'+str(len(native))
            native.append(NS(GetType=15,GetName=name))
            spec.update(name=name,line=sum(spec['axis'],()),walls=[data.G[k][i][8:10] for i in spec['ix']])
        with patch('turret_sw_centers.insert_axis',insert):
            section_centers(batch,data,rows,axis)
            section_centers(batch,data,rows,axis)
        self.assertEqual([n.GetName for n in native],['old','real1','real2'])
        self.assertEqual(len(axis),2)
        self.assertEqual(len(verified),4)
