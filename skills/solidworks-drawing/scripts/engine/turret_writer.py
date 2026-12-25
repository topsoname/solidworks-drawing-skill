"""在新模板中创建实体关联的尺寸。使用实际选中对象反查归属与量值。"""
from math import degrees,dist
from collections import defaultdict
import re
from association_guard import require,select
from smart_dimensions import tolerance_fonts,displayed

def decimals(x):
    return len(('%0.8f'%abs(x)).rstrip('0').split('.')[-1])

def apply_tolerance(di,spec,*,existing=False):
    from size_limits import specification,read_fit
    kind,lo,hi,fit,factor=specification(spec,di.Type2)
    t=di.GetDimension2(0).Tolerance
    prec=spec.get('precision')
    if prec is not None and (type(prec) is not int or not 0<=prec<=8):
        raise ValueError('尺寸小数位需在 0 至 8 之间')
    # A placement or precision-only edit must not clear a previous tolerance.
    preserve=existing and 'tol' not in spec and 'fit' not in spec
    if existing:
        if spec.get('reference') and t.Type and preserve:
            raise ValueError('未解除原公差，不能改为参考尺寸')
        if kind and di.ShowParenthesis and spec.get('reference') is not False:
            raise ValueError('请先核实尺寸链并明确把参考尺寸改为受控尺寸')
    if kind==8:
        t.Type=2
        t.SetValues(lo*factor,hi*factor)
        t.Type=8
        require(t.SetFitValues(*fit),'配合公差带写入失败')
        t.SetFitFont(True,True,1.)
    elif kind in (2,4):
        t.Type=kind
        t.SetValues(lo*factor,hi*factor)
    elif not preserve and t.Type!=kind:
        t.Type=kind
    if 'reference' in spec:
        di.ShowParenthesis=spec['reference']
        require(bool(di.ShowParenthesis)==spec['reference'],'参考尺寸括号状态与方案不一致')
    if prec is not None or kind:
        tp=di.GetPrimaryTolPrecision2 if preserve else max(decimals(lo),decimals(hi))
        di.SetPrecision3(prec if prec is not None else -2,-1,tp,-1)
    if kind in (2,4,8):
        t.SetFont(True,True,1.)
        require(t.Type==kind and abs(t.GetMaxValue/factor-hi)<.00001 and
                (kind==4 or abs(t.GetMinValue/factor-lo)<.00001),'偏差读回不一致')
        if fit:require(read_fit(t)==fit,'孔、轴配合代号读回不符')


def _vector(ann):
    return [x*1000 for x in ann.GetPosition][:2]

def actual(di):
    x=di.GetDimension2(0).SystemValue
    return degrees(x) if di.Type2 in (3,10) else 1000*x

def get_object(bus,k,ref):
    if isinstance(ref,(list,tuple)):
        i,j=ref
        segment=bus.b.E[k][i]
        val=segment.GetStartVertex if j==0 else segment.GetEndVertex
        require(val is not None, f'{k} 投影端点不是实体顶点')
        return val
    if type(ref)==int:return bus.b.E[k][ref]
    return ref

