"""从模型证据重建孔口后，逐项对照原生工程图。仅离线分析，不操作 SOLIDWORKS。

compare(model, reference, policy, *geometry) 接收同一零件、配置、各图纸的快照。
entry_edge 是本次几何中的候选边，写图时仍需按实体面和视图变换再次选取。
proposed 仅为可读对照，真实标注应使用原生尺寸及异型孔向导变量。
"""
from collections import Counter, defaultdict
from math import dist, hypot, tan
from pathlib import Path
import json
import re

import turret_mount_holes as mh
from thread_specs import callout,split_grade,with_grade


EPS = .0015
DIA, DEP = '<MOD-DIAM>', '<HOLE-DEPTH>'
NUM = r'(\d+(?:\.\d+)?)'
_D = re.compile(r'(<HOLE-(?:SPOT|SINK)>)?\s*<MOD-DIAM>\s*'+NUM+
                r'(?:\s*<HOLE-DEPTH>\s*'+NUM+r')?',re.I)


def parse_callout(text):
    """分别解读显示的牙深、底孔、沉孔。保留换行顺序变化和数量前缀。"""
    text = text.replace('Ø',DIA).replace('Φ',DIA).replace('φ',DIA).replace('⌀',DIA).replace('↧',DEP)
    count,spec,grade,depth=callout(text)
    if not spec:
        # Some templates place the pilot on the upper line.
        found=[p for line in text.splitlines() if (p:=callout(line))[1]]
        if len(found)==1:
            n,spec,grade,depth=found[0]
            if n>1:count=n
    sizes = {}
    for tag,d,v in _D.findall(text):
        k = 'spot' if 'SPOT'in tag else 'sink' if 'SINK'in tag else 'bore'
        sizes[k] = dict(diameter=float(d), depth=float(v) if v else None)
    return dict(count=count,spec=spec,grade=grade,thread_depth=depth,
                even='均布' in text,**sizes)


def _text(row):
    return ''.join(t[0] for t in row.get('text',()) if t)


def _normal(view):
    m = view['mat']
    return mh._unit([m[i] for i in (2,5,8)])


def _aligned(a,b):
    return mh._dot(a,b)>.999999


def _close(a,b):
    return a is not None and b is not None and abs(a-b)<EPS


def _on_axis(row,p,n):
    delta = mh._delta(row['origin'],p)
    return abs(mh._dot(n,row['normal']))>.999999 and hypot(*mh._shift(delta,n,-mh._dot(delta,n)))<EPS


def _targets(a):
    for t in a.get('targets',()):
        if t and t[0]=='edge':
            yield from t[2]
        elif t and t[0]=='silhouette' and t[-1] and t[-1][0]=='face':
            yield t[-1]


def _curve(a):
    return next((t[1] for t in a.get('targets',()) if t[0]=='edge'),None)


def _expand_wizard(w):
    return {k:v for k,v in w.items() if k not in ('codes','type')}


def _key(n,k):
    return n+'/'+k


def _fmt(x):
    return f'{x:g}'


def _diameter(d,depth):
    return DIA+_fmt(d)+(DEP+_fmt(depth) if depth is not None else '')


def _delta(code,old,new,detail,level='change'):
    return dict(code=code,old=old,new=new,detail=detail,level=level)


