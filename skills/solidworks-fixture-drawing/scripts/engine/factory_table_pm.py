"""SOLIDWORKS 2021 孔表大小。仅由已核实的专用会话编辑可放弃的工作副本。
调用者负责核实本次隔离会话及工作副本。所有窗口消息仅发给该图的实际视口和属性页。
"""
from factory_table_size import counterbore_text, reconcile, table_sides
from fixture_sheet import require
import time
import re


def _call(obj):
    return obj() if type(obj).__name__=='method' else obj


def _idle(seconds):
    import pythoncom
    stop=time.monotonic()+seconds
    while time.monotonic()<stop:
        pythoncom.PumpWaitingMessages()
        time.sleep(.035)


def _read(tb):
    import pythoncom as c
    from win32com.client import VARIANT
    require(tb.ColumnCount==4 and tuple(tb.GetColumnType(k) for k in range(4))==(103,101,102,105)
            and tb.HoleTable.CombineSameSize,'只处理四列同规格合并原生孔位表')
    rows={};cells={};anchors={};pos={}
    o=tb._oleobj_
    disp=o.GetIDsOfNames('DisplayedText2')
    def get(i,j):return o.Invoke(disp,0,c.DISPATCH_PROPERTYGET,True,i,j,True)
    for row in range(1,tb.RowCount):
        a=VARIANT(c.VT_BYREF|c.VT_I4,0);b=VARIANT(c.VT_BYREF|c.VT_I4,0)
        master=row
        if tb.IsCellMerged(row,3,a,b):
            require(b.value==3,'大小格合并跨列')
            master=a.value
        rows[row]=get(row,0);cells[row]=get(row,3);pos[row]=(get(row,1),get(row,2));anchors[row]=master
    return rows,anchors,cells,pos


def _viewport(doc, owner):
    import ctypes,win32gui as w,win32process as proc
    pid=owner(doc)
    view=_call(doc.ActiveView.GetViewHWnd)
    frame=ctypes.windll.user32.GetAncestor(view,2)
    require(isinstance(pid,int) and pid>0 and proc.GetWindowThreadProcessId(view)[1]==pid
           and proc.GetWindowThreadProcessId(frame)[1]==pid and w.IsChild(frame,view)
           and w.IsWindowVisible(view),'独立工作窗口与所有者不符')
    return pid,frame,view


def _value(h):
    import ctypes,win32gui as w,win32con as k
    buf=ctypes.create_unicode_buffer(4096)
    n=w.SendMessageTimeout(h,k.WM_GETTEXT,len(buf),ctypes.addressof(buf),2,800)[1]
    require(n>0 and n<len(buf)-1,'属性页文本为空或不完整')
    return buf.value


def _size_header(text):
    # The 2021 editor can prefix the button caption with its font size.
    return bool(re.fullmatch(r'(?:<FONT size=[0-9]+(?:[.][0-9]+)?>)?大小',text))


def _active_size(doc,owner):
    import win32gui as w,win32process as proc
    pid,frame,_=_viewport(doc,owner)
    items=[]
    def collect(h,_):
        if w.IsWindowVisible(h) and proc.GetWindowThreadProcessId(h)[1]==pid:
            items.append((h,w.GetParent(h),w.GetClassName(h),w.GetDlgCtrlID(h),w.GetWindowText(h)))
        return True
    w.EnumChildWindows(frame,collect,None)
    editor,=[q for q in items if q[2].upper().startswith('RICHEDIT') and q[3]==1940]
    header,=[q for q in items if q[2]=='Button' and _size_header(q[4])]
    accept,=[q for q in items if q[1]==header[1] and q[2]=='Button' and q[3]==5516]
    require(w.IsChild(header[1],editor[0]) and any(q[1]==editor[1] and '标注尺寸文字'in q[4] for q in items)
            and w.IsWindowEnabled(editor[0]) and w.IsWindowEnabled(accept[0]),'未进入大小属性管理器')
    return editor[0],accept[0],_value(editor[0])


