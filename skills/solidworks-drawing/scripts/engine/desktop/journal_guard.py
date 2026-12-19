import sys,time,json
from pathlib import Path
from native import Windows
# Local crash guard for the broker's documented temporary journal-folder setting.
# It never controls windows or SOLIDWORKS processes.
f=Path(sys.argv[1]);owner=json.loads(sys.argv[2]);n=Windows()
while True:
 r=json.loads(f.read_text(encoding='utf-8'))
 if r.get('restored') or r.get('restore_conflict'):break
 if not n.matches(owner) or time.time()-r['started']>45:
  n.journal=(r,f);n.restore_journal(force=True);break
 time.sleep(.25)