class _Index:
    def __init__(self,model,reference,policy,geometry,recognized):
        raw = model if isinstance(model,dict) else vars(model)
        self.doc = recognized or mh.analyze(raw)
        ff = raw['faces']
        self.faces = ({int(i):f for i,f in ff.items()} if isinstance(ff,dict) else {f['j']:f for f in ff})
        wz = raw['wizards']
        self.wizard = {}
        for w in wz.values() if isinstance(wz,dict) else wz:
            for i in w.get('codes',()):
                if i in self.faces and self.faces[i]['ft']==w['feature']:
                    self.wizard[i] = w
        self.holes = {h['face']:h for h in self.doc['holes']}
        self.scope = defaultdict(list)
        self.direct = {}
        self.group = {}
        self.parents = {}
        for j,h in self.holes.items():
            w = self.wizard.get(h.get('seed_face',j))
            if w is not None:
                self.wizard[j] = w
                self.scope[id(w)].append(j)
            for z in h.get('segments',[j]):
                self.direct[z] = j
            if h['counterbore']:
                self.direct[h['counterbore']['face']] = j
            for c in h.get('chamfers',()):
                self.direct[c['face']] = j
            if h.get('coaxial_port') is not None:
                self.parents[j] = h['coaxial_port']
        self.pipes = {p['face']:p for p in self.doc['passages']}
        self.axis_index = defaultdict(list)
        for i,f in self.faces.items():
            if f['code'][0] in (mh.CYL,mh.CONE):
                self.axis_index[f['code'][0]].append(i)
        self.associated = defaultdict(set)
        for j,p in self.pipes.items():
            for key in ('recess','partial_recess'):
                if p.get(key):
                    self.associated[p[key]['face']].add(j)
            for stage in p.get('levels',()):
                if 'face' in stage:
                    self.associated[stage['face']].add(j)
        for f in self.doc['families']:
            for j in f['members']:
                self.group[j] = f
        self.geos,self.adj,self.views = {},{},{}
        for page in geometry:
            for n,v in page['geo'].items():
                if n in self.geos:
                    raise ValueError('重复视图标识 '+n)
                self.geos[n] = {int(i):r for i,r in v.items()}
                self.adj[n] = {int(i):a for i,a in page['adj'][n].items()}
                self.views[n] = page['views'][n]
        # Hidden annotations cannot cover a hole or duplicate a visible dimension.
        # Legacy geometry-only snapshots omit visibility.
        self.ann = {(n,k):a for n,r in policy['items'].items() for k,a in r['ann'].items()
                    if a.get('visible',1)==1}
        self.native,self.pos,self.sheets = {},{},{}
        for sheet,page in reference.items():
            for n,v in page['views'].items():
                if n not in self.views:
                    continue
                self.sheets[n] = sheet
                self.pos[n] = v.get('pos')
                if (v.get('cfg') is not None and raw.get('config') is not None and
                    v['cfg']!=raw['config']):
                    raise ValueError('零件配置不一致 '+n)
                if v.get('mat') and any(abs(a-b)>1e-7 for a,b in zip(v['mat'],self.views[n]['mat'])):
                    raise ValueError('原图与投影视图变换不一致 '+n)
            for n,rows in page['ann'].items():
                for r in rows:
                    if r.get('t')==4 and (n,r['n']) in self.ann:
                        self.native[n,r['n']] = r
        self.entries = defaultdict(list)
        self.visible = defaultdict(list)
        self._index_edges()
        self.patterns = {j:g for g in self.doc['patterns'] for j in g['members']}
        self.terminations = {h['face']:t for h in self.holes.values() if (t:=_channel_at_end(self,h))}

    def _index_edges(self):
        for n,g in self.geos.items():
            normal = _normal(self.views[n])
            if self.views[n].get('type')==2:
                continue
            for i,r in g.items():
                if r[1]!='c' or not _close(r[5],360.) or len(r)<10:
                    continue
                m = self.views[n]['mat']
                # Side and oblique views may append a projected ellipse after the 3D center.
                center = r[9]
                calculated = [sum(center[j]*m[3*j+k]for j in range(3))*m[12]+m[9+k]*1000
                              for k in range(3)]
                if dist(calculated,[r[2],r[3],r[6]])>EPS:
                    continue
                adj = self.adj[n].get(i,())
                for q in adj:
                    j = self.direct.get(q)
                    if j is None:
                        continue
                    h = self.holes[j]
                    if not _aligned(normal,h['normal']):
                        continue
                    step = h['counterbore'] or h
                    if not _close(r[4],step['diameter']) or step['face']!=q:
                        continue
                    p = h['entry']
                    host = h['entry_face']
                    if h.get('chamfers'):
                        p = mh._shift(p,h['normal'],-h['chamfers'][0]['axial'])
                        host = h['chamfers'][0]['face']
                    if p is None or host not in adj or dist(p,center)>EPS:
                        continue
                    e = dict(view=n,edge=i,face=q,host=host,center=center,diameter=r[4],
                             xy=r[2:4],normal=[round(x,7)for x in normal])
                    self.entries[j].append(e)
                    self.visible[n].append(j)

    def best(self,j,n):
        choices = self.entries.get(j,())
        primary = [x for x in choices if x['view']==n]
        if len(primary)==1:
            return primary[0]
        return choices[0] if len(choices)==1 else None

    def face_id(self,z,section):
        if not z or z[0]!='face' or z[1] not in (mh.CYL,mh.CONE):
            return None
        _,kind,area,box,props = z
        exact,matches = [],[]
        for j in self.axis_index[kind]:
            f = self.faces[j]
            if len(f['props'])!=len(props) or any(abs(a-1000*b)>EPS for a,b in zip(f['props'],props)):
                continue
            if _close(area,f['code'][1]) and all(_close(a,b) for a,b in zip(f['code'][2],box)):
                exact.append(j)
            elif section:
                # 剖切后裁掉一部分圆柱。轴线和真实半径仍保持不变。
                full = f['code'][2]
                if all(box[k+3]>=full[k]-EPS and full[k+3]>=box[k]-EPS for k in range(3)):
                    matches.append(j)
        if exact:
            return exact[0] if len(exact)==1 else None
        return matches[0] if len(matches)==1 else None

    def target(self,n,a,parsed):
        curve = _curve(a)
        normal = _normal(self.views[n])
        trimmed = self.views[n].get('type')==2
        matched = {self.face_id(z,trimmed) for z in _targets(a)}-{None}
        ids = set()
        for i in matched:
            direct = self.direct.get(i)
            if direct is not None:
                ids.add(direct)
            # Rc 引线有时挂在锥孔内部的圆柱边，须同轴追溯本向导的真实入口。
            if i in self.wizard:
                f = self.faces[i]
                for j in self.scope[id(self.wizard[i])]:
                    if _on_axis(self.holes[j],f['props'][:3],mh._axis(f)):
                        ids.add(j)
        if curve and curve[0]=='circle':
            ids = {j for j in ids if _on_axis(self.holes[j],curve[1],curve[2])}
        if not trimmed:
            ids = {j for j in ids if _aligned(normal,self.holes[j]['normal']) or
                   (self.holes[j]['counterbore'] and mh._dot(normal,self.holes[j]['normal'])<-.999999)}
        if len(ids)>1:
            spec = parsed['spec']
            if spec:
                ids = {j for j in ids if split_grade(self.holes[j]['spec'])[0]==spec}
            else:
                # 长钻与 Rc 的小径交界圆同时支持两个特征。仅在不同层直径唯一时分配。
                diameter = parsed.get('bore',{}).get('diameter')
                ids = {j for j in ids if _close(self.holes[j]['diameter'],diameter) and
                       self.holes[j]['kind']!='pipe' and self.parents.get(j) in ids}
        source = 'section_axis' if trimmed else 'adjacent_faces'
        if not matched and curve and curve[0]=='circle' and not any(_targets(a)):
            # 只允许由唯一向导起算圆恢复。禁止按最近屏幕坐标或相似直径猜。
            ids = {j for j,h in self.holes.items()
                   if _aligned(h['normal'],normal) and abs(mh._dot(curve[2],normal))>.999999
                   and dist(h['origin'],curve[1])<EPS and _close(h['diameter'],2*curve[3])
                   and (not parsed['spec'] or split_grade(h['spec'])[0]==parsed['spec']) and self.best(j,n)}
            source = 'wizard_origin'
        return (next(iter(ids)) if len(ids)==1 else None),source,sorted(matched)

    def members(self,j):
        h = self.holes[j]
        w = self.wizard[j]
        choices = self.scope[id(w)]
        if h['kind']=='thread' and j in self.patterns:
            return sorted(self.group[j]['members'])
        if h['kind']=='thread':
            # 同一向导的交叉孔仍有钻尖和同一端面时可核对孔数，保留局部相交异常。
            def key(g):
                nominal = g['nominal_bore_depth'] if g['bore_through'] is not True else None
                return (g['spec'],g['diameter'],g['nominal_thread_depth'],nominal,g.get('entry_offset'),
                        g['bore_through'] is True,g['tap_through'] is True)
            return sorted(q for q in choices if key(self.holes[q])==key(h) and
                          self.holes[q]['entry'] is not None and h['entry'] is not None and
                          mh._station(self.holes[q])==mh._station(h)) or [j]
        if h['kind']=='pipe' or j in self.parents:
            return sorted(q for q in choices if self.holes[q]['kind']==h['kind'] and
                          self.holes[q]['diameter']==h['diameter'] and
                          _aligned(self.holes[q]['normal'],h['normal']))
        return sorted(self.group.get(j,{'members':[j]})['members'])



