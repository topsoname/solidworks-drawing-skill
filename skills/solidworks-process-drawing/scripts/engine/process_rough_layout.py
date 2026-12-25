"""Planning checks for actual material and visible rough-stage views, in mm."""
from decimal import Decimal
from math import isfinite

if __package__:
    from . import process_inclined_profile as inclines
else:
    import process_inclined_profile as inclines


def stock_diameter(ends, side_stock, *, internal=False, actual=None):
    """Verify a constant-diameter blank over a deferred conical surface.
    ends must enclose the actual turned interval, including any axial shift.
    Corner blends and the rest of the solid still need a volume comparison.
    """
    def mm(v,positive=True):
        if isinstance(v,bool) or not isinstance(v,(int,float,Decimal)) or not isfinite(v) or v<0 or positive and v==0:
            raise ValueError('尺寸和余量须为有限的实数，直径须为正')
        return Decimal(str(v))
    if type(internal) is not bool or len(ends)!=2:
        raise ValueError('须给出两端直径和内外圆方向')
    allowance=mm(side_stock,False)
    a,b=map(mm,ends)
    limit=min(a,b)-2*allowance if internal else max(a,b)+2*allowance
    if limit<=0:
        raise ValueError('内孔不能满足余量，需要重新确认是否保留实心')
    current=limit if actual is None else mm(actual)
    remaining=[(d-current)/2 if internal else (current-d)/2 for d in (a,b)]
    if min(remaining)<allowance:
        raise ValueError('直柱未覆盖两端及全长最小余量')
    return dict(diameter=float(current),limit=float(limit),minimum_stock=float(min(remaining)),
                end_stock=[float(t) for t in remaining])


def overall_dimensions(extents, dimensions, bindings, *, tolerance=1e-4):
    """Compare model extents to distinct, associated overall measurements in mm.

    Bindings come from the native edge/axis check. A matching local dimension
    or a sum of axial steps cannot be substituted for a missing overall.
    """
    if set(extents) not in ({'length','diameter'},{'length','width','thickness'}):
        raise ValueError('最大外形应为总长和最大外径，或长、宽、厚')
    if set(bindings)!=set(extents) or len(set(bindings.values()))!=len(extents):
        raise ValueError('缺少独立的外形尺寸')
    if isinstance(tolerance,bool) or not isfinite(tolerance) or tolerance<0:
        raise ValueError('无效的测量分辨率')
    result={}
    for role,limit in extents.items():
        name=bindings[role]
        measured=dimensions.get(name)
        if (not all(isinstance(x,(int,float,Decimal)) and not isinstance(x,bool)
                    and isfinite(x) and x>0 for x in (measured,limit))
                or abs(float(limit)-float(measured))>tolerance):
            raise ValueError('最大外形尺寸缺失或不符 '+role)
        result[role]=measured
    return result


def _print_difference(changes,hidden):
    """Pick one identifiable edge, preferring a visible span on the actual model."""
    from fractions import Fraction
    def ink(s):
        if s is None:
            return None
        style=s['style']
        if style not in ('visible','hidden'):
            raise ValueError('投影线型无效')
        return style if hidden or style=='visible' else None
    best=None
    for row in changes:
        before,after=ink(row['before']),ink(row['after'])
        if before==after:
            continue
        (x,y),(u,w)=row['line_mm']
        try:
            length2=(Fraction(x)-Fraction(u))**2+(Fraction(y)-Fraction(w))**2
        except (ZeroDivisionError,TypeError,ValueError) as exc:
            raise ValueError('投影边的端点无效') from exc
        if not length2:
            raise ValueError('区分结构的投影边不能退化为点')
        rank=(after=='visible',after is not None,length2)
        if best is None or rank>best[0]:
            best=rank,dict(before_ink=before,after_ink=after,change=row)
    return best[1] if best else None


