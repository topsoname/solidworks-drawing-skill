"""将已写入的原生凭证与本件孔口和分布圆逐项对账。没有文字或单靠文字均不计入。"""
from math import cos,sin,dist
from turret_reproject import dot,dif
from turret_hole_intent import ring_intent,uniform_on_ring,verify_inventory
from turret_production import verify_text
from association_guard import require

def _center(h,p):
    u=dif(p,h['entry']);n=h['axis']
    return dist(u,[dot(n,u)*t for t in n])<.003

def _anchor(h,t):
    if t[0]!='edge':return False
    if t[1][0]=='circle':
        _,c,n,r,*rest=t[1]
        ds=[h['diameter'],h['mouth_diameter']]
        return (_center(h,c)and abs(dot(n,h['axis']))>.99999
            and any(x and abs(2*r-x)<.003 for x in ds)
            and (dist(c,h['entry'])<.004 or any(dist(c,p)<.004 for s in h['segments']for p in s.get('endpoints',[]))))
    if h['mouth_form']=='intersection':
        return any(s[1]==4002 and abs(2000*s[4][-1]-h['diameter'])<.003
            and _center(h,[1000*t for t in s[4][:3]])and abs(dot(h['axis'],s[4][3:6]))>.99999 for s in t[2])
    return False

def _measured(r):
    require(r['kind']==4 and r.get('targets'),'缺少真实尺寸')
    return abs(r['dimension']['value']*1000)


def _pipe_only(row, holes, all_holes, bindings):
    """锥管螺纹仅显示规格时，反向通孔须另外有可读的原生孔向导直径。"""
    from turret_inlets import replaces_pilot
    dm=row['dimension']
    if dm.get('type')!=6 or not dm.get('hole') or not holes:
        return False
    spec=(str(len(holes))+'-' if len(holes)>1 else '')+holes[0]['spec']
    if not spec or dm.get('fields')!=[spec,'','','',spec,'','','']:
        return False
    for h in holes:
        j=h.get('opposing_bore')
        if (h.get('kind')!='pipe' or not h.get('wizard_indices') or j not in all_holes or
                not replaces_pilot(h,all_holes[j]) or
                abs(abs(dm['value'])*1000-h['mouth_diameter'])>.002):
            return False
        if sum(replaces_pilot(h,u) for u in all_holes.values()) != 1:
            return False
        peers=[s['dimension'] for ids,s in bindings if j in ids]
        if len(peers)!=1 or not peers[0].get('hole') or not peers[0].get('variables'):
            return False
    return True

def _circle(r,v,s):
    if not(s['kind']==4 and s['dimension']['type']==6 and not s['dimension']['hole']
           and len(s['targets'])==1 and s['targets'][0][:2]==['sketch',1]):return False
    target=s['targets'][0]
    if not target[2] and not s.get('center_reference'):return False
    if abs(2*target[6]-r['diameter'])>.002 or abs(_measured(s)-r['diameter'])>.002:return False
    a=v['mat'];t=v['angle'];x,y=target[5][:2]
    if dot(a[2:9:3],r['normal'])<.99999:return False
    xy=[v['loc'][i]+v['mat'][12]*k for i,k in enumerate((x*cos(t)-y*sin(t),x*sin(t)+y*cos(t)))]
    center=[a[i+9]*1000+a[12]*dot(a[i:9:3],r['center']) for i in range(2)]
    return dist(xy,center)<.002