def _channel_at_end(x,h):
    """仅判断向导终点落入哪条横向内孔，不把相交点、近侧壁或轴距作为钻深。"""
    depth = h.get('nominal_bore_depth')
    if not depth or h['bore_through'] is not None or h.get('design_tip') is not None:
        return None
    if h['kind']=='pipe':
        if h['bore_depth'] is not None:
            return None
        d = h['tap_drill_diameter']
    elif h['kind']=='plain':
        if h.get('channel'):
            return None
        if h['face'] in x.parents:
            stage = next(v for v in x.pipes[x.parents[h['face']]]['drills'] if v['face']==h['face'])
            if stage['depth_from_port'] is not None or stage.get('superseded'):
                return None
        d = h['diameter']
    else:
        return None
    if not d:
        return None
    n = h['normal']
    end = mh._shift(h['origin'],n,-depth)
    matches = []
    for j in x.axis_index[mh.CYL]:
        f = x.faces[j]
        if not f.get('rev') or f['props'][6]<d/2-EPS:
            continue
        box = f['code'][2]
        if any(end[i]<box[i]-EPS or end[i]>box[i+3]+EPS for i in range(3)):
            continue
        axis = mh._axis(f)
        if abs(mh._dot(axis,n))>1e-6:
            continue
        g = mh._tube(f)
        bounds = sorted(mh._dot(mh._delta(g[tip],end),axis) for tip in ('start','stop'))
        if bounds[0]>-EPS or bounds[1]<EPS:
            continue
        delta = mh._delta(end,f['props'][:3])
        radial = mh._shift(delta,axis,-mh._dot(delta,axis))
        a = mh._dot(radial,n)
        b = hypot(*mh._shift(radial,n,-a))
        if hypot(a,b+d/2)>f['props'][6]+EPS:
            continue
        ports = _axis_ports(x,j)
        matches.append(dict(face=h['face'],nominal_depth=depth,endpoint=mh._point(end),
                            host_face=j,host_diameter=g['diameter'],
                            host_port=ports[0] if len(ports)==1 else None,
                            center_distance=round(hypot(a,b),3),candidate_only=True,
                            reason='向导轴向终点落入横向孔的圆柱范围，局部缺失钻尖，不能据此改判通孔'))
    return matches[0] if len(matches)==1 else None

def _actual(x,j,n):
    h = x.holes[j]
    root = x.parents.get(j,j)
    port = x.pipes.get(root)
    edge = x.best(root,n)
    out = {k:h[k] for k in ('face','kind','spec','diameter','feature','origin','entry','entry_face',
                              'normal','exit_face','wall','bore_through','tap_through','thread_depth',
                              'bore_depth','nominal_bore_depth','nominal_thread_depth','counterbore',
                              'entry_offset','thread_depth_if_original','channel','chamfers','levels',
                              'design_tip','issues','profile','thread_problem','thread_class','standard','fastener_type') if k in h}
    out['drill_direction'] = [-v for v in h['normal']]
    out['entry_edge'] = edge
    out['opening'] = root
    if j in x.terminations:
        out['terminal'] = x.terminations[j]
    if root!=j and port:
        d = next(v for v in port['drills'] if v['face']==j)
        out['deep_stage'] = d
        out['entry'] = port['entry']
        out['entry_face'] = port['entry_face']
        out['entry_offset'] = d['offset']
    if h['kind']=='pipe':
        out['diameter'] = h['tap_drill_diameter']
        out['recess'] = h.get('recess') or h.get('partial_recess')
    return out


def _proposal(actual,qty,grade=None,even=False,depth=None,thread=None):
    kind = actual['kind']
    prefix = str(qty)+'×' if qty>1 else ''
    lines = []
    if kind=='thread':
        if actual.get('thread_problem'):return None
        text = with_grade(actual['spec'],grade)
        if thread is not None:
            text += DEP+_fmt(thread)
        lines.append(text)
    if kind=='pipe':
        lines.append(actual['spec'])
    if not (kind=='thread' and actual['bore_through'] and depth is None):
        lines.append(_diameter(actual['diameter'],depth))
    step = actual.get('counterbore') or actual.get('recess')
    if step and step['depth'] is not None:
        lines.append('<HOLE-SPOT>'+_diameter(step['diameter'],step['depth']))
    chamfers = actual.get('chamfers',())
    if len(chamfers)==2 and _close(chamfers[0]['axial'],chamfers[1]['axial']) and _close(
            chamfers[0]['angle'],chamfers[1]['angle']):
        c = chamfers[0]
        d = actual['diameter']+2*c['axial']*tan(c['angle']*3.141592653589793/180)
        lines.append('两端<HOLE-SINK>'+_diameter(d,None)+'×'+_fmt(2*c['angle'])+'<MOD-DEG>')
    return prefix+'\n'.join(lines)+(' 均布' if even else '')


