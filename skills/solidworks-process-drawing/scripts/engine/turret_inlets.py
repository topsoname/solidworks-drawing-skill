"""对零件本身的可见入口、导入锥口和相向贯通孔进行二次认定。"""
from math import dist, degrees, tan
from turret_reproject import dot


def replaces_pilot(h, other):
    """相向孔完整贯至锥螺纹末端才取消被切掉的原底孔。不能据相交或投影判定。"""
    if (h.get('kind')!='pipe' or h.get('segments') or h.get('bore_depth') or
            h.get('recess') or not h.get('entry') or not h.get('origin') or
            dist(h['origin'],h['entry'])>.003 or not h.get('nominal_thread_depth') or
            other.get('kind')!='plain' or other.get('bore_through') is not True or
            other['diameter'] < h['diameter'] or not other.get('normal') or
            dot(other['normal'],h['normal'])>-.99999):
        return False
    end=[x+v*h['nominal_thread_depth'] for x,v in zip(h['origin'],h['axis'])]
    return any(s.get('endpoints') and len(s['endpoints'])==2 and
               dist(s['endpoints'][1],end)<.003 and
               abs(s.get('diameter',other['diameter'])-other['diameter'])<.003
               for s in other['segments'])


def recover_entrances(holes, views, faces):
    """只接纳与孔向导原点、实面法向、特征和切削直径同时相符的入口。"""
    for h in holes:
        if h['kind'] not in ('plain','thread','pipe'):continue
        j=h['face'];z=h['normal'];p=h['origin']
        if not z or not p or h.get('mouth_form')!='circle':continue
        if h['kind']=='pipe':
            # 同轴反钻已将该侧的底孔全部扩大时，不能继续报原向导盲钻深度。
            h.pop('opposing_bore',None)
            other=[r for r in holes if replaces_pilot(h,r)]
            if len(other)==1:h['opposing_bore']=other[0]['face']
            continue
        if h['kind']=='plain' and h.get('bore_through') is not None:continue
        if h.get('chamfers') and not h.get('entry_cone'):continue
        if h.get('entry') and dist(h['entry'],p)>.003:continue
        hits=set()
        for q in views.values():
            if q.meta.get('type') in (2,3) or dot(q.a[2:9:3],z)<.99999:continue
            for ix in q.ids([j]):
                e=q.edges[ix]
                if e[1]!='c' or abs(e[4]-h['diameter'])>.002:continue
                for other in q.adj[ix]:
                    if other==j or other not in faces:continue
                    f=faces[other]
                    if h['kind']=='plain' and f['code'][0]==4001 and dot(z,f['props'])>.99999 and dist(e[9],p)<.003:
                        hits.add((other,None,0.,0.,e[4]))
                    if (h['kind']!='thread' or f['code'][0]!=4003 or other not in h.get('physical_faces',())
                        or f['ft']!=h['feature'] or e[5]<359.99 or len(f['props'])<8):continue
                    angle=f['props'][7]/1000
                    step=dist(e[9],p)
                    if not (0<angle<1.56 and step>.001 and dist(e[9],[x-n*step for x,n in zip(p,z)])<.003):continue
                    for ix2 in q.ids([other]):
                        top=q.edges[ix2]
                        if (top[1]!='c' or top[5]<359.99 or dist(top[9],p)>.003 or
                            abs(top[4]-h['diameter']-2*step*tan(angle))>.003):continue
                        for pl in q.adj[ix2]:
                            if pl in faces and faces[pl]['code'][0]==4001 and dot(z,faces[pl]['props'])>.99999:
                                hits.add((pl,other,step,round(degrees(angle),4),top[4]))
        if len(hits)!=1:continue
        pl,cone,step,ang,d=hits.pop()
        if h.get('entry_face') not in (None,pl):continue
        depth=h.get('nominal_bore_depth')
        if cone is not None:
            if h['bore_end']!=0 or not depth or not any(s.get('endpoints') and
                dist(s['endpoints'][1],[x-n*depth for x,n in zip(p,z)])<.003 for s in h['segments']):continue
            h['entry_cone']=cone
            h['chamfers']=[dict(face=cone,plane=pl,axial=step,angle=ang,position=p)]
            h.update(mouth_face=cone,mouth_diameter=d)
        elif h['bore_end']==1 and not depth:
            if not any(s.get('full') and s.get('endpoints')and dist(s['endpoints'][0],p)<.003 for s in h['segments']):continue
            h['bore_through']=True
        elif h['bore_end']==0 and depth:
            # Nominal blind drilling is retained only when its end is supported by a
            # remaining tip or a transverse cut at the specified depth.
            target=[x-n*depth for x,n in zip(p,z)]
            tip=any(faces[i]['code'][0]==4003 and faces[i]['ft']==h['feature']and
                    abs(abs(dot(faces[i]['props'][3:6],z))-1000)<.01 for i in h.get('physical_faces',()))
            cuts=any(f['code'][0]==4002 and f.get('rev') and f['ft']!=h['feature'] and
                    abs(dot(f['props'][3:6],z))<.01 and
                    all(a-.002<=b<=c+.002 for a,b,c in zip(f['code'][2],target,f['code'][2][3:])) and
                    dist(target,[x+dot([u-v for u,v in zip(target,f['props'])],f['props'][3:6])*n/1e6
                                  for x,n in zip(f['props'],f['props'][3:6])])<f['props'][6]+.002
                    for f in faces.values())
            if not(tip or cuts):continue
        else:continue
        h.update(entry=p,entry_face=pl,center=p,origin_offset=0.)
        if h.get('bore_through') is not True:h.update(bore_depth=depth,bore_through=False)
        for stage in h.get('stages',()):
            if stage['kind'] in ('pilot','bore') and stage.get('depth') is None:
                stage.update(depth=h.get('bore_depth'),through=h['bore_through'],source='entry_and_wizard')
