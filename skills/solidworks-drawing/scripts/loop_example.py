"""Exercise the actual drawing loop in memory. No company data or CAD needed."""
from hole_example import report
from copy import deepcopy
from types import SimpleNamespace
from drawing_loop import close_layout
from turret_clearance import project_moves
from turret_continuous import joints


class Memory:
    def __init__(self,sheet):
        self.sheet=deepcopy(sheet)
        self.read()

    def read(self):
        self.ob={k:{r['n']:SimpleNamespace(GetPosition=[v/1000 for v in r['p']])
                    for r in rows} for k,rows in self.sheet.items()}

    def data(self):
        return deepcopy(self.sheet)

    def drag(self,moves):
        self.sheet=project_moves(self.sheet,moves)
        self.read()
        return []


def segment(name,a,b,h):
    x=(a+b)/2
    label=str(b-a)
    return dict(n=name,t=4,type=2,hole=False,ref=False,over=False,tol=0,
                p=[x,h],value=b-a,line=[[b,h+2,b,40],[b,h,a,h],[a,40,a,h+2]],
                text=[[label,x-len(label)*1.015,h,0.,3.5,0.]])


def example():
    checked=report()
    memory=Memory({'F':[segment('a',32,60,65),segment('b',60,94,77),
                        segment('c',94,144,85)]})
    views={'F':dict(scale=1.)}
    before=len(joints(memory.data(),views))
    out,_=close_layout(memory,memory.data(),{'F':{}},views,{'F':{}},limits=(0,0,220,140))
    print('连续接点',before,'→',len(out['joints']),'保留调整',out['loop']['accepted'],'轮')
    print("Dimension chain joints:",before,"->",len(out['joints']))
    print("仅在内存中使用合成尺寸，没有启动 CAD。Synthetic data only. CAD was not started.")
    return 0 if checked and len(out['joints'])>before and not out['loop']['remaining'] else 1