def _status(row):
    levels = {issue['level'] for issue in row['issues']}
    row['status'] = ('unresolved' if 'block' in levels else 'change' if 'change' in levels
                     else 'review' if 'check' in levels else 'keep')
    row['needs_review'] = bool(levels & {'check','block'})
    return row


def _row(x,n,k,native):
    a = x.ann.get((n,k),{})
    original = _text(native) or _text(a)
    parsed = parse_callout(original)
    j,source,matched = x.target(n,a,parsed)
    row = dict(view=n,name=k,key=_key(n,k),sheet=x.sheets.get(n),old=original,parsed=parsed,
               old_fields=native.get('fields',[]),source=source,source_faces=matched,
               old_curve=_curve(a),face=j,members=[],actual=[],entry_edge=None,wizard=None,
               proposed=None,issues=[])
    issues = row['issues']
    warn = lambda *v: issues.append(_delta(*v))
    if j is None:
        warn('unresolved_target',matched,None,'附着面无法唯一对应本件孔向导，禁止按画面位置猜测','block')
        return _status(row)
    if _text(a) and _text(native) and _text(a)!=_text(native):
        warn('snapshot_conflict',_text(a),_text(native),'两次原生快照的显示文字不一致','check')
    group = x.members(j)
    actual = _actual(x,j,n)
    h = x.holes[j]
    kind = h['kind']
    edge = actual['entry_edge']
    row.update(members=group,entry_edge=edge,wizard=_expand_wizard(x.wizard[j]),
               actual=[_actual(x,q,n)for q in group],opening=actual['opening'])
    if parsed['count']!=len(group):
        warn('count',parsed['count'],len(group),'按同一向导、工艺和同一分布圆的实体孔数核对')
    if native.get('over'):
        warn('override',True,False,'恢复原生实测值')
    if native.get('tol') and kind in ('thread','pipe','counterbore'):
        warn('hole_tolerance',native['tol'],0,'螺纹与沉孔取消另加的尺寸公差')
    if source=='wizard_origin':
        warn('stale_target',row['old_curve'][1],actual['entry'],'旧圆仅位于向导起算面，重绑最终端面与孔壁的交线')
    if edge is None:
        warn('no_front_view',n,None,'当前图幅没有唯一的正向完整入口，需就实物方向选视图','check')
    elif source!='wizard_origin':
        curve = row['old_curve']
        if n!=edge['view']:
            warn('reverse_view' if kind=='counterbore' else 'section_view',n,edge['view'],
                 '孔口加工标注优先在进刀端正投影视图，保留原视图定位尺寸')
        elif j in x.parents:
            warn('deep_layer',curve[0] if curve else None,edge['edge'],
                 '深钻原注附着内层或相交边，按同轴入口分层合标')
        elif curve and curve[0]=='circle' and (dist(curve[1],edge['center'])>EPS or
                                                not _close(2*curve[3],edge['diameter'])):
            warn('inner_edge',curve[1],edge['center'],'改绑进刀端孔口圆，避免同轴内端错层')
    base,required=split_grade(actual['spec'])
    if actual.get('thread_problem'):
        warn('thread_conflict',parsed['spec'],actual['spec'],actual['thread_problem'],'block')
    if kind in ('thread','pipe') and parsed['spec']!=base:
        warn('thread_spec',parsed['spec'],base,'按本件向导确定螺纹制式、螺距和旋向')
    raw_grade=x.wizard[j].get('ThreadClass') or ''
    grade=required or raw_grade
    if kind=='thread' and grade and grade!=parsed.get('grade'):
        metric_grade=bool(re.fullmatch(r'(?:\d+[GH]){1,2}',grade))
        warn('thread_class',parsed.get('grade'),grade,'按向导和用户已确认公制等级核对，保留厂商字段',
             'check' if metric_grade else 'info')
    if kind=='thread' and parsed.get('grade') and not re.fullmatch(r'(?:\d+[GH]){1,2}',parsed['grade']):
        warn('thread_side',parsed['grade'],None,'内孔不能沿用外螺纹等级','block')
    thread = h['thread_depth']
    if kind=='thread':
        if thread is None and h.get('thread_depth_if_original') is not None:
            thread = h['nominal_thread_depth']
            warn('datum_shift',h['origin'],h['entry'],
                 '向导牙深与原注一致时暂保留设计值；实体口后退后剩余牙深仅是几何候选，需核实','check')
        if h['tap_through'] is True:
            thread = None
        if parsed['thread_depth']!=thread:
            warn('thread_depth',parsed['thread_depth'],thread,'分别按螺纹终止条件和实体厚度核实')
    bore = parsed.get('bore',{})
    d,old_depth = bore.get('diameter'),bore.get('depth')
    depth = actual['bore_depth']
    if actual['bore_through']:
        if old_depth is not None:
            warn('through_depth',old_depth,None,'实体贯穿，省去该段深度；部分牙深和沉台另保留')
        if kind=='thread' and d is not None:
            warn('through_pilot',d,None,'通底孔不重复标底径和深度，保留必要牙深')
    elif j in x.parents:
        stage = actual['deep_stage']
        depth = stage['depth_from_port']
        if depth is None:
            warn('deep_tip_absent',old_depth,None,'该钻削的原始钻尖已不完整，保留原向导起算面，禁止按包围盒改深度','check')
            depth = h['nominal_bore_depth']
        if depth is not None and old_depth!=depth and _close(old_depth,stage['nominal_depth']):
            warn('origin_change',old_depth,depth,'原数值按向导起算；改从螺纹台面合标时才换算')
    elif depth is None:
        # 相交孔还保有完整向导记录。引用设定值，绝不把轴距或包围盒长度当作设计深度。
        depth = actual['nominal_bore_depth']
        if 'channel' in actual:
            warn('cross_channel',actual['channel']['axis_depth'],depth,
                 '交叉油道轴线位置与钻孔终点分开，按向导标钻深','info')
        elif 'design_tip' not in h:
            warn('tip_unverified',old_depth,depth,'无可唯一恢复的实体钻尖，保留向导参数待复核','check')
    if any('design_tip' in x.holes[q] for q in group):
        warn('intersecting_threads',None,[q for q in group if 'design_tip' in x.holes[q]],
             '底孔相交，保留向导钻深，不判定攻通','check')
    if d is not None and not _close(actual['diameter'],d):
        warn('bore_diameter',d,actual['diameter'],'按孔壁半径与向导孔径核对')
    if depth is not None and not _close(depth,old_depth) and not any(v['code']=='origin_change' for v in issues):
        warn('bore_depth',old_depth,depth,'保留的实测钻尖与旧注深度不同，复核同轴起算面和后续工序','check'
             if kind=='pipe' and not _close(depth,h['nominal_bore_depth']) else 'change')
    if kind=='counterbore':
        step = h['counterbore']
        for field in ('diameter','depth'):
            value = parsed.get('spot',{}).get(field)
            if not _close(value,step[field]):
                warn('counterbore_'+field,value,step[field],'按孔口、孔肩与外壁量取沉台')
        if any(g['entry_edge'] is None for g in row['actual']):
            warn('partial_visibility',len(group),sum(bool(g['entry_edge'])for g in row['actual']),
                 '正向视图遮挡部分孔，定位保留齐全的出口视图，入口标沉孔','info')
    if 'spot' in parsed and kind=='pipe':
        step = actual.get('recess') or {}
        if any(not _close(step.get(field),parsed['spot'].get(field))for field in ('diameter','depth')):
            warn('spot_geometry',parsed['spot'],step,'沉台尺寸不能由该孔口的邻接几何证实','check')
    even = parsed['even']
    ring = x.patterns.get(j)
    if ring:
        f = next(f for f in ring['families'] if j in f['members'])
        row['pitch_diameter'] = ring['diameter']
        row['angles'] = f['angles']
        if f['even'] and not even:
            warn('equal_spacing',False,True,'等角度布置，集中标均布及起始角')
            even = True
        elif not f['even'] and even:
            opposite = len(f['angles'])==2 and _close(abs(f['angles'][1]-f['angles'][0]),180.)
            warn('opposed_pair' if opposite else 'not_even',even,False,
                 '对径两孔用共用轴线表达' if opposite else '非均布孔不得标均布')
            even = False
    spots = {((v.get('recess') or {}).get('diameter'),(v.get('recess') or {}).get('depth'))
             for v in row['actual']}
    if len(spots)>1:
        warn('different_recess',None,[list(v) for v in sorted(spots,key=str)],
             '同一螺纹口的沉台不等深，分层按实际起算面标注')
        actual = dict(actual,recess=None)
    if not any(i['level']=='block' for i in issues):
        certified=grade if re.fullmatch(r'(?:\d+[GH]){1,2}',grade) else None
        old=parsed['grade'] if parsed['spec']==base else None
        row['proposed'] = _proposal(actual,len(group),certified or old,even,depth,thread)
    row['reference_plane'] = ('向导原起算面' if any(i['code']=='deep_tip_absent'for i in issues)
                              else '孔口实体端面')
    if source=='wizard_origin' and actual.get('thread_depth_if_original') is not None:
        row['reference_plane'] = '向导原端面与实体端面不一致，保留原图与向导的公称牙深待确认'
    row['calculated_depth'] = depth
    row['calculated_thread_depth'] = thread
    return _status(row)