def _select(doc,tb,owner,start,end):
    import win32gui as w,win32con as k
    doc.ClearSelection2(True)
    _idle(.18)
    pid,frame,view=_viewport(doc,owner)
    a=tb.GetAnnotation.GetPosition
    x=a[0]+sum(tb.GetColumnWidth(i)for i in range(3))+.48*tb.GetColumnWidth(3)
    y=a[1]-sum(tb.GetRowHeight(i)for i in range(start))-.47*sum(tb.GetRowHeight(i)for i in range(start,end+1))
    matrix=list(doc.ActiveView.Transform.ArrayData)
    u,v=[round(matrix[9+i]+matrix[12]*(x*matrix[i]+y*matrix[i+3]))for i in range(2)]
    _,_,width,height=w.GetClientRect(view)
    require(2<u<width-2 and 2<v<height-2,'目标格不在图面视口内')
    for msg,arg in [(k.WM_MOUSEMOVE,0),(k.WM_LBUTTONDOWN,1),(k.WM_LBUTTONUP,0)]:
        require(_viewport(doc,owner)==(pid,frame,view),'图纸视口已切换')
        w.PostMessage(view,msg,arg,u|(v<<16))
        _idle(.10)
    _idle(.45)
    return _active_size(doc,owner)


def _accept(doc,owner,h,ok):
    import win32gui as w,win32con as k
    require(_active_size(doc,owner)[:2]==(h,ok),'大小编辑器已变化')
    w.PostMessage(ok,k.BM_CLICK,0,0)
    # A native edit can take longer to commit than opening the same cell.
    # Poll the original editor only. Never send a second click.
    deadline=time.monotonic()+5
    while w.IsWindow(h) and w.IsWindowVisible(h):
        require(time.monotonic()<deadline,'大小属性页未确认')
        _idle(.1)
    doc.ClearSelection2(True)
    _idle(.23)


def _insert(doc,tb,owner,start,end):
    import win32gui as w
    h,ok,before=_select(doc,tb,owner,start,end)
    goal=counterbore_text(before)
    cut=before.index('<HOLE-SPOT>')
    require(before[:cut]+'背面'+before[cut:]==goal,'已有方向文字，需要核实原内容')
    line=len(before[:cut].splitlines())
    require(before[:cut].endswith(('\r','\n')),'沉孔符号前已有其他标注')
    at=w.SendMessage(h,0x00bb,line,0)  # EM_LINEINDEX
    require(0<=cut-at<=line,'沉孔行位置变化')
    require(_active_size(doc,owner)==(h,ok,before),'大小格已切换')
    w.SendMessage(h,0x00b1,at,at)  # EM_SETSEL
    w.SendMessage(h,0x00c2,1,'背面')  # EM_REPLACESEL, never replace linked variables
    _idle(.28)
    require(_value(h)==goal,'原生变量或符号已变更')
    _accept(doc,owner,h,ok)
    require(doc.ForceRebuild3(False) and not doc.Extension.NeedsRebuild2,'大小格改写后重建失败')
    _call(doc.GraphicsRedraw2);_idle(.33)
    h,ok,actual=_select(doc,tb,owner,start,end)
    _accept(doc,owner,h,ok)
    require(goal==actual,'再次选中后变量不一致')
    return before,actual