def _shape_views(views,stage,*,checkpoints=None):
    """Keep a projection when it resolves a known ambiguity of this operation.

    The input is a paired project report, with the actual operation model
    second. An observed change of owner alone never changes the printed line.
    """
    if __package__:
        from .process_projection import frames
    else:
        from process_projection import frames

    pairs=stage['shape_checks']
    source=stage.get('source')
    if (stage.get('drawing_kind')!='rough' or not isinstance(pairs,dict) or not pairs
            or not isinstance(source,dict) or set(source)!={'model_digest','config','geometry_signature'}
            or not all(isinstance(x,str) and x.strip() for x in source.values())
            or not isinstance(stage.get('setup_view'),dict)):
        raise ValueError('粗加图形状对照需要本序模型、配置、几何和视向')
    axes=frames(stage['setup_view'])
    evidence={}
    for name,analysis in pairs.items():
        if (not isinstance(name,str) or not name.strip() or not isinstance(analysis,dict)
                or analysis.get('units')!='mm' or len(analysis.get('sources',()))!=2
                or analysis['sources'][-1]!=source or set(analysis.get('views',{}))!=set(axes)
                or any(tuple(analysis['views'][k]['basis'])!=b for k,b in axes.items())):
            raise ValueError('形状对照的本序模型、配置或六向投影不符')
        options=[]
        for i,v in enumerate(views):
            if v.get('kind','main') not in ('main','end','projected'):
                continue
            key=v.get('projection')
            hidden=v.get('hidden_lines',False)
            if key not in axes or type(hidden) is not bool:
                raise ValueError('形状对照须指明基本视向和虚线显示状态')
            edge=_print_difference(analysis['views'][key]['changes'],hidden)
            if edge:
                options.append(dict(view=i,projection=key,hidden_lines=hidden,**edge))
        if not options:
            other=[]
            for key,row in analysis['views'].items():
                if _print_difference(row['changes'],False):
                    other.append(key)
                elif _print_difference(row['changes'],True):
                    other.append(key+'（须显示虚线）')
            hint='可核对 '+'、'.join(other) if other else '六向投影均未分清，需检查剖切或量取依据'
            if checkpoints is None:
                raise ValueError('现有二维视图不能区分本序结构 '+name+'，'+hint)
            checkpoints.append(dict(feature=name,directions=other,applied=False))
        evidence[name]=options
    return evidence


def _matches_reference(views, stage):
    """A simpler workpiece may omit views. Keep the remaining order and directions."""
    order=stage.get('reference_order',())
    directions=stage.get('reference_projections')
    if not isinstance(order,(list,tuple)) or not all(isinstance(k,str) and k.strip() for k in order):
        raise ValueError('同类工艺参考图的视图次序无效')
    if directions is None:
        directions=[None]*len(order)
    elif (not order or not isinstance(directions,(list,tuple)) or len(directions)!=len(order)
          or not all(k in (None,'F','U','R','L','B','D') for k in directions)):
        raise ValueError('参考图的基本视向须与视图次序一一对应')
    if not order:
        return True
    remaining=iter(zip(order,directions))
    return all(any(k==v.get('kind','main') and (d is None or d==v.get('projection'))
                   for k,d in remaining) for v in views)


def stage_views(plan, required, stage, *, keep_iso=False):
    """Check supplementary geometry after selecting the reference-based layout."""
    result=_stage_views(plan,required,stage)
    views=plan['views']
    if stage.get('reference_order') and 'shape_checks' in stage:
        pending=[]
        result['shape_checks']=_shape_views(views,stage,checkpoints=pending)
        if pending:
            result['shape_checkpoints']=pending
    profile=inclines.review(stage,views)
    if profile is not None:
        result['profile_review']=profile
    return result