def _simple_inventory(x,model):
    """Cross-check direct smart dimensions against independently reconstructed holes."""
    from turret_production import feature_work, _normalize_clusters
    from turret_hole_intent import ring_intent, families
    raw=model if isinstance(model,dict) else vars(model)
    if not any(w.get('type')=='SketchHole' for w in raw.get('wizards',[]) if isinstance(w,dict)):
        return
    ph,ledger,problems=feature_work(raw)
    holes={h['face']:h for h in ph['holes']}
    if problems or set(holes)!=set(x.holes):
        return
    rings=list(ring_intent(ledger))
    patterns=list(x.doc.get('patterns',[]))
    known={tuple(sorted(p['members'])) for p in patterns}
    for r in rings:
        if (tuple(sorted(r['members'])) not in known and
                all(holes[f].get('simple_native') for f in r['members'])):
            patterns.append(dict(r,axes=[],families=[]))
    x.doc=dict(x.doc,patterns=patterns)
    for members in _normalize_clusters(ph,holes,families(ph),rings):
        if all(holes[f].get('simple_native') for f in members):
            for f in members:x.simple[f]=(members,holes,rings)


def _plain_members(x,view,face,label,dim,nominal):
    if face not in x.simple or dim.get('type')!=6 or dim.get('tol') or dim.get('over'):
        return
    from turret_production import verify_text
    from turret_hole_intent import uniform_on_ring
    group,holes,rings=x.simple[face]
    if any(not x.best(f,view) or x.best(f,view)['view']!=view for f in group):return
    if not _close(nominal,holes[face]['diameter']):return
    if ('均布' in label)!=uniform_on_ring(group,holes,rings):return
    from association_guard import AssociationError
    try:
        verify_text(label,holes[face],len(group))
    except (ValueError,AssociationError):
        return
    return list(group)


