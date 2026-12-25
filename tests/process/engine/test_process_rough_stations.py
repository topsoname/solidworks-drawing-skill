"""Isolated drawings. No native release files or company geometry."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_rough_stations import review, readback


def plane(x,high,low,sign):
    return [4001,pi*(high*high-low*low),[x,-high,-high,x,high,high]], [sign,0,0]


def make():
    planes=[plane(-2,14,0,-1),plane(6,17,14,-1),plane(19,17,10,1),plane(27,10,0,1)]
    faces=[dict(code=shape,props=p,j=i)for i,(shape,p) in enumerate(planes)]
    for i,(x,z,r) in enumerate([(-2,6,14),(6,19,17),(19,27,10)]):
        faces.append(dict(j=i+4,code=[4002,2*pi*r*(z-x),[x,-r,-r,z,r,r]],
                          props=[x,0,0,1000,0,0,r],rev=False))
    v='longitudinal'
    proof=dict(views={v:dict(transform=[1,0,0,0,1,0,0,0,1,.02,.051,0,.5])},records=[])
    return dict(faces=faces,proof=proof,display={},view=v)


def add(data,name,i,j,*,jog=0.,section=False,reference=False):
    refs=[]
    ends=[]
    lines=[]
    tips=[]
    mat=data['proof']['views'][data['view']]['transform']
    for index in (i,j):
        f=data['faces'][index]
        _,a,b=f['code']
        x=b[0]
        r=b[4]
        ends.append(x)
        plane=['face',4001,a,b,f['props']]
        if section:
            low={0:0,1:14,2:10,3:0}[index]
            curve=['line',[x,low,0],[x,r,0]]
        else:
            curve=['circle',[x,0,0],[1,0,0],r,2*pi]
        refs.append(['edge',curve,[plane]])
        px=mat[9]*1000+mat[12]*mat[0]*x
        tips.append([(px+jog)/1000,.03])
        origin=51+low*.5 if section else 51-r*.5
        if jog:
            lines.extend([[[px,41],[px,origin]],[[px+jog,38],[px,41]],
                          [[px+jog,29],[px+jog,38]]])
        else:
            lines.append([[px,origin],[px,28.]])
    val=abs(ends[1]-ends[0])
    label=f'({val})' if reference else str(val)
    lines.append([[x*1000,y*1000] for x,y in tips])
    data['proof']['records'].append(dict(view=data['view'],kind=4,name=name,visible=1,targets=refs,
                        lines=lines,text=[[label,3.5]],placement=[[[30.,30.],0.]],font=['Example',3.5],
                        dimension=dict(type=2,hole=False,axis='h',value=val/1000,par=reference,
                                       fields=['','','',''],precision=-2,tolerance={'type':0})))
    data['display'][name]=dict(name=name,t=4,override=False,dangling=False,value=val,
                               type=2,prec=-2,prefix='',suffix='',text=[label],
                               dd=dict(arrows=tips,font=['Example',3.5],
                                       display=[[label,3.5,[30.,30.],0.]],
                                       segs=[[*a,0.,*b,0.] for a,b in lines]))


def complete():
    data=make()
    add(data,'overall',0,3)
    add(data,'left',0,1,section=True)
    add(data,'right',3,2,jog=2.)
    return data


class PhysicalReading(TestCase):
    def test_order_face_and_reversed_target(self):
        data=complete()
        data['faces'].reverse()
        report=review(**data)
        self.assertTrue(report['complete'])
        right=report['measurements'][-1]
        self.assertEqual(right['ends'],[19,27])
        self.assertEqual(right['paper_shift'],[2.,2.])
        self.assertEqual(right['faces'],[2,3])

    def test_mirror_and_jog_opposite_to_cut_direction(self):
        data=make()
        data['proof']['views'][data['view']]['transform'][0]=-1
        add(data,'o',0,3)
        add(data,'r',2,3,jog=-2.)
        add(data,'l',1,0)
        self.assertTrue(review(**data)['complete'])

    def test_equal_value_but_wrong_endpoints(self):
        data=complete()
        a,b=data['proof']['records'][1:]
        a['targets']=deepcopy(b['targets'])
        a['lines']=[]
        result=review(**data)
        self.assertFalse(result['complete'])
        self.assertIn('association',[x['kind'] for x in result['checkpoints']])

    def test_cut_tangent_is_not_a_station(self):
        data=complete()
        line=data['proof']['records'][1]['targets'][0][1]
        line[1][0]+=1.25
        line[2][0]+=1.25
        self.assertFalse(review(**data)['complete'])

    def test_jog_not_proved_by_shift_alone(self):
        data=complete()
        del data['proof']['records'][2]['lines'][1]
        result=review(**data)
        self.assertIn('association',[x['kind'] for x in result['checkpoints']])
        self.assertFalse(result['complete'])

    def test_repeated_control_and_redundant_chain(self):
        data=complete()
        add(data,'between',1,2)
        add(data,'o2',3,0)
        checks=review(**data)['checkpoints']
        self.assertEqual({q['kind']for q in checks},{'repeated','closed_chain'})

    def test_reference_cannot_replace_direct_control(self):
        data=complete()
        add(data,'between',1,2,reference=True)
        self.assertTrue(review(**data)['complete'])
        r=review(**data,required=[(6,19)])
        self.assertEqual(r['checkpoints'],[dict(kind='direct_missing',ends=[6,19])])

    def test_cumulative_chain_not_a_direct_overall(self):
        data=complete()
        data['proof']['records'].pop(0)
        del data['display']['overall']
        add(data,'between',1,2)
        self.assertEqual(review(**data)['checkpoints'],[dict(kind='direct_missing',ends=[-2,27])])

    def test_dangling_or_overridden_control(self):
        for key in ('dangling','override'):
            data=complete()
            data['display']['right'][key]=True
            self.assertFalse(review(**data)['complete'])

    def test_stage_is_explicit_and_cannot_release(self):
        data=complete()
        for kind in ['plate_blanking','design','turning','finish','fixture',None]:
            with self.assertRaises(ValueError):
                readback(dict(data,stage=kind,units='mm'))
        report=readback(dict(data,stage='rough_turning',units='mm'))
        self.assertTrue(report['complete'])
        self.assertFalse(report['approved'] or report['released'])

    def test_trace_origin_is_required_even_when_jog_still_connects(self):
        for name,index in (('right',2),('overall',0)):
            data=complete()
            rec=data['proof']['records'][index]
            visible=data['display'][name]
            rec['lines'][0][1 if index else 0][1]+=.8
            visible['dd']['segs']=[[*a,0.,*b,0.]for a,b in rec['lines']]
            self.assertIn('association',[q['kind']for q in review(**data)['checkpoints']])

    def test_lost_or_added_display_and_same_name_wrong_view(self):
        data=complete()
        data['display']['foo']=dict(data['display']['left'],name='extra')
        self.assertIn('missing_proof',[q['kind'] for q in review(**data)['checkpoints']])
        data['display']['foo'].update(view='end')
        self.assertTrue(review(**data)['complete'])
        data['display']['left']['view']='end'
        self.assertFalse(review(**data)['complete'])

    def test_changed_display_even_when_every_text_copy_agrees(self):
        data=complete()
        rec=data['proof']['records'][2]
        d=data['display']['right']
        rec['text'][0][0]=d['text'][0]=d['dd']['display'][0][0]='8.4'
        r=readback(dict(data,stage='rough_turning',units='mm'))
        self.assertEqual('hold',r['status'])
        self.assertIn('association',[x['kind'] for x in r['checkpoints']])
