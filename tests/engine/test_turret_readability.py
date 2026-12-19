"""几何绑定与孔位可读性回归。"""
import unittest
from copy import deepcopy

from turret_clearance import project_moves
from turret_continuous import joints
from turret_readability import anchors, plan, review, review_rebuilt


def dimension(name,a,b,y):
    x=(a+b)*.5
    return dict(n=name,t=4,type=2,p=[x,y],value=b-a,
                text=[[str(b-a),x-2.,y,0.,3.5,0.]],
                line=[[a,12.,a,y+2],[b,12.,b,y+2],[a,y,b,y]])


class HoleReadingTests(unittest.TestCase):
    def setUp(self):
        self.matrix=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]
        self.views={'主':dict(scale=1.,mat=self.matrix,name='投影')}
        self.geo={'主':{7:[7,'c',40.,12.,6.,360.,0.,[43.,12.,0.],[43.,12.,0.],[40.,12.,0.]]}}
        self.supports={'主':{'定位':[3,7],'续段':[7,8]}}
        self.done=[dict(view='主',edge=7,binding=('投影','孔'),center=[40.,12.],role='hole')]
        self.ann={'主':[dimension('定位',8.,40.,110.),dimension('续段',40.,74.,110.),
              dict(t=4,n='孔',type=6,p=[8.,24.],text=[],line=[[10.,24.,38.,14.]])]}
        for j in range(6):
            self.ann['主'].append(dict(n='其它'+str(j),t=6,p=[12.,46.+8*j],
                                  line=[[10.,46.+8*j,68.,46.+8*j]],text=[]))
        self.options=dict(limits=(-40.,-40.,150.,155.))
        self.links=anchors(self.ann,self.geo,self.views,self.supports,self.done)

    def test_shorten_affected_chain_as_unit(self):
        self.assertEqual(len(self.links),2)
        original=deepcopy(self.ann)
        self.assertEqual(len(review(self.ann,self.views,self.links)),1)
        moves=plan(self.ann,self.geo,self.views,self.links,**self.options)
        self.assertEqual(self.ann,original)
        self.assertEqual({s['name'] for s in moves},{'定位','续段'})
        out=project_moves(self.ann,moves)
        self.assertEqual(joints(self.ann,self.views),joints(out,self.views))
        self.assertFalse(review(out,self.views,self.links))
        self.assertFalse(plan(out,self.geo,self.views,self.links,**self.options))

    def test_unavailable_space_keeps_complete_location_group(self):
        locked={('主','定位')}
        self.assertFalse(plan(self.ann,self.geo,self.views,self.links,locked=locked,**self.options))
        options=dict(self.options,exclusions=((-5.,14.,80.,107.),))
        self.assertFalse(plan(self.ann,self.geo,self.views,self.links,**options))
        item,=review(self.ann,self.views,self.links)
        self.assertEqual(item['hole'],'孔')
        self.assertEqual(set(item['dimensions']),{'续段','定位'})

    def test_no_guess_by_screen_position(self):
        for bad in (dict(edge=888),dict(binding=('其它','孔')),dict(center=[40.,13.]),
                    dict(binding=('投影','不存在')),dict(role='reverse')):
            self.assertFalse(anchors(self.ann,self.geo,self.views,self.supports,[dict(self.done[0],**bad)]))
        self.geo['主'][7][6]=4.
        self.assertFalse(anchors(self.ann,self.geo,self.views,self.supports,self.done))

    def test_native_recheck_includes_other_leaders_only_once(self):
        def actual(rows):
            proof=dict(views={'投影':dict(transform=self.matrix)},records=[
                dict(view='投影',kind=r['t'],name=r['n'],position=r['p'],
                     dimension=dict(type=r.get('type'),value=r.get('value',0.)*.001),
                     text=[[s,h] for s,x,y,z,h,a in r['text']],
                     placement=[[[x,y],a] for s,x,y,z,h,a in r['text']],
                     lines=[(l[2:],l[:2]) for l in r['line']]) for r in rows])
            return review_rebuilt(proof,{'主':dict(n='投影')},self.links)
        self.assertEqual(actual(self.ann['主']),review(self.ann,self.views,self.links))
        few=self.ann['主'][:4]
        few[-1]['line']*=10
        self.assertFalse(actual(few))
        self.assertFalse(plan({'主':few},self.geo,self.views,self.links,**self.options))


if __name__=='__main__':
    unittest.main()