def _pitches(x):
    results = []
    for ring in x.doc['patterns']:
        candidates = []
        for view,data in x.views.items():
            if not _aligned(_normal(data),ring['normal']) or data.get('type')==2:
                continue
            edges = [x.best(j,view) for j in ring['members']]
            edges = [e for e in edges if e and e['view']==view]
            if not edges:
                continue
            mat = data['mat']
            xy = [sum(ring['center'][j]*mat[3*j+i]for j in range(3))*mat[12]+mat[i+9]*1000
                  for i in (0,1)]
            refs = []
            for (n,k),a in x.ann.items():
                if n!=view or not x.pos[n] or a['kind']!=4 or a.get('dimension',{}).get('type') not in (5,6):
                    continue
                for obj in a.get('targets',()):
                    if obj[0]!='sketch' or len(obj)<7 or obj[1]!=1 or not _close(obj[6]*2,ring['diameter']):
                        continue
                    c = [x.pos[n][i]+obj[5][i]*mat[12] for i in (0,1)]
                    if dist(c,xy)<EPS:
                        refs.append(dict(view=n,name=k,key=_key(n,k),text=_text(a),
                                         diameter_mark=DIA in _text(a),type=a['dimension']['type']))
            candidates.append((len(refs),len(edges),view,refs,edges,xy))
        if not candidates:
            continue
        _,_,view,refs,edges,xy = max(candidates,key=lambda r:r[:2])
        action = ('add' if not refs else 'duplicate' if len(refs)>1 else
                  'keep' if refs[0]['diameter_mark'] else 'radius_to_diameter')
        results.append(dict(view=view,name=refs[0]['name'] if refs else None,
                            old=refs[0]['text'] if refs else None,source=refs,
                            proposed=_diameter(ring['diameter'],None),diameter=ring['diameter'],
                            members=ring['members'],center=ring['center'],axes=ring['axes'],
                            center_xy=[round(v,5) for v in xy],families=ring['families'],
                            entry_edges=[e['edge'] for e in edges],status=action))
    return results


def _section_support(x,n,a):
    section = x.views[n].get('type')==2
    faces = {x.face_id(z,section) for z in _targets(a)}-{None}
    return sorted(faces)


def _axis_ports(x,j):
    f = x.faces[j]
    return [q for q in x.pipes if _on_axis(x.holes[q],f['props'][:3],mh._axis(f))]


def _diameters(x):
    result = []
    profile = {s['face']:p['face'] for p in x.doc.get('profiles',()) for s in p['segments']}
    for (n,k),a in x.ann.items():
        d = a.get('dimension',{})
        text = _text(a)
        if a['kind']!=4 or d.get('hole') or (DIA not in text and not re.fullmatch(r'R\d+(?:\.\d+)?',text)):
            continue
        if any(t[0]=='sketch' and t[1]==1 for t in a.get('targets',())):
            continue
        faces = [j for j in _section_support(x,n,a) if x.faces[j]['code'][0]==mh.CYL]
        if len(faces)!=1:
            continue
        j = faces[0]
        f = x.faces[j]
        direct = x.direct.get(j)
        if j in profile:
            role,q = 'profile',profile[j]
        elif direct is not None:
            role,q = 'drill',x.parents.get(direct,direct)
        else:
            axis = _axis_ports(x,j)
            if len(axis)!=1:
                continue
            q = axis[0]
            role = 'recess' if 2*f['props'][6]>x.holes[q]['diameter']+EPS else 'channel'
        radius = text.startswith('R') and DIA not in text
        old = x.native.get((n,k),{})
        measured = f['props'][6]*2
        qty = parse_callout(text)['count']
        members = [q]
        if qty>1 and q in x.pipes:
            members = x.members(q)
        issues = []
        if old.get('value') and not _close(old['value']*(2 if radius else 1),measured):
            issues.append(_delta('actual_diameter',old['value'],measured,'与模型实测直径不符','check'))
        if role=='recess' and radius:
            issues.append(_delta('spot_diameter',text,_diameter(measured,None),'沉台应单注实测直径'))
        if role=='recess' and q in x.pipes:
            recesses = [x.pipes[t].get('recess') or x.pipes[t].get('partial_recess') for t in members]
            levels = sorted({r['depth'] for r in recesses if r and r.get('depth') is not None})
            if len(levels)>1:
                issues.append(_delta('recess_depths',None,levels,'相同沉台直径可共标，沉深不同须分开'))
        if role=='drill' and not radius and not issues and q in getattr(x,'simple',{}):
            matched=_plain_members(x,n,q,text,d,old.get('value') or 0.)
            if matched:
                members=matched
                role='native_through'
        row = dict(view=n,name=k,key=_key(n,k),role=role,old=text,face=j,opening=q,
                   diameter=measured,members=members,source_faces=faces,
                   proposed=_diameter(measured,None) if radius else text,
                   wizard=_expand_wizard(x.wizard[q]),entry_edge=x.best(q,n),issues=issues)
        result.append(_status(row))
    return result


