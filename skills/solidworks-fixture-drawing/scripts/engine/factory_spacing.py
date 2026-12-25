"""Narrow runs in the native drawing. Keep text height, font, values and the measured chain."""
from fixture_sheet import require
from math import dist
from factory_datum import point,member

def arrow_fit(length,text,*,height=3.5,head=4.08,width_factor=1.,fill=.78,em=.582):
    """Visual budget on paper, not a GB tolerance. Nominal values and title style are never changed."""
    require(length>0 and height>0 and head>0 and 0<fill<1,'实际尺寸段、字高或箭头不明')
    advances=sum(em if ord(c)<128 or c in '±×°' else 2*em for c in str(text))
    width=max(.28,advances-.14)*height*width_factor
    occupied=(width+2*head)/length
    return dict(arrow=int(occupied>fill),fill=round(occupied,4),width=round(width,4),
                center=width+.46<=length,room=round(length-width-2*head,4))

def adjust_run(draft,*,fill=.78):
    """Measure the displayed string. Ensure the plan also covers dimensions that SW just reflowed."""
    from association_guard import same_entities
    updates=[]
    for step in draft.done:
        if step['kind']not in ('h','v'):continue
        opt=step.get('opt') or {}
        if opt.get('fixed_head'):continue
        k,n=step['k'],step['n'];d=int(step['kind']=='v')
        a=draft.batch.ob[k][n];dim=a.GetSpecificAnnotation
        if dim.Type2 not in (2,11,12) or dim.ArrowSide not in (0,1):continue
        val=dim.GetDimension2(0)
        require(not dim.GetOverride and not a.IsDangling and abs(val.SystemValue*1000-step['mm'])<.002,'调箭头前实际值或引用发生变化')
        g=draft.base['G'][k]
        x1,x2=[point(member(g,r),r,d)for r in step['ref']]
        length=abs(x2-x1)
        if length>50 and not opt.get('prefix'):continue
        label=opt.get('prefix','')+f"{step['mm']:.{opt.get('precision',3)}f}".rstrip('0').rstrip('.') if opt.get('precision',3) else opt.get('prefix','')+str(round(step['mm']))
        label+=opt.get('suffix','')
        tf=a.GetTextFormat(0)
        estimate=arrow_fit(length,label,height=tf.CharHeight*1000,width_factor=tf.WidthFactor,fill=fill)
        side=max(int(opt.get('arrow')==1),estimate['arrow'])
        if dim.ArrowSide!=side:
            old=list(a.GetAttachedEntities3 or ())
            dim.ArrowSide=side
            require(not a.IsDangling and dim.ArrowSide==side and same_entities(old,a.GetAttachedEntities3 or ()),'箭头朝向或绑定改变')
            updates.append([k,n,side,estimate])
        opt['arrow']=side
        step['opt']=opt
    return updates

def compact_digits(job,sheet,view_map,dimensions,*,gap=.28,source_em=.582):
    """Offer moderate width adjustment only for an internal numeric string and two limiting lines.
    Prefer an available centred placement. Do not touch title, symbols or intentional outer text.
    """
    result=[]
    for d in dimensions:
        if d['kind'] not in ('h','v'):continue
        k=d['k'];mode=int(d['kind']=='v')
        g=sheet['G'][k]
        a,b=sorted(point(member(g,u),u,mode) for u in d['ref'])
        length=b-a
        if length>9:continue
        x,y=d['xy'];center=d['xy'][mode]
        if abs(center-(a+b)/2)>.14:continue
        ann,=[u for u in view_map[k].GetAnnotations if u.GetName==d['n']and u.GetType==4]
        text=job['text'](ann)
        if len(text)!=1 or not text[0].strip().isdecimal():continue
        t=ann.GetTextFormat(0)
        h=t.CharHeight*1000
        require(h>0 and not ann.IsDangling,'校正前已有悬空或零尺寸')
        # The advance includes white space on both sides. Estimate usable ink width, then verify native strokes.
        natural=source_em*h*(len(text[0].strip())-.34)
        factor=(length-2*gap)/natural
        if factor>=.96:continue
        if factor<.74:
            result.append([k,d['n'],'move',round(length,4)])
            continue
        old=t.WidthFactor
        target=round(factor,3)
        if old<=target+.003:continue
        t.WidthFactor=target
        require(ann.SetTextFormat(0,False,t),'无法在原字号下调整字宽')
        job['move'](ann,x,y)
        now=ann.GetTextFormat(0)
        require(abs(now.CharHeight*1000-h)<.002 and abs(now.WidthFactor-target)<.003 and not ann.IsDangling,'字号或关联改变')
        result.append([k,d['n'],'narrow',round(length,4),round(old,4),round(now.WidthFactor,4),round(h,4)])
    return result