def dimension(bus,k,refs,pos,kind,expected,*,spec=None,xy=None,cleanup=True,far_rim=False,slot_mode=None):
    """没有正式通过的尺寸会立刻撤下。预期值只用于复核，不写入显示值。"""
    from association_guard import center_endpoints,same_entities
    opt=spec or {}
    m=bus.b.m
    vw=bus.b.V[k]
    targets=[get_object(bus,k,j)for j in refs]
    require(len(targets)in (1,2,3),'尺寸引用个数错误')
    m.ClearSelection2(True)
    require(m.ActivateView(vw.GetName2),'视图激活失败')
    style={'h':'AddHorizontalDimension2','v':'AddVerticalDimension2','d':'AddDiameterDimension2',
           'r':'AddRadialDimension2','a':'AddDimension2','c':'AddChamferDim',
           'hole':'AddHoleCallout2','angle':'AddDimension2'}[kind]
    ann=None
    x,y=pos
    try:
        try:
            if slot_mode=='pitch':
                from slot_sizes import select_midpoints
                targets=select_midpoints(m,vw,targets,bus.b.call)
            else:
                for ix,target in enumerate(targets):
                    select(m,vw,target,ix>0,xy[ix] if xy else None)
            func=getattr(m,style)
            di=func(x/1000.,y/1000.,0.)
        finally:
            m.ClearSelection2(True)
        require(di is not None,'无法创建关联尺寸')
        ann=di.GetAnnotation
        dm=di.GetDimension2(0)
        require(not ann.IsDangling and not di.GetOverride,'创建的尺寸失去关联')
        if di.Type2==5 and kind=='d':
            di.Diametric=True
            if expected is not None and abs(actual(di)*2-expected)<.001:expected/=2.
        if kind in ('h','v','a'):
            require(di.Type2==2 or (kind,di.Type2) in (('h',11),('v',12)),'测量方向错误 '+str(di.Type2))
            circular=[type(i)==int and bus.b.G[k][i][1]=='c' for i in refs]
            if slot_mode=='overall':
                require(not far_rim and kind in ('h','v') and circular==[True,True] and
                        same_entities(targets,ann.GetAttachedEntities3 or ()) and all(
                        abs(abs(bus.b.G[k][j][5])-180)<.002 for j in refs),
                        '槽总长必须直接关联两端半圆弧')
                for i in (1,2):dm.SetArcEndCondition(i,3)
                require(all(dm.GetArcEndCondition(i)==3 for i in (1,2)),'槽总长缺少两端最大条件')
            elif far_rim:
                from association_guard import match_entities
                order=match_entities(targets,ann.GetAttachedEntities3 or ())
                require(order is not None and len(circular)==2 and sum(circular)==1,
                        '槽底跨距须关联唯一圆边和槽底线')
                j=order.index(circular.index(True))+1
                if dm.GetArcEndCondition(j)!=3:dm.SetArcEndCondition(j,3)
                require(dm.GetArcEndCondition(j)==3,'对侧相切条件设置失败')
            else:center_endpoints(ann,dm,targets,circular)
        if kind=='angle':
            from angular_text import set_angle,GB
            require(di.Type2==3,'所选对象未能生成角度')
            set_angle(di,opt.get('angle_standard',GB))
        if kind=='hole':require(di.IsHoleCallout,'选中的孔不是原生孔标注')
        meas=actual(di)
        if (kind=='hole' and di.Type2==5 and len(refs)==1 and type(refs[0])==int
            and expected is not None and abs(meas*2-expected)<.0015):
            edge=bus.b.G[k][refs[0]]
            require(edge[1]=='c' and edge[5]<359.99 and abs(edge[4]-expected)<.0015,
                    '非截断圆孔口不可按半径换算')
            meas*=2
        if expected is not None:
            require(abs(meas-expected)<.0015,f'实际量得 {meas:.5f}，预期 {expected:.5f}')
        attached=ann.GetAttachedEntities3 or ()
        if not same_entities(targets,attached):
            raise ValueError('实际挂接对象不符 '+str((len(targets),len(attached),[x is not None for x in attached],list(ann.GetAttachedEntityTypes or ()))))
        if kind!='hole':
            if opt.get('prefix'):di.SetText(1,opt['prefix'])
            if opt.get('suffix'):di.SetText(2,opt['suffix'])
            if opt.get('above'):di.SetText(3,opt['above'])
            if opt.get('below'):di.SetText(4,opt['below'])
            apply_tolerance(di,opt)
        elif opt.get('schema'):
            top,primary=opt['schema']
            di.SetText(3,top)
            di.SetText(1,primary)
            di.SetText(2,'')
            di.SetText(4,'')
        if kind in ('hole','d','r'):
            di.SolidLeader=False
            di.SetSecondArrow(False,False)
            if kind in ('d','r'):
                # swBrokenLeaderHorizontalText. Preserve the true circle and measured value.
                di.SetBrokenLeader2(False,2)
        if opt.get('arrow')is not None:di.ArrowSide=opt['arrow']
        di.CenterText=bool(opt.get('middle'))
        if not opt.get('middle'):bus.b.move(ann,x,y)
        require(not ann.IsDangling and not di.GetOverride,'最终尺寸无效')
        bus.ob[k][ann.GetName]=ann
        return ann
    except Exception:
        if ann is not None and cleanup:
            m.ClearSelection2(True)
            require(ann.Select2(False,0)and m.Extension.DeleteSelection2(0),'未通过的临时标注未能撤销')
            m.ClearSelection2(True)
        raise

def verify_placement(bus,k,ann):
    return dict(k=k,n=ann.GetName,xy=_vector(ann),text=bus.api['ddtext'](ann))

def compile_edges(view,points,metadata):
    answer=[]
    for slot in points:
        if type(slot)==str:answer.append(slot);continue
        i=slot if type(slot)==int else slot[0]
        candidates=view.locate(metadata[i]if i in metadata else metadata[str(i)])
        require(len(candidates)==1,'投影签名不能唯一还原 '+str((i,candidates)))
        answer.append(candidates[0] if type(slot)==int else [candidates[0],slot[1]])
    return answer