def _stage_views(plan, required, stage):
    """Test removal of each visible view against current-operation evidence.

    A parent without dimensions may locate a real section or detail. The
    finished drawing is only a cross-check. An extra operation-specific view
    needs a reason even if a larger sheet would fit it.
    """
    kind=stage.get('drawing_kind')
    if kind not in ('rough','plate_blanking'):
        raise ValueError('先区分粗加图和板类下料图，其他图种另按本序要求选图')
    required=set(required)
    views=plan['views']
    kinds=[v.get('kind','main') for v in views]
    features=[required.intersection(v['features']) for v in views]
    internal=set(stage.get('internal_features',()))
    if not required or not views or set().union(*features)!=required or not internal<=required:
        raise ValueError('缺少本序加工、检验或定位依据')
    parents=set()
    for i,v in enumerate(views):
        if v.get('visible',True) is not True:
            raise ValueError('隐藏视图不得承担可见的标注')
        if kinds[i]=='section' and not (features[i]&internal):
            raise ValueError('无本序内部结构需要剖切')
        if kinds[i] in ('section','detail','projected'):
            parent=v.get('parent')
            if type(parent) is not int or parent<0 or parent>=i:
                raise ValueError('剖视、局部和投影视图须能追溯至先建立的母图')
            if kinds[i] in ('section','detail'):
                parents.add(parent)
            if kinds[i]!='detail' and v.get('aligned') is not True:
                raise ValueError('缺少原生对齐关系')
    # With a process reference, comparisons are post-selection checks only.
    shape=_shape_views(views,stage) if 'shape_checks' in stage and not stage.get('reference_order') else {}
    sole={items[0]['view'] for items in shape.values() if len(items)==1}
    unique=[]
    for i,current in enumerate(features):
        lost=current.difference(*(members for j,members in enumerate(features) if j!=i))
        if not lost and i not in parents and i not in sole:
            raise ValueError('存在不提供独有信息的重复视图')
        unique.append(sorted(lost))
    def explains(key):
        value=plan.get(key)
        return isinstance(value,str) and bool(value.strip())
    picture=plan.get('isometric')
    iso=picture is not None
    if iso and kind=='rough':
        # A candidate carried over from another part may be too large. Refit
        # the pictorial itself after 2-D selection, keeping the working views.
        if (not isinstance(picture,(tuple,list)) or len(picture)!=4 or
                not all(type(v) in (int,float) and isfinite(v) for v in picture)):
            raise ValueError('轴测小图须给出有效的纸面范围')
        x,y,u,v=picture
        a,b,c,d=plan['frame']
        fixed=list(plan.get('reserved',()))+[row['box'] for row in views]
        iso=(a<=x<u<=c and b<=y<v<=d and
             not any(x<r and l<u and y<t and s<v for l,s,r,t in fixed))
    # The operator's thumbnail is fitted after the dimensioned drawing. It
    # never counts towards the number of necessary working projections.
    if kind=='rough' and any(k in ('isometric','iso','pictorial') for k in kinds):
        raise ValueError('轴测小图只供识别，不能代替二维视图或承担标注')
    matches=_matches_reference(views,stage)
    if not matches and not explains('reference_reason'):
        raise ValueError('与同类工艺参考图的视图顺序或视向不符')
    count=len(views)+int(iso)
    finished=stage.get('finished_views') if kind=='rough' else None
    if finished is not None:
        if type(finished) is not int or finished<1:
            raise ValueError('成品图的可见视图数无效')
        if len(views)>finished and not explains('extra_reason'):
            raise ValueError('视图多于成品图，需复查本序新增的表达内容')
    return dict(drawing_kind=kind,count=count,unique=unique,
                **({} if matches else dict(reference_exception=plan['reference_reason'])),
                **(dict(shape_checks=shape) if shape else {}),parents=sorted(parents),finished=finished,
                working_views=len(views),extra_reason=plan.get('extra_reason') if finished and len(views)>finished else None,
                pictorial=('check_native' if iso else 'fit_after_2d') if kind=='rough' else None)


