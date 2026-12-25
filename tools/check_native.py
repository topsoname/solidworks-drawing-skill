"""Exercise the native drawing and workstation readers on one synthetic part, locally."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

from check_workstation import workspace


def read(path):
    return path.read_text('utf-8-sig')


def require(ok, why):
    if not ok:
        raise SystemExit(why)


def run(folder, env, *args, quiet=False):
    cmd=[sys.executable, '-B','-Xutf8',*map(str,args)]
    result=subprocess.run(cmd,cwd=folder,env=env,stdout=subprocess.PIPE if quiet else None)
    require(result.returncode==0,f'{args[0]} returned {result.returncode}')


def close_exercise(profile):
    """Stop only the broker started for this isolated, disposable exercise."""
    lane=profile/'broker/runtime'
    heartbeat=lane/'heartbeat.json'
    if not heartbeat.exists() or json.loads(heartbeat.read_text('utf8'))['time']==0:
        return
    state=json.loads((lane/'state.json').read_text('utf8'))
    if any(s.get('worker') or s.get('lease_id') or s.get('state')!='closed' for s in state['sessions'].values()):
        raise RuntimeError('Practice session is still active')
    request=lane/'inbox'/(uuid.uuid4().hex+'.json')
    request.parent.mkdir(exist_ok=True)
    tmp=request.with_suffix('.tmp')
    tmp.write_text(json.dumps({'action':'stop-service'}),'utf8')
    tmp.replace(request)
    for _ in range(100):
        if json.loads(heartbeat.read_text('utf8'))['time']==0:
            try:
                (lane/'broker.lock').unlink(missing_ok=True)
                return
            except PermissionError:
                pass
        time.sleep(.1)
    raise TimeoutError('Practice service did not stop')


def check(base, prefs):
    site, home, env=workspace(base)
    run(site,env,'setup.py','--prepare',quiet=True)
    design=Path(env['SW_DRAWING_HOME'])
    design.mkdir(exist_ok=True)
    if prefs:
        options=json.loads(read(prefs))
        fields={'solidworks','template','part_template','frame','standard','language','views'}
        require(isinstance(options,dict) and not options.keys()-fields,'Only CAD paths and language options are accepted')
        for f in (design/'settings.json',home/'cad.json'):
            f.write_text(json.dumps(options),'utf8')
    src=base/'skills/solidworks-drawing/scripts'
    pair=home/'practice'
    print('1/3  Create a synthetic part, draw, reopen and audit with SOLIDWORKS',flush=True)
    try:
        run(src,env,'run.py','reproduce','--out',pair)
    finally:
        close_exercise(design)
    parts=list(pair.glob('*.SLDPRT'))
    drawings=list(pair.glob('*.SLDDRW'))
    require(len(parts)==len(drawings)==1,'Expected one native model and drawing')
    part,drawing=parts[0],drawings[0]
    require(drawing.stem==part.stem+'_工艺待审','The sample must use its own model name and retain its review status')
    digest=lambda f:sha256(f.read_bytes()).hexdigest()
    fingerprints=[digest(part),digest(drawing)]
    work=home/'readback'
    work.mkdir()
    fixture,finished,notes=(work/k for k in ('fixture','pair','notes'))
    tasks=[
        dict(op='inspect',fixture=True,part=str(part),out=str(fixture)),
        dict(op='inspect',part=str(part),drawing=str(drawing),out=str(finished)),
        dict(op='technical',drawing=str(drawing),digest=fingerprints[1],out=str(notes)),
    ]
    manifest=work/'inputs.json'
    manifest.write_text(json.dumps(tasks),'utf8')
    print('2/3  Inspect the fixture configuration, native pair and drawing notes',flush=True)
    run(site,env,'cad/bridge.py',manifest)
    run(site,env,'cad/preview.py',finished)
    print('3/3  Compare native geometry, references, digest and preview',flush=True)
    def scan(folder):
        return json.loads(read(folder/'scan.json'))
    fx,doc,tech=map(scan,(fixture,finished,notes))
    require(all(r.get('ok') for r in (fx,doc,tech)),'Reader did not accept all inputs')
    require(fx['fixture'] and fx['configurations'],'Missing active fixture configuration')
    active=next(c for c in fx['configurations'] if c['name']==fx['original'])
    raw=scan(fixture/('cfg-'+str(active['index'])))
    ops=raw['holes']['operations']
    require(sorted(round(h['d'],3) for h in ops)==[6.6]*5+[46.] and
            all(h['through'] is True for h in ops),'Wrong diameter, count or end condition')
    require(doc['sourcePair']['savedReference']==part.name and doc['sourcePair']['drawing']==drawing.name,
            'Original model reference missing')
    require(doc['triangles']>0 and (finished/'mesh.bin').stat().st_size>4 and
            doc['sheets'] and (finished/'page-0.png').is_file(),'Missing web geometry or preview')
    require(len(doc['sheets'])==1 and doc['sheets'][0]['name'],'Missing drawing sheet name')
    require(tech['technical'] and tech['pages'] and tech['digest']==fingerprints[1],
            'Drawing reader did not inspect the generated sample')
    require([digest(part),digest(drawing)]==fingerprints,'A preflight modified its input')
    print('PASS  Native drawing, six through holes, saved reference, note reader, preview and unchanged inputs')


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--cad',type=Path,help='Optional cad.json with explicit local paths or English view names')
    args=parser.parse_args()
    require(os.name=='nt' and sys.maxsize>2**32,'This test requires Windows x64 with SOLIDWORKS installed')
    require(shutil.which('node'),'Install Node.js 24 before running this test')
    print('This check uses temporary files. Use start.cmd reproduce to keep the example.',flush=True)
    with TemporaryDirectory(prefix='sw-check-') as path:
        check(Path(path).resolve(),args.cad)


if __name__=='__main__':
    main()