def _section_depths(x):
    """只认由实际孔轴、端平面和钻尖圆支持的轴向尺寸，防止把同数值尺寸误判重复。"""
    out = []
    for (n,k),a in x.ann.items():
        if x.views[n].get('type')!=2 or a['kind']!=4 or a.get('dimension',{}).get('hole'):
            continue
        val = x.native.get((n,k),{}).get('value')
        if val is None or not re.fullmatch(r'\d+(\.\d+)?',_text(a)):
            continue
        targets = [t[1] for t in a.get('targets',()) if t[0]=='edge']
        if len(targets)!=2:
            continue
        faces = _section_support(x,n,a)
        for i in faces:
            f = x.faces[i]
            if f['code'][0]!=mh.CYL:
                continue
            ports = _axis_ports(x,i)
            if len(ports)!=1:
                continue
            q = ports[0]
            h = x.holes[q]
            axis,p = h['normal'],h['entry']
            direct = x.direct.get(i)
            dims = [(p,'port')]
            if direct in x.parents:
                dims.append((x.holes[direct]['origin'],'drill_origin'))
            for origin,base in dims:
                def plane(c):
                    if c[0]=='circle' and _on_axis(h,c[1],c[2]):
                        return mh._dot(mh._delta(origin,c[1]),axis)
                    if c[0]=='line':
                        t = [mh._dot(mh._delta(origin,pt),axis) for pt in c[1:3]]
                        if _close(*t):
                            return t[0]
                vals = [plane(c) for c in targets]
                if None in vals or not _close(min(vals),0) or not _close(max(vals),val):
                    continue
                bottom = mh._shift(origin,axis,-val)
                if not any(c[0]=='circle' and dist(bottom,c[1])<EPS and
                           _close(c[3],f['props'][6])for c in targets):
                    continue
                out.append(dict(view=n,name=k,key=_key(n,k),opening=q,face=i,depth=round(val,4),
                                origin=origin,base=base,diameter=2*f['props'][6],end=mh._point(bottom)))
                break
    return out


def _missing(x,items,dims,pitches):
    covered = {q for r in items for q in r['members']}
    covered.update(q for z in dims if z['role'] in ('profile','native_through') for q in z['members'])
    # 同径旧钻记录已被后续工序覆盖，或与 Rc 向导保留同一钻尖，不能重复算作漏标孔。
    for j,q in x.parents.items():
        if q not in covered:
            continue
        p = x.pipes[q]
        z = next(t for t in p['drills']if t['face']==j)
        if z.get('superseded') or (_close(z['diameter'],x.holes[q]['tap_drill_diameter']) and
                                  _close(z['depth_from_port'],x.holes[q]['bore_depth'])):
            covered.add(j)
    out = []
    for f in x.doc['families']:
        group = [q for q in f['members'] if q not in covered]
        if not group:
            continue
        group.sort(key=lambda q:x.holes[q]['origin'])
        j = group[0]
        h = x.holes[j]
        marks = []
        for (n,k),a in x.ann.items():
            if a['kind']==13 and set(group).intersection(_section_support(x,n,a)):
                marks.append(_key(n,k))
        views = Counter(e['view'] for q in group for e in x.entries.get(q,()))
        view = views.most_common(1)[0][0] if views else marks[0].split('/')[0] if marks else None
        info = _actual(x,j,view)
        qualified = all(x.best(q,view) for q in group) and not f['issues']
        # Never transfer another physical hole's thread fit by matching depths.
        qualified=qualified and not any(x.holes[q].get('thread_problem') for q in group)
        grade=h.get('thread_class') or ''
        if not re.fullmatch(r'(?:\d+[GH]){1,2}',grade):grade=None
        out.append(dict(view=view,role='hole',members=group,face=j,marks=marks,
                        grade_basis=['wizard'] if grade else [],
                        entry_edge=x.best(j,view),actual=[_actual(x,q,view)for q in group],
                        wizard=_expand_wizard(x.wizard[j]),
                        proposed=_proposal(info,len(group),grade,
                                           even=bool(f.get('even')) and len(group)==len(f['members']),
                                           depth=None if h.get('bore_through') else h['bore_depth'],
                                           thread=None if h.get('tap_through') else h['thread_depth'])
                        if qualified else None,status='add' if qualified else 'review',
                        reason='已证实完整孔口，仅有中心标记或定位，缺孔标注' if qualified else
                        '缺独立孔注，暂未确认真实起算面或完整钻尖，不强行标深度'))
    for p in pitches:
        if p['status']=='add':
            out.append(dict(view=p['view'],role='pitch',members=p['members'],proposed=p['proposed'],
                            status='add',reason='无圆心和直径均相符的原生分布圆尺寸'))
    return out


def _overlap(rows,dims,sections):
    """同一物理层且起算端相同才判重复。不同钻孔的同名规格不能互相替代。"""
    repeated, primary = [],{}
    for row in rows:
        if row['face'] is None:
            continue
        key = tuple(sorted(row['members']))
        if key in primary:
            first = primary[key]
            agree = row['parsed']==first['parsed']
            repeated.append(dict(role='same_holes' if agree else 'conflict',
                                 keep=[first['key']] if agree else [first['key'],row['key']],
                                 remove=[row['key']] if agree else [],members=list(key),
                                 condition='同一实体孔与工艺，保留通过重绑读回的一项' if agree else
                                 '同孔但原工艺参数存在冲突，不能按重复直接删除'))
        else:
            primary[key] = row
        for actual in row['actual']:
            if 'deep_stage' not in actual:
                continue
            z = actual['deep_stage']
            end = mh._shift(actual['origin'],actual['normal'],-z['nominal_depth'])
            sec = [s for s in sections if s['opening']==actual['opening'] and
                   _close(s['diameter'],actual['diameter']) and dist(s['end'],end)<EPS]
            diam = [d for d in dims if d['opening']==actual['opening'] and d['role']=='drill'
                    and _close(d['diameter'],actual['diameter'])]
            if len(sec)==1 and len(diam)==1 and len(row['members'])==1:
                repeated.append(dict(role='same_drill_stage',keep=[diam[0]['key'],sec[0]['key']],
                                     remove=[row['key']],members=[actual['face']],
                                     condition='剖面直径和轴向尺寸已指清同一层，保留起算面明确的一组'))
                row['issues'].append(_delta('duplicate_stage',row['key'],
                                      [diam[0]['key'],sec[0]['key']],'同一钻孔直径和深度已在剖面标注'))
                _status(row)
    return repeated


