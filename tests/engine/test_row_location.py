"""Location spans on arbitrary rows, across real circles and native transfers."""
from copy import deepcopy
from math import tau
import unittest

from native_center_links import support
from association_guard import AssociationError
from test_solid_series import series
from bore_actions import plan,readback
from row_location import readback as check_endpoint
from test_bore_actions import CANVAS
from types import SimpleNamespace as Box
from shop_actions import preflight
def plate(pts=((2,2),(23,2),(2,16),(23,16)),method='chain'):
    rows,ff,data,op=series('through',pts)
    for idx,x,y,u,v,n in [(81,-33,-28,-33,28,[-1,0,0]),(82,-33,-28,33,-28,[0,-1,0])]:
        ff[idx]=dict(j=idx,code=[4001,520,[x,y,0,u,v,22]],props=n,ft='plate')
        data.G['F'][idx]=[idx,'l',150+x,150+y,150+u,150+v,22.,22.,[x,y,22],[u,v,22]]
        data.A['F'][idx]=[0,idx]
    op['locate']=dict(method=method,from_edges=['81','82'])
    return data,ff,[op],rows,int,CANVAS,[]


def one(d,proof):
    targets=[]
    arcs=[]
    for endpoint in proof['endpoints']:
        if 'ends' in endpoint:
            geom=['line',*endpoint['ends'][::-1]]
            arcs.append(0)
        else:
            geom=['circle',endpoint['center'],endpoint['normal'],endpoint['diameter']/2,tau]
            arcs.append(1)
        targets.append(['edge',geom,[]])
    return dict(kind=4,targets=targets,dimension=dict(value=proof['value']/1000.,type=2,
                axis=proof['axis'],arc=arcs))


class HoleLocations(unittest.TestCase):
    def test_chain_has_no_duplicate_and_baseline_keeps_origin(self):
        for method,values in [('chain',[35,21,30,14]),('baseline',[35,56,30,44])]:
            args=plate(method=method)
            data,ff=args[:2]
            measured=plan(*args)[0]
            preflight(data,Box(faces=list(ff.values())),measured)
            sizes=measured[1:]
            self.assertEqual([z['value'] for z in sizes],values)
            for i in range(2):
                a,b=sizes[2*i:2*i+2]
                self.assertEqual(a['ids'][0],81+i)
                if method=='chain':
                    self.assertEqual(a['ids'][1],b['ids'][0])
                    self.assertEqual(a['xy'][1-i],b['xy'][1-i])
                else:
                    self.assertEqual(a['ids'][0],b['ids'][0])
                    self.assertNotEqual(a['xy'][1-i],b['xy'][1-i])
            records={('F','d'+str(i)):one(data,t['proof']) for i,t in enumerate(sizes)}
            links=[dict(t['proof'],binding=k) for t,k in zip(sizes,records)]
            master=measured[0]
            links.append(dict(master['proof'],binding=('F','diam')))
            g=data.G['F'][master['ids'][0]]
            records['F','diam']=dict(kind=4,targets=[['edge',['circle',g[9],[0,0,1],g[4]/2,tau],[]]],
                    dimension=dict(type=6,value=g[4]*.001),text=[['4-Ø8']])
            readback(records,links,args[3])
            for pos in (0,1,2,3,4):
                with self.assertRaises(AssociationError):
                    readback(records,links[:pos]+links[pos+1:],args[3])
            changed=deepcopy(links)
            changed[1]['binding']=('other','d1')
            with self.assertRaises(AssociationError):
                readback(records,changed,args[3])
            for mode in ('tangent','front','missing','shift','axis'):
                stale=deepcopy(records)
                r=stale['F','d0']
                if mode=='tangent':r['dimension']['arc'][1]=3
                if mode=='front':r['targets'][1][1][1][2]-=.5
                if mode=='missing':r['targets'].pop()
                if mode=='shift':r['targets'][0][1][1][0]+=.2
                if mode=='axis':r['dimension']['axis']='v'
                with self.assertRaises(AssociationError):
                    readback(stale,links,args[3])

    def test_reject_invalid_origins_and_nonrectangular_grids(self):
        for problem in ('stock','wrong','hidden','cross','missing','unapproved','other','ambiguous'):
            args=plate()
            data,ff,act=args[:3]
            if problem=='stock':ff[81]['shop_stock']=True
            if problem=='wrong':data.A['F'][82]=[81,0]
            if problem=='hidden':del data.G['F'][82]
            if problem=='cross':data.G['F'][81][6]-=.5
            if problem=='missing':del data.G['F'][3]
            if problem=='unapproved':act[0]['locate']['method']='float'
            if problem=='other':act[0]['locate']['expected']=42
            if problem=='ambiguous':
                data.G['F'][89]=list(data.G['F'][81])
                data.A['F'][89]=[0,81]
            with self.assertRaises(AssociationError,msg=problem):
                plan(*args)
        with self.assertRaises(AssociationError):
            plan(*plate([(0,0),(22,0),(22,18)]))

    def test_remove_only_verified_uniform_sheet_padding(self):
        from row_location import _ink_box
        args=plate()
        v=args[0].views['F']
        m=v['mat']
        plane={k:g for k,g in args[0].G['F'].items()}
        self.assertEqual(_ink_box(plane,m,v['outline']),v['outline'])
        padded=[100.18,105.18,199.82,194.82]
        self.assertEqual(tuple(_ink_box(plane,m,padded)),(117,122,183,178))
        plane[115]=[115,'ellipse']
        self.assertEqual(_ink_box(plane,m,padded),padded)

    def test_two_real_members_share_only_one_height(self):
        args=plate([(3,0),(12,0)])
        rows=plan(*args)[0]
        self.assertEqual([s['value'] for s in rows],[8,36,9,28])
        args[2][0].pop('locate')
        self.assertEqual(len(plan(*args)[0]),1)

    def test_attachment_to_mark_requires_model_and_depth(self):
        args=plate()
        d=args[0]
        q=plan(*args)[0][1]['proof']
        base=one(d,q)
        p=q['endpoints'][1]['center']
        center=dict(kind=13,targets=[base['targets'][1]],native_center=dict(positions=[p]))
        owner=Box(ModelToViewTransform=Box(ArrayData=d.views['F']['mat']),Angle=0,Position=(.15,.15))
        x,y,z=p
        arm=['sketch',0,False,[x,y-3,z],[x,y+3,z]]
        for mode in ('ok','orphan','double','fake','lift','turned','wrong','circ','plain'):
            r=deepcopy(base)
            r['targets'][1]=deepcopy(arm)
            r['center_reference']=mode!='plain'
            cm=deepcopy(center)
            rows=[r,cm]
            if mode=='orphan':cm['visible']=0
            if mode=='double':rows.append(cm)
            if mode=='lift':
                for v in r['targets'][1][3:]:v[-1]+=.02
            if mode=='turned':
                r['targets'][1][3:]=[[x-3,y,z],[x+3,y,z]]
            if mode=='wrong':cm['targets'][0][1][1][-1]-=.1
            if mode=='circ':cm['targets'][0][1][-1]-=.01
            support(rows,[arm] if mode=='fake' else [],owner)
            def run():check_endpoint(r,q)
            if mode=='ok':run()
            else:
                with self.assertRaises(AssociationError,msg=mode):run()
