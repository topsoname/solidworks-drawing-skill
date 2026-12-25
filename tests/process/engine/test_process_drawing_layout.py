"""纸面回归。每次按比例和方向重新计算，样例数字不进入生成逻辑。"""
from math import cos, pi, sin
from unittest import TestCase

from turret_compact import process_links
from turret_short import dot_plan
from turret_sw_centers import bridge_plan


def segment(index, start, length, scale, depth, angle, reach, lock=False):
    def xy(a,b):
        return [cos(angle)*a-sin(angle)*b,sin(angle)*a+cos(angle)*b]
    stop=start+length*scale
    at=(start+stop)/2
    label=str(length)
    a,b=xy(start,depth),xy(stop,depth)
    lines=[a+b,xy(start,depth-14)+xy(start,depth+2),
           xy(stop,depth+2)+xy(stop,depth-14)]
    outside=length*scale<8.32
    if outside:
        lines+=[a+xy(start-reach,depth),xy(stop+reach,depth)+b]
    return dict(t=4,n=str(index),p=xy(at,depth),type=2,side=int(outside),line=lines,
                value=length,tol=0,locked_ends=lock,hole=False,
                text=[[label,*xy(at-1.0185*len(label),depth),0.,3.5,angle]])


def jobs(scale,lengths,angle=pi/2,reach=6.35,layers=None,locked=False):
    at=20.
    rows=[]
    for i,length in enumerate(lengths):
        rows.append(segment(i,at,length,scale,60 if not layers else layers[i],angle,
                            reach,locked and i==0))
        at+=length*scale
    return {p['name']:p['styles'] for p in
            dot_plan({'p':rows},{'p':{}},{'p':dict(scale=scale)})}


class TightDimensions(TestCase):
    def test_common_station_only(self):
        for rot in (pi/2,0,pi/4):
            self.assertEqual(jobs(.20,[22,22],rot),{'0':[1,3],'1':[3,1]})
            self.assertEqual(jobs(.125,[35,35,175],rot),{'0':[1,3],'1':[3,1]})

    def test_exterior_when_clear(self):
        self.assertFalse(jobs(.25,[28,28]))
        self.assertFalse(jobs(.50,[15,29]))
        self.assertFalse(jobs(.5,[22,22]))
        self.assertFalse(jobs(.125,[35,35,175],layers=[20,32,32]))
        self.assertFalse(jobs(.125,[35,35,175],locked=True))
        self.assertEqual(jobs(.25,[28,28],reach=8.),{'0':[1,3],'1':[3,1]})

    def test_chain_of_three(self):
        self.assertEqual(jobs(.2,[22,22,22]),{'0':[1,3],'1':[3,3],'2':[3,1]})


class LongRows(TestCase):
    def test_complete_rectangle_and_stagger(self):
        pts=[(1.,4.),(189.,4.),(1.,90.),(189.,90.),(82.,31.)]
        items=[dict(edge=i,point=p,radius=.85,face=3,operation='drill',id=i) for i,p in enumerate(pts)]
        lines=process_links(items)
        self.assertEqual(sorted(t['members'] for t in lines),[[0,1],[0,2],[1,3],[2,3]])
        self.assertEqual(process_links(items,[row['line'] for row in lines]),[])
        plans=[dict(kind=3,ix=[0,1],members=[dict(p=pts[0]),dict(p=pts[1])])]
        for h in items[2:]:
            h['operation']='tap'
            plans.append(dict(kind=2,ix=[h['edge']],members=[dict(p=h['point'])]))
        self.assertEqual(sorted(bridge_plan(plans,items)),[(0,1),(0,2),(1,3),(2,3)])
        items[3]['visible']=False
        self.assertEqual(sorted(bridge_plan(plans,items)),[(0,1),(0,2)])
        items[2]['pattern']=True
        self.assertEqual(bridge_plan(plans,items),[(0,1)])
