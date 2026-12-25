from copy import deepcopy
from math import pi, sqrt
from unittest import TestCase
from process_printed_size import printed_sizes, read_size


def length(x=17.3,view='main',name='measure'):
    label=str(x)
    r=dict(kind=4,view=view,name=name,visible=1,targets=[['edge'],['edge']],
           dimension=dict(type=2,value=x/1000,fields=['','','',''],hole=False,precision=-2,
                          tolerance={'type':0},par=False),
           text=[[label,3.5]],placement=[[[11.,22.],0.]],font=['A',3.5],
           lines=[[[0.,0.],[x,0.]]])
    d=dict(t=4,name=name,view=view,type=2,value=x,prec=-2,prefix='',suffix='',
           dangling=False,override=False,text=[label],
           dd=dict(display=[[label,3.5,[11.,22.],0.]],font=['A',3.5],
                   arrows=[[],[]],segs=[[x,0.,0.,0.,0.,0.]]))
    return r,d


def two_views():
    a,x=length()
    b,y=length(7,'end')
    return dict(proof=dict(views=dict(main={},end={}),records=[a,b]),
                display=dict(first=x,second=y),stage='plate_blanking',units='mm')


def label(r,d,text):
    r['text'][0][0]=d['text'][0]=d['dd']['display'][0][0]=text


class PrintedSize(TestCase):
    def test_dimensions_with_same_native_name_on_distinct_views(self):
        a=two_views()
        result=printed_sizes(a)
        self.assertTrue(result['complete'])
        self.assertEqual([v['printed_mm'] for v in result['sizes']],['17.3','7'])
        a['display']['first']['view']='end'
        self.assertFalse(printed_sizes(a)['complete'])
        del a['display']['first']['view']
        self.assertFalse(printed_sizes(a)['complete'])

    def test_no_cross_match_by_value_or_position(self):
        a=two_views()
        del a['display']['second']
        self.assertIn('missing_display',[p['kind'] for p in printed_sizes(a)['checkpoints']])
        a=two_views()
        a['display']['second']=deepcopy(a['display']['first'])
        self.assertEqual('hold',printed_sizes(a)['status'])

    def test_grouped_linear_values_need_plate_context_and_actual_quantity_prefix(self):
        job=two_views()
        r=job['proof']['records'][0]
        d=job['display']['first']
        r['dimension']['fields'][0]=d['prefix']='2-'
        label(r,d,'2-17.3')
        result=printed_sizes(job)
        self.assertTrue(result['complete'])
        size=result['sizes'][0]
        self.assertEqual((size['quantity'],size['printed_mm'],size['kind']),(2,'17.3','length'))
        self.assertFalse(printed_sizes(dict(job,stage='rough_turning'))['complete'])
        with self.assertRaises(ValueError):
            read_size(r,d)
        label(r,d,'4-17.3')
        self.assertFalse(printed_sizes(job)['complete'])
        for prefix in ('1-','0-','02-','3+','2/R','2-1-'):
            r['dimension']['fields'][0]=d['prefix']=prefix
            label(r,d,prefix+'17.3')
            self.assertFalse(printed_sizes(job)['complete'])

    def test_wrong_number_and_intermediate_overrides(self):
        r,d=length()
        label(r,d,'17')
        with self.assertRaises(ValueError):
            read_size(r,d)
        r,d=length()
        d['dd']['display'][0][0]='17.4'
        with self.assertRaises(ValueError):
            read_size(r,d)
        r,d=length()
        d['override']=True
        with self.assertRaises(ValueError):
            read_size(r,d)
        r,d=length()
        r['dimension']['tolerance']['type']=2
        with self.assertRaises(ValueError):
            read_size(r,d)

    def test_rebuild_angle_wrap_and_displaced_ink(self):
        r,d=length()
        d['dd']['display'][0][-1]=6.28319
        self.assertEqual('length',read_size(r,d)['kind'])
        d['dd']['display'][0][-1]=pi
        with self.assertRaises(ValueError):
            read_size(r,d)
        d['dd']['display'][0][-1]=0
        r['lines'][0][1][1]+=.2
        with self.assertRaises(ValueError):
            read_size(r,d)

    def test_diameter_cannot_become_an_unmarked_width(self):
        r,d=length()
        r['dimension']['fields'][0]=d['prefix']='<MOD-DIAM>'
        with self.assertRaises(ValueError):
            read_size(r,d)
        label(r,d,'<MOD-DIAM>17.3')
        self.assertEqual('diameter',read_size(r,d)['kind'])

    def test_grouped_radius_reads_count_from_the_actual_prefix(self):
        r,d=length(4)
        d['type']=r['dimension']['type']=5
        d['dd']['arrows'].pop()
        d['prefix']=r['dimension']['fields'][0]='3-R'
        r['targets']=[['edge',['circle',[0.,0.,0.],[0.,0.,1.],4,pi/2]]]
        label(r,d,'3-R4')
        self.assertEqual(3,read_size(r,d)['quantity'])
        label(r,d,'2-R4')
        with self.assertRaises(ValueError):
            read_size(r,d)

    def test_chamfer_leg_not_slant_or_angle(self):
        r,d=length()
        d['type']=r['dimension']['type']=10
        d['dd']['arrows'].pop()
        d['value']=1000*pi/4
        r['dimension'].update(value=pi/4,secondary=dict(value=.002*sqrt(2),tolerance={'type':0}))
        r['targets']=[['edge',['line',[0.,0.,0.],[2.,2.,0.]]],
                      ['edge',['line',[2.,2.,0.],[2.,8.,0.]]]]
        label(r,d,'C2')
        self.assertEqual('2',read_size(r,d)['printed_mm'])
        r['dimension']['secondary']['value']=.002
        with self.assertRaises(ValueError):
            read_size(r,d)
