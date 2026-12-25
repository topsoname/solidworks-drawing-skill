"""Synthetic raw SOLIDWORKS-style observations, isolated from local CAD documents."""
from copy import deepcopy
from math import sqrt
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from process_rough_radii import evaluate
from process_rough_limits import _radius_evidence
from rough_profile_cases import twin
from test_process_radius_candidates import drawing


def checked_case():
    rep=twin()
    rep.update(model_digest='7'*64,config='cut')
    scene=drawing()
    scene['faces']=deepcopy(rep['faces'])
    view=scene['layout']['B']
    view.update(name='side',configuration='cut')
    center=[.012,.022,0.]
    face=rep['faces'][2]
    support=['face',4005,face['code'][1],face['code'][2],[.012,0.,0.,1.,0.,0.,.022,.002]]
    target=['silhouette',3002,[14,22,0],[12,20,0],center+[0.,0.,1.,.002],support]
    tx,ty=112+sqrt(2),142-sqrt(2)
    line=[[tx,ty],[106.,148.]]
    shelf=[[106.,148.],[96.4125,148.]]
    datum=[100.4125,150.]
    dim=dict(type=5,value=.002,par=False,hole=False,tolerance={'type':0},fields=['2-R','','',''])
    q=dict(view='side',kind=4,name='A',targets=[target],visible=1,position=datum[:],
           text=[['2-R2',3.5]],lines=[line,shelf],dimension=dim)
    proof=dict(model={'sha256':rep['model_digest']},views={'side':dict(type=4,config='cut',
               transform=view['mat'][:13])},records=[q])
    mark=[tx/1000,ty/1000,0.,-sqrt(.5),sqrt(.5),0.,.004,.001,1.]
    dd=dict(display=[['2-R2',3.5,shelf[1][:],0.]],arrows=[mark],
            segs=[a+[0]+b+[0] for a,b in (line,shelf)])
    row=dict(t=4,name='A',type=5,value=2,count=1,override=False,dangling=False,
             text=['2-R2'],position=datum+[0],prefix='2-R',suffix='',dd=dd)
    exp=[dict(display='2-R2',members=[2,6],position=datum[:],tip=[tx,ty],face=2,side=1)]
    return dict(view='B',stage='rough_turning',units='mm',report=rep,scene=scene,
                display={'example':row},proof=proof,expected=exp)


class NativeReadback(TestCase):
    def assertBlocked(self,data):
        result=evaluate(data)
        self.assertFalse(result['complete'] or result['approved'] or result['released'])
        self.assertTrue(result['checkpoints'])
        self.assertEqual(result['status'],'hold')

    def test_repeated_actual_members(self):
        job=checked_case()
        before=deepcopy(job)
        result=evaluate(job)
        self.assertEqual(job,before)
        self.assertTrue(result['complete'])
        self.assertFalse(result['approved'] or result['released'])
        self.assertEqual((result['physical_count'],result['label_count']),(2,1))
        self.assertEqual(result['verified'][0]['members'],[2,6])

    def test_overall_check_carries_separate_and_common_requirements(self):
        job=checked_case()
        drawing=dict(view='side',profile=job['report'],stage=job['stage'],units=job['units'],
                     proof=job['proof'],display=job['display'])
        inputs={k:job[k] for k in ('scene','view','expected')}
        self.assertTrue(_radius_evidence(drawing,inputs)['complete'])
        for x,n in [('±0.2',1),('±0.1',2)]:
            specs=[dict(face=2,requirement='±0.2'),dict(face=6,requirement=x)]
            result=_radius_evidence(drawing,dict(inputs,specs=specs))
            self.assertEqual(result,evaluate(dict(job,specs=specs)))
            self.assertEqual(len(result['groups']),n)
            self.assertFalse(result['complete'])  # plain display cannot prove a specified tolerance
        changed=deepcopy(inputs)
        changed['expected'][0]['side']=-1
        self.assertFalse(_radius_evidence(drawing,changed)['complete'])
        with self.assertRaises(ValueError):
            _radius_evidence(drawing,dict(inputs,metrics={'advance':1}))
        with self.assertRaises(ValueError):
            _radius_evidence(drawing,dict(inputs,spec=[]))
        with self.assertRaises(ValueError):
            _radius_evidence(dict(drawing,view='other'),inputs)

    def test_explicit_empty_requirement_is_not_an_ordinary_root(self):
        for specs in ('',{},[dict(face=2,requirement='')]):
            with self.assertRaises(ValueError):
                evaluate(dict(checked_case(),specs=specs))

    def test_model_config_and_projection(self):
        for name in ('sha','config','transform','faces','stage'):
            job=checked_case()
            if name=='sha':
                job['proof']['model']['sha256']='a'*64
            if name=='config':
                job['proof']['views']['side']['config']='finished'
            if name=='transform':
                job['proof']['views']['side']['transform'][9]+=.001
            if name=='faces':
                job['scene']['faces'][0]['code'][1]+=.004
            if name=='stage':
                job['stage']='finish'
            with self.assertRaises(ValueError,msg=name):
                evaluate(job)

    def test_same_size_wrong_parent_or_trace(self):
        for i in range(6):
            job=checked_case()
            target=job['proof']['records'][0]['targets'][0]
            if i==0:target[2][2]=.5
            if i==1:target[3][1]=-20.
            if i==2:target[5][4][0]=.030
            if i==3:target[4][-1]=.0021
            if i==4:target[5][2]/=2
            if i==5:target[4][5]=0.
            self.assertBlocked(job)

    def test_contact_and_old_alias(self):
        for key,value in [('count',2),('type',3),('name','absent'),('prefix','R'),('suffix','*'),
                          ('text',['R2']),('value',3),('dangling',True),('override',True)]:
            job=checked_case()
            job['display']['example'][key]=value
            self.assertBlocked(job)
        for i in (0,3,6,8):
            job=checked_case()
            job['display']['example']['dd']['arrows'][0][i]+=.02
            self.assertBlocked(job)

    def test_missing_extra_or_repeated(self):
        for what in ('missing','extra','duplicate','wrong_view','ref','tolerance','moved'):
            job=checked_case()
            records=job['proof']['records']
            if what=='missing':records.clear()
            if what=='extra':job['display']['second']=deepcopy(job['display']['example'])
            if what=='duplicate':records.append(deepcopy(records[0]))
            if what=='wrong_view':records[0]['view']='other'
            if what=='ref':records[0]['dimension']['par']=True
            if what=='tolerance':records[0]['dimension']['tolerance']['type']=3
            if what=='moved':job['expected'][0]['position'][1]-=1.
            self.assertBlocked(job)

    def test_cli_keeps_design_settings_out_of_readback(self):
        repo=Path(__file__).resolve().parents[3]
        job=checked_case()
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'input.json'
            cmd=[sys.executable,'-B','-X','utf8',str(repo/'process.py'),'rough-radii',str(path)]
            for status in (0,3):
                path.write_text(json.dumps(job),'utf8')
                result=subprocess.run(cmd,cwd=tmp,text=True,encoding='utf8',capture_output=True,timeout=18)
                self.assertEqual(result.returncode,status,result.stderr)
                self.assertEqual(json.loads(result.stdout)['complete'],status==0)
                job['display']['example']['prefix']='R'