def apply(doc,tb,pack,by_tag,view,*,owner=None,verify_only=False):
    """Call after completing actual size grouping. Owner must return the leased SOLIDWORKS PID.
    No coordinate or button may be used without confirming the active document and the lease.
    """
    sides=table_sides(pack,by_tag,view)
    rows,anchors,cells,positions=_read(tb)
    def read():
        r,a,c,p=_read(tb)
        require(positions==p and rows==r,'孔号或孔心位置变化')
        return r,a,c
    edits=[]
    def write(first,last):
        require(owner and not doc.IsOpenedReadOnly,'限已登记的工作副本')
        before,actual=_insert(doc,tb,owner,first,last)
        edits.append(dict(first=first,last=last,before=before,actual=actual))
        return before,actual
    linked=_counterbores(doc,tb,pack,by_tag,view,owner,allow_missing_marker=not verify_only)
    out=reconcile(read,write,sides,verify_only=verify_only)
    out['variables']=edits
    if any(g.get('kind')=='partial' and g.get('table') and g.get('view')==view
           for g in pack.get('groups',())):
        pilots=apply_pilots(doc,tb,pack,by_tag,view,owner=owner,verify_only=verify_only)
        out['pilots']=pilots
        out['edited']+=pilots['edited']
        # Modifying a merged native cell may cause adjacent counterbore text to regenerate.
        if pilots['edited']:
            require(reconcile(read,write,sides,verify_only=True)['edited']==0,'沉孔原格发生变化')
    if out['edited']:
        linked=read_linked(doc,tb,pack,by_tag,view,owner=owner)
    out['counterbores']=linked
    out['counterbore_tags_checked']=sum(len(row['tags']) for row in linked)
    out['scope']='沉孔主格原生变量及当前显示值。孔号与孔口须按本次坐标另核，未验证后续改模联动。'
    return out


def counterbore_issues(g,raw,shown,*,allow_missing_marker=False):
    """Report independent defects without changing either native string."""
    from factory_holes import content
    from factory_table_size import validate_size
    require(isinstance(raw,str) and isinstance(shown,str),'缺少沉孔大小格原文或显示值')
    issues={}
    # Ignore only known direction text at its designated position for the
    # field comparisons. Never use these temporary strings for a native edit.
    def fields(text):
        text=re.sub(r'(?<=[\r\n])(?:背面|反面)+(?=<HOLE-SPOT>)','',text)
        return re.sub(r'(?:[ \t]+远端)+[ \t]*\Z','',text)
    try:
        counterbore_text(fields(raw),rear=False,kind=g['kind'])
    except ValueError as exc:
        issues['变量']=str(exc)
    try:
        content(dict(g,reverse=False),fields(shown))
    except ValueError as exc:
        issues['显示值']=str(exc)
    try:
        rear=g['reverse']
        far=raw.count('远端')
        require(far==shown.count('远端') and (not far or
                (rear and far==1 and all(t.rstrip().endswith('远端') for t in (raw,shown)))),
                '远端标记重复、位置错误或与进刀面冲突，请人工核对')
        if allow_missing_marker and rear and '背面' not in shown:
            rear=False
        for text in (shown,raw):
            validate_size(text,rear=rear)
    except ValueError as exc:
        issues['方向']=str(exc)
    return issues


def _counterbores(doc,tb,pack,by_tag,view,owner,*,allow_missing_marker=False):
    from factory_table_size import size_groups
    before=_read(tb)
    rows,anchors,cells,_=before
    sides=table_sides(pack,by_tag,view)
    size_groups(rows,anchors,sides)
    by_rim={rim:g for g in pack['groups'] if g.get('table') and g['view']==view and g.get('cb')
            for rim in g['rims']}
    groups=size_groups(rows,anchors,{tag:rim in by_rim for tag,rim in by_tag.items()})
    result=[]
    for first,last,tags in groups:
        g=by_rim[by_tag[tags[0]]]
        require(all(by_rim[by_tag[t]] is g for t in tags),'大小格跨越不同沉孔加工组')
        kind=g.get('kind')
        require(kind in ('cb','blind_cb') and g.get('d',0)>0 and 'pilot' in g
                and (g['pilot'] is None if kind=='cb' else (g['pilot'] or 0)>0),
                '缺少沉孔底径或实体终止依据')
        shown=cells[first]
        # Even accepting an untouched editor can regenerate the far-side label.
        # Leave duplicated direction text for manual review without opening it.
        if shown.count('远端')>1 or shown.count('背面')+shown.count('反面')>1:
            raise ValueError(f"沉孔 {', '.join(tags)}【方向】标记重复，未打开该格核对变量，请人工核对")
        h,ok,raw=_select(doc,tb,owner,first,last)
        _accept(doc,owner,h,ok)
        issues=counterbore_issues(g,raw,shown,allow_missing_marker=allow_missing_marker)
        if issues:
            why='，'.join(f'【{key}】{issue}' for key,issue in issues.items())
            raise ValueError(f"沉孔 {', '.join(tags)} 核对失败，{why}")
        result.append(dict(tags=tags,raw=raw,shown=shown))
    require(_read(tb)==before,'查看原生尺寸后表格内容发生变化')
    return result


