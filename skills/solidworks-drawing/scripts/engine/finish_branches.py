"""Read every native surface leader. Do not trust a non-dangling parent alone."""
from math import dist, isfinite
from association_guard import require,nearest,confirm
from surface_process import ra_value,capture,plain


def trace(a,edges,view,identify):
    """Validate a single Ra with two or more branches on distinct model faces."""
    from turret_surfaces import _arc,_projection
    targets=list(a.get('targets',()))
    leaders=a.get('leader',())
    text=a.get('text',())
    if (len(targets)<2 or len(leaders)!=len(targets) or
            a.get('cnt',len(targets))!=len(targets) or a.get('kind')!=1 or len(text)!=1 or
            any(type(i)!=int or i not in edges for i in targets) or len(set(targets))!=len(targets)):
        return dict(reason='compound_symbol')
    grade=ra_value(text[0][0],a.get('process'))
    if not grade:return dict(reason='compound_symbol')
    faces=[]
    corners=[]
    for i,points in zip(targets,leaders):
        g=edges[i]
        face=identify(i)
        if face is None or not _projection(g,view):
            return dict(reason='ambiguous_projection',edge=i)
        if (not points or len(points)<6 or len(points)%3 or
                any(type(x) not in (int,float) or not isfinite(x) for x in points) or
                dist(points[-6:-4],points[-3:-1])<.01):
            return dict(reason='invalid_finish_branch',edge=i)
        if g[1]=='l':shape=('line',g[2:4],g[4:6])
        else:shape=('arc',g[2:4],*_arc(g,view['scale']))
        _,error,room=nearest(shape,points[-3:-1])
        if error>=.05:return dict(reason='stale_attachment',edge=i)
        if room<=.10:corners.append(i)
        faces.append(face)
    if len(set(faces))!=len(targets):
        return dict(reason='shared_or_zoned',faces=faces)
    out=dict(edges=targets,faces=faces,ra=grade)
    if corners:out.update(reason='branch_on_corner',corners=corners)
    return out


def propose(result,annotations,requested,analyze):
    """Only re-plan a demonstrably failed simple symbol, never change its process."""
    from turret_surfaces import _same_grade
    issues=result['review']
    if not issues or any(x['reason']!='branch_on_corner' for x in issues):return
    old={}
    by_name={(k,a['n']):a for k,rows in annotations.items() for a in rows if a['t']==7}
    members=set()
    for rec in issues:
        key=rec['source']
        ids=set(rec['faces'])
        mark=by_name[key]
        if (not mark.get('process') or not plain(mark['process']) or members&ids or
                not ids<=set(result['machined']) or
                any(not _same_grade(requested.get(i),rec['ra']) for i in ids)):
            return
        old[key]=rec
        members.update(ids)
    clean={k:[a for a in rows if (k,a['n']) not in old] for k,rows in annotations.items()}
    proposal=analyze(clean)
    if proposal['review']:return
    sites=[p for p in proposal['additions'] if members.intersection(p['faces'])]
    if not sites or any('point' in p or p.get('section_trace') for p in sites):return
    wanted=[i for p in sites for i in p['faces']]
    if len(set(wanted))!=len(wanted) or set(wanted)!=members:return
    # Preserve independent groups. Common-line consolidation is allowed only
    # within one previously shared symbol and the existing same-series policy.
    if any(not any(set(p['faces'])<=set(d['faces']) for d in issues) for p in sites):return
    result['branch_repair']=dict(originals=list(old.values()),sites=sites,faces=sorted(members))


def replace(batch,data,scan,refs,requested,bounds,result):
    """Stage replacements, prove their exact coverage, then retire old symbols.

    This routine operates on the caller's disposable working copy. A failure
    raises before publication. No source symbol is removed on a staging error.
    """
    from turret_native import finish_pass
    plan=result.get('branch_repair')
    if not plan:return 0
    batch.api['require_copy'](batch.m)
    originals={}
    for r in plan['originals']:
        k,name=r['source']
        old=batch.ob[k][name]
        edges=[batch.verify_edge(k,i) for i in r['edges']]
        require(old.GetType==7 and old.GetLeaderCount==len(edges),'原分叉粗糙度已变化')
        confirm(batch.b.V[k],old,edges)
        process=capture(old.GetSpecificAnnotation)
        require(plain(process) and ra_value(process['fields'][4] or process['fields'][7],process)==r['ra'],
                '粗糙度参数或工艺要求发生变化')
        originals[k,name]=old
    batch.read()
    fresh=finish_pass(data,scan,batch.data(),batch.ob,refs,requested,bounds)
    require(fresh.get('branch_repair')==plan,'原分叉附着或可用位置有变化')
    made={}
    for site in plan['sites']:
        k=site['view']
        v=batch.b.V[k]
        edge=batch.verify_edge(k,site['edge'])
        ann=batch.api['rough'](batch.m,v,edge,*site['xy'],site['ra'],site['xy'],0,site.get('angle'))
        confirm(v,ann,[edge])
        require(not ann.GetLeaderCount and (k,ann.GetName) not in originals and
                (k,ann.GetName) not in made,'新符号未保留独立的原生直标')
        made[k,ann.GetName]=set(site['faces'])
    batch.read()
    rows={k:[a for a in group if (k,a['n']) not in originals] for k,group in batch.data().items()}
    def prove(rows):
        result=finish_pass(data,scan,rows,batch.ob,refs,requested,bounds)
        read={tuple(r['source']):set(r['faces']) for r in result['symbols']}
        require(not result['review'] and set(plan['faces'])<=set(result['coverage']['verified']) and
                all(read.get(k)==ids for k,ids in made.items()),'新粗糙度未能按原要求完整覆盖逐面落点')
    prove(rows)
    for (k,name),old in originals.items():
        require(batch.ob[k].get(name)==old,'原粗糙度引用已变化')
        require(batch.api['remove'](batch.m,old),'原分叉粗糙度未能安全移除')
    batch.read()
    require(not any(n in batch.ob[k] for k,n in originals),'存在未移除的原符号')
    prove(batch.data())
    return len(made)
