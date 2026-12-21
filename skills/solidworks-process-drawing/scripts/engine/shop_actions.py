"""Bind decisions to a model by neighboring faces and real edge geometry.

No selection by nearest screen coordinate, private feature name or face index.
All coordinates are millimetres. Sheet positions and model points are distinct.
"""
from collections import Counter
from math import dist, isfinite
import re

from association_guard import require
from shop_rules import face_key
from turret_writer import dimension, actual, apply_tolerance


def point(x,n):
    require(isinstance(x,(list,tuple)) and len(x)==n and
            all(type(y) in (float,int) and isfinite(y) for y in x),'无效坐标')
    return tuple(x)


def edge_for(data,scan,view,selector):
    require(view in data.G and set(selector) <= {'faces','center','ends','diameter'},
            '目标视图或选边条件有误')
    faces={f['j']:face_key(f) for f in scan.faces}
    want=set(selector['faces'])
    require(want and not ('center' in selector and 'ends' in selector),'须明确相邻面和投影要素')
    result=[]
    for i,g in data.G[view].items():
        if not want.issubset({faces.get(j) for j in data.A[view][i]}):continue
        if 'center' in selector:
            if g[1]!='c' or dist(g[9],point(selector['center'],3))>.002:continue
        if 'diameter' in selector:
            if g[1]!='c' or abs(g[4]-float(selector['diameter']))>.001:continue
        if 'ends' in selector:
            a,b=[point(end,3) for end in selector['ends']]
            if g[1]!='l' or min(dist(g[8],a)+dist(g[9],b),dist(g[9],a)+dist(g[8],b))>.003:continue
        result.append(i)
    require(len(result)==1,f'{view} 指定的原生边有 {len(result)} 个匹配，须使用三维端点或圆心消除歧义')
    return result[0]


def apply(batch,data,scan,actions,groups):
    """Use only explicit per-part operations prepared after the rule decision."""
    b=batch.b
    api=batch.api
    api['require_copy'](b.m)
    known={}
    counts=Counter()
    hole_names={tuple(g['binding']) for g in groups if 'binding' in g}
    for item in actions:
        op=item['kind']
        view=item['view']
        v=b.V[view]
        alias=item.get('id')
        require(not alias or alias not in known,'本件尺寸代号重复')
        if op=='size':
            axis=item['axis']
            require(axis in ('d','r','h','v','a'),'不支持的尺寸类型')
            ids=[edge_for(data,scan,view,t) for t in item['edges']]
            require(len(set(ids))==len(ids),'被测对象重复')
            for i in ids:batch.verify_edge(view,i)
            spec=item.get('spec',{})
            require(set(spec)<={'fit','tol','limits','precision','reference','middle','arrow'},
                    '禁止手工覆盖尺寸文字')
            val=float(item['value'])
            require(isfinite(val) and val>0,'尺寸无效')
            existing=[name for k,refs,name,kind,measured in b.hist
                      if k==view and kind==axis and abs(measured-val)<.001 and
                      len(ids)==len(refs) and all(type(j)==int for j in refs) and
                      sorted(ids)==sorted(refs)]
            require(len(existing)<=1,'发现重复测量')
            if existing:
                ann=b.ob[view][existing[0]]
                if spec:
                    require((v.GetName2,ann.GetName) not in hole_names,'孔系不得附加普通尺寸公差')
                    apply_tolerance(ann.GetSpecificAnnotation,spec)
            else:
                ann=dimension(batch,view,ids,point(item['xy'],2),axis,val,spec=spec)
                b.hist.append((view,ids,ann.GetName,axis,actual(ann.GetSpecificAnnotation)))
            if alias:known[alias]=(view,ann.GetName)
        elif op in ('datum','gtol','finish'):
            xy=point(item['xy'],2)
            if item.get('dimension'):
                owner,target=known[item['dimension']]
                require(owner==view and op!='finish','标注不得跨视图或借尺寸代替粗糙度')
                if op=='gtol':require(item.get('feature')=='axis','面公差需独立挂在投影边')
            else:
                idx=edge_for(data,scan,view,item['edge'])
                target=batch.verify_edge(view,idx)
            place=point(item['pick'],2) if 'pick' in item else None
            if op=='datum':
                label=item['label']
                require(re.fullmatch('[A-Z][0-9]*',label),'基准代号有误')
                ann=api['datum'](b.m,v,target,*xy,label,place)
            elif op=='gtol':
                frames=item['frames']
                require(frames and all(len(f)==3 and len(f[2])<=3 for f in frames),'公差框内容不完整')
                ann=api['gtol'](b.m,v,target,*xy,frames,place)
            else:
                ra=float(item['ra'])
                require(isfinite(ra) and ra>0,'粗糙度无效')
                ann=api['rough'](b.m,v,target,*xy,f'{ra:g}',place,item.get('style',0),item.get('angle'))
            require(ann and not ann.IsDangling,'原生标注未关联')
        elif op=='requirements':
            text=item['text'].strip()
            require(text,'技术要求为空')
            api['note'](b.m,text,*point(item['xy'],2))
        else:
            raise ValueError('无法识别的本件要求 '+op)
        counts[op]+=1
    b.m.ClearSelection2(True)
    b.m.ActivateView('')
    return counts