def _merge(x,items,dims,sections):
    """合并同轴工序，保持每层实际直径和起算面。在实体证据不足的记录上只给候选。"""
    result = []
    deep = {x.parents[j]:r for r in items for j in r['members'] if j in x.parents}
    for item in items:
        if item['face'] not in x.pipes:
            continue
        keyed = defaultdict(list)
        refs = {item['key']}
        heads = {}
        pending = []
        for actual in item['actual']:
            j = actual['face']
            p = x.pipes[j]
            bore = actual['bore_depth']
            if bore is None or item['needs_review']:
                pending.append(j)
            seat = actual.get('recess') or {}
            secondary = []
            for z in p.get('levels',()):
                if not _close(z['diameter'],actual['diameter']):
                    secondary.append((z['diameter'],z['depth_from_port']))
            old = deep.get(j)
            if old:
                refs.add(old['key'])
                stage = next(t for t in old['actual'] if t['opening']==j)
                if stage['deep_stage']['depth_from_port'] is None:
                    secondary.append((stage['diameter'],None))
                    pending.append(j)
            for z in sections:
                if z['opening']!=j or z['base']!='port':
                    continue
                refs.add(z['key'])
                if not any(_close(d,z['diameter']) and _close(l,z['depth']) for d,l in secondary):
                    secondary.append((z['diameter'],z['depth']))
            for d in dims:
                if j not in d['members']:
                    continue
                if d['role'] in ('channel','recess'):
                    refs.add(d['key'])
                if d['role']=='recess' and not seat:
                    seat = dict(diameter=d['diameter'],depth=None)
            stages = tuple(sorted(secondary,key=str))
            key = (bore,seat.get('diameter'),seat.get('depth'),stages)
            keyed[key].append(j)
            heads[j] = actual
        if len(refs)==1:
            continue
        groups = []
        for (bore,diam,depth,stages),members in keyed.items():
            h = heads[members[0]]
            text = _proposal(h,len(members),depth=bore)
            if bore is None or any(value is None for _,value in stages):
                text = None
            else:
                for diameter,value in stages:
                    text += '\n'+_diameter(diameter,value)
            groups.append(dict(members=members,entry_edges=[heads[j]['entry_edge']for j in members],
                               spec=h['spec'],diameter=h['diameter'],depth=bore,
                               recess_diameter=diam,recess_depth=depth,
                               stages=[dict(diameter=d,depth_from_entry=l)for d,l in stages],
                               datum='螺纹口端面',proposed=text))
        result.append(dict(keys=sorted(refs),members=item['members'],groups=groups,
                           needs_review=sorted(set(pending)),shared=item['proposed'],
                           rule='同规格螺纹口只引一次，同轴工序分层；深度不一的组分开引向对应实孔'))
    return result


def compare(model, reference, policy, *geometry, recognized=None):
    """核对原生孔注、实体支持、进刀方向、孔数、同轴深度、直径及分布圆。"""
    x = _Index(model,reference,policy,geometry,recognized)
    x.simple={}
    if recognized is None:_simple_inventory(x,model)
    rows = [_row(x,n,k,r) for (n,k),r in x.native.items() if r.get('hole')]
    dims,sections,pitches = _diameters(x),_section_depths(x),_pitches(x)
    missing = _missing(x,rows,dims,pitches)
    repeated = _overlap(rows,dims,sections)
    for entry in dims:
        if entry['role']!='native_through':continue
        seen={d['key'] for d in dims if d['role']=='native_through'
              and set(d['members'])==set(entry['members'])}
        seen.update(d['key'] for d in rows if set(d['members'])&set(entry['members']))
        if len(seen)>1 and entry['key']==min(d['key'] for d in dims if d['key'] in seen):
            repeated.append(dict(role='same_holes',keep=sorted(seen),remove=[],members=entry['members'],
                                 condition='普通通孔被重复覆盖，须核实引用'))
    merged = _merge(x,rows,dims,sections)
    by_view = {n:dict(sheet=x.sheets.get(n),normal=[round(t,8)for t in _normal(v)],
                      callouts=[],diameters=[],sections=[],pitches=[],missing=[])for n,v in x.views.items()}
    for records,kind in ((rows,'callouts'),(dims,'diameters'),(sections,'sections')):
        for row in records:
            by_view[row['view']][kind].append(row['name'])
    for p in pitches:
        by_view[p['view']]['pitches'].append(p['diameter'])
    for m in missing:
        if m['view'] in by_view:
            by_view[m['view']]['missing'].append(m['members'])
    summary = dict(native=len(rows),mapped=sum(r['face'] is not None for r in rows),
                   entry_edges=sum(r['entry_edge'] is not None for r in rows),
                   independent_diameters=len(dims),pitch_circles=len(pitches),
                   statuses=dict(Counter(r['status']for r in rows)),
                   issue_counts=dict(Counter(i['code']for r in rows for i in r['issues'])),
                   missing=len(missing),duplicates=len(repeated),merges=len(merged))
    return dict(summary=summary,by_view=by_view,callouts=rows,diameters=dims,section_depths=sections,
                pitch_circles=pitches,missing=missing,duplicates=repeated,merges=merged,
                terminations=list(x.terminations.values()))


def compare_files(model_path,reference_path,policy_path,*geometry_paths):
    def read(path):
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    return compare(read(model_path),read(reference_path),read(policy_path),*map(read,geometry_paths))