def read_linked(doc,tb,pack,by_tag,view,*,owner):
    """Check both faces against current groups, displayed values and native Size fields.

    The caller must rebuild and match by_tag from the current table coordinates.
    This is a snapshot, not proof that a future model change will propagate.
    """
    return _counterbores(doc,tb,pack,by_tag,view,owner)


def snapshot(tb,members,points):
    """Store each tag's actual size master. Hidden child cells can still return old, unprefixed text."""
    rows,anchors,cells,positions=_read(tb)
    require(set(members)==set(rows.values()) and len(rows)==len(members),'孔表标记对不上模型')
    by_master={tag:rows[anchors[row]] for row,tag in rows.items()}
    require(all(by_master[master]==master for master in by_master.values()),'孔表合并关系异常')
    result={'by':dict(members),'pts':points,'anchors':by_master}
    return result


def apply_pilots(doc,tb,pack,by_tag,view,*,owner=None,verify_only=False):
    """Only for a verified full-diameter exit and finite thread, never a drill-point exit."""
    from factory_table_size import size_groups,through_pilot_text
    from factory_holes import content
    sides=table_sides(pack,by_tag,view)
    loc={p['rim']:p for p in pack['located'] if p['view']==view and p.get('table')}
    partial={j:g for g in pack['groups'] if g['table'] and g['view']==view and g['kind']=='partial' for j in g['rims']}
    rows,anchors,cells,positions=_read(tb)
    changes=[]
    for start,end,tags in size_groups(rows,anchors,{t:by_tag[t] in partial for t in sides}):
        rims=[by_tag[tag] for tag in tags]
        g=partial[rims[0]]
        require(all(partial[j] is g and loc[j]['through'] and loc[j]['exit'] is not None and
                    loc[j]['thread_depth']>0 and loc[j]['pilot'] is None and not loc[j]['reverse']
                    for j in rims),'底孔出口或同组有效牙深不能确认')
        shown=cells[start]
        if '通孔' in shown or '贯穿' in shown:
            content(g,shown)
            continue
        require(not verify_only and owner and not doc.IsOpenedReadOnly,'原生大小格中仍保留无效钻深')
        import win32gui as w
        h,ok,raw=_select(doc,tb,owner,start,end)
        target=through_pilot_text(raw)
        require(raw!=target and raw.endswith('<hw-tapdrldepth>') and _active_size(doc,owner)==(h,ok,raw),
                '底孔段已存在其他内容或当前格已变化')
        offset=w.SendMessage(h,0x00bb,1,0)+raw.splitlines()[1].index('<HOLE-DEPTH>')
        require(offset>0,'底孔行定位失败')
        w.SendMessage(h,0x00b1,offset,-1)
        w.SendMessage(h,0x00c2,1,'通孔')
        _idle(.28)
        require(_value(h)==target,'保留的孔向导尺寸或变量不正确')
        _accept(doc,owner,h,ok)
        require(doc.ForceRebuild3(False) and not doc.Extension.NeedsRebuild2,'孔表重建失败')
        _call(doc.GraphicsRedraw2);_idle(.32)
        h,ok,actual=_select(doc,tb,owner,start,end)
        _accept(doc,owner,h,ok)
        require(actual==target,'原生底孔文字未保存')
        nxt,groups,updated,coords=_read(tb)
        require(rows==nxt and groups==anchors and positions==coords and
                all(updated[r]==cells[r] for r in rows if r!=start),'底孔处理改变了其他孔的标注')
        content(g,updated[start])
        cells=updated
        changes.append(dict(tags=tags,before=raw,actual=actual))
    return dict(checked=len(partial),edited=len(changes),variables=changes)