def verify(proof,ph,ledger,views,groups,stepped=(),back=(),*,pending=None):
    by={v['n']:v for v in views.values()}
    rows={(s['view'],s['name']):s for s in proof['records']}
    require(len(rows)==len(proof['records']) and all(k[0] in by for k in rows),'标注缺少所属视图或重名')
    hs={h['face']:h for h in ph['holes']}
    attended=[];pc=[];seen=set()
    def lookup(pair):
        key=tuple(pair)
        require(key not in seen and key in rows,'原生标注缺失或复用 '+str(key))
        seen.add(key)
        return rows[key]
    groups=list(groups)
    rings=list(ring_intent(ledger))
    bindings=[(ids,rows[tuple(key)]) for key,ids,_ in groups if tuple(key) in rows]
    for pair,group,role in groups:
        s=lookup(pair);m=[hs[i]for i in group]
        simple=bool(m) and all(t.get('simple_native') and t.get('kind')=='plain' and
                      t.get('bore_through') is True and t.get('exit_face') is not None for t in m)
        if simple:
            require(s['dimension']['type']==6 and len(s['targets'])==1 and
                    all(abs(_measured(s)-t['diameter'])<.001 for t in m),'简单通孔须量取真实孔径')
        else:
            require(len(s['targets'])==1 and s['dimension']['hole'],'非原生孔标注 '+str(pair))
        seed=[h for h in m if _anchor(h,s['targets'][0])]
        require(len(seed)==1,'无法按孔口、轴线与终止面确认 '+str(pair))
        from thread_specs import identity
        require(not any(r['kind']!=seed[0]['kind'] or identity(r)!=identity(seed[0]) for r in m),'同组孔的加工类型或规格不符')
        if any(h.get('opposing_bore') is not None for h in m):
            require(_pipe_only(s,m,hs,bindings),'管口与反向通径的实体、终点或实际标注未对应')
        elif not simple:
            require(s['dimension'].get('variables'),'工序与孔向导失去联动')
        label=''.join(t[0]for t in s['text'])
        verify_text(label,seed[0],len(m),role)
        if simple or (seed[0]['kind']=='thread' and not seed[0].get('tap_through')):
            require(('均布' in label)==uniform_on_ring(group,hs,rings),
                    '均布标记与该工序的实际圆周孔距不符 '+str(pair))
        require(s['dimension']['tolerance']['type']==0,'普通孔不额外添加尺寸公差')
        if role=='spot':
            key,= [key for key,fs in back if set(fs)==set(group)]
            rd=lookup(key)
            require(rd['dimension']['type']==6 and any(_anchor(h,rd['targets'][0])for h in m),'反面通径不对应')
            verify_text(''.join(t[0]for t in rd['text']),seed[0],len(m),'reverse')
        attended.append(group)
    for fid,refs in stepped:
        h=hs[fid]
        real=[_measured(lookup(key))for key in refs]
        for u in h['stages']:
            require(any(abs(y-u['diameter'])<.001 for y in real),'阶梯孔直径未量取')
        depths=sorted(u['depth']for u in h['stages'] if u.get('depth'))
        for index,n in enumerate(depths):
            require(any(abs(y-n)<.001 or (index and abs(y-n+depths[index-1])<.001) for y in real),'阶梯孔深度未量取')
        attended.append([fid])
    for c in ring_intent(ledger):
        match=[k for k,s in rows.items() if _circle(c,by[k[0]],s)]
        if not match and pending is not None:continue
        require(len(match)==1,'分布圆不唯一或未标 '+str(c['diameter']))
        lookup(match[0])
        require(all(abs(dist(c['center'],hs[f]['entry'])-.5*c['diameter'])<.003 for f in c['members']),'分布圆偏离孔心')
        pc.append(c)
    require(not [k for k,s in rows.items() if s.get('dimension',{}).get('hole') and k not in seen],'存在未归组孔标注')
    for key,s in rows.items():
        if key in seen or s['kind']!=4 or s['dimension']['type']!=6:continue
        require(not any(t[:3]==['sketch',1,True] for t in s['targets']),'存在与真实孔系不符的额外分布圆')
    ans=verify_inventory(ph,ledger,attended,pc)
    if pending is not None:
        # 工艺未决的草图只允许声明过的缺项。已完成的标注仍按完整交付标准核对。
        require(not ans['duplicates'] and not ans['rings_extra'] and pending==ans,
                '读回覆盖范围偏离本轮三维计划')
        return ans
    require(not any(ans[k]for k in ('absent','duplicates','rings_left','rings_extra')),'实物存在未覆盖或重复项')
    return ans