def choose_sheet(options, required, *, keep_iso=False, stage=None):
    """Rank feasible plans after the actual view, association and lettering checks.
    A rough drawing is ranked entirely by its working views. Fit the separate
    pictorial after the drawing is complete. Other stages retain their policy.
    """
    if not required or isinstance(required,str) or type(keep_iso) is not bool:
        raise ValueError('必须明确本序要求和轴测图选项')
    required=set(required)
    valid=[]
    reasons=[]
    for index,p in enumerate(options):
        sheet=p['paper']
        if sheet not in ('A4','A3','A2','A1','A0') or p['readable'] is not True:
            continue
        iso=p.get('isometric')
        rough=stage is not None and stage.get('drawing_kind')=='rough'
        if keep_iso and iso is None and not rough:continue
        left,low,right,high=p['frame']
        if not all(map(isfinite,(left,low,right,high))) or right<=left or high<=low:
            raise ValueError('图框有效区无效')
        views=p['views']
        if not views or not set(required)<=set().union(*(v['features'] for v in views)):
            continue
        if stage is not None:
            try:evidence=_stage_views(p,required,stage)
            except ValueError as exc:
                reasons.append(str(exc))
                continue
        boxes=[v['box'] for v in views]+([] if rough or iso is None else [iso])
        if not all(all(map(isfinite,(a,b,c,d))) and left<=a<c<=right and low<=b<d<=high for a,b,c,d in boxes):
            continue
        if any(min(c,g)>max(a,e) and min(d,h)>max(b,f)
               for i,(a,b,c,d) in enumerate(boxes)
               for e,f,g,h in boxes[:i]+list(p.get('reserved',()))):
            continue
        width,height=right-left,high-low
        a,b,c,d=(fn(q[j] for q in boxes) for j,fn in enumerate((min,min,max,max)))
        slack=abs((a-left)-(right-c))/width+abs((b-low)-(high-d))/height
        used=sum((c-a)*(d-b) for a,b,c,d in boxes)/(width*height)
        if rough:
            # At the same format and working-view count, a real visible flank
            # is easier to recognize than the absence of a buried shoulder.
            ranks={'visible':0,'hidden':1,None:2}
            differences=[min(ranks[row['after_ink']] for row in witnesses)
                         for witnesses in evidence.get('shape_checks',{}).values()]
            score=('reference_exception' in evidence,4-int(sheet[1]),len(views),
                   differences.count(2),differences.count(1),
                   slack+1-used,int(iso is not None),index)
        else:
            score=(4-int(sheet[1]),len(boxes),int(iso is not None),slack+1-used,index)
        valid.append((score,p))
    if not valid:
        if reasons:raise ValueError('，'.join(dict.fromkeys(reasons)))
        raise ValueError('没有能完整表达且可读的图幅与视图组合')
    return min(valid,key=lambda pair:pair[0])[1]


def review_layout(data):
    """Read-only entry for the two supported kinds of rough-stage shop drawing."""
    if not isinstance(data,dict) or data.get('units')!='mm':
        raise ValueError('需要以 mm 为单位的本序出图方案')
    try:
        stage=data['stage']
        if not isinstance(stage,dict) or stage.get('drawing_kind') not in ('rough','plate_blanking'):
            raise ValueError('该入口只核对粗加图或板类下料图')
        spec=data['overall']
        overall=overall_dimensions(spec['extents'],spec['measurements'],spec['bindings'])
        if stage['drawing_kind']=='plate_blanking' and 'thickness' not in overall:
            raise ValueError('板类下料须核对实际板厚')
        features=data['required_features']
        if (not isinstance(features,list) or not all(isinstance(k,str) and k.strip() for k in features)
                or len(features)!=len(set(features)) or not set(spec['bindings'].values())<=set(features)):
            raise ValueError('视图必须覆盖实际最大外形及本序加工和检验项目')
        opts=data['paper_options']
        if not isinstance(opts,list) or not opts:
            raise ValueError('未给出可比较的图幅方案')
        keep=data.get('keep_isometric',False)
        chosen=choose_sheet(opts,features,keep_iso=keep,stage=stage)
        evidence=stage_views(chosen,features,stage,keep_iso=keep)
        return dict(status='review_only',released=False,approved=False,overall=overall,
                    selected=next(i for i,p in enumerate(opts) if p is chosen),
                    paper=chosen['paper'],view_review=evidence)
    except (KeyError,AttributeError,TypeError,IndexError,OverflowError) as exc:
        raise ValueError('视图、图框、标注或工序资料不完整') from exc
