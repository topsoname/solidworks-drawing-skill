"""One-time extraction into the launcher's brand-new, isolated Python directory."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import time
import sys
import zipfile


def install():
    bin_dir=Path(sys.executable).resolve().parent
    if not (bin_dir/'python312._pth').is_file() or (bin_dir/'ready-v1').exists():
        raise RuntimeError("Only run through start.cmd in a fresh embedded environment")
    # The review and layout demo needs only the embedded standard library.
    # Its marker lives in a separate directory so CAD never reuses a partial install.
    if os.environ.get('SWD_DEMO_ONLY')=='1':
        (bin_dir/'ready-v1').write_text('CPython demo only\n',encoding='ascii')
        return
    packages=json.loads(Path(__file__).with_name("packages.json").read_text("utf8"))
    site=bin_dir/'Lib/site-packages'
    site.mkdir(parents=True,exist_ok=False)
    cache=os.environ.get('SW_DRAWING_PACKAGES')
    for p in packages[1:]:
        key=p['name']
        if key not in ('numpy','pywin32') or not p['url'].startswith('https://files.pythonhosted.org/'):
            raise RuntimeError('Unknown package source')
        file=Path(cache or bin_dir.parent)/(key+'.zip')
        if not cache:
            print('Downloading', key, flush=True)
            curl=Path(os.environ['SystemRoot'])/'System32/curl.exe'
            command=[str(curl),'-fsSL','--proto','=https','--proto-redir','=https',
                     '--connect-timeout','30','--max-time','240','-o',str(file),p['url']]
            for attempt in range(3):
                result=subprocess.run(command)
                if result.returncode==0:
                    break
                if attempt==2:
                    result.check_returncode()
                print('Download interrupted. Retrying',key,flush=True)
                time.sleep(2*(attempt+1))
        if hashlib.sha256(file.read_bytes()).hexdigest()!=p['sha256']:
            raise RuntimeError('Unexpected download for '+key)
        with zipfile.ZipFile(file) as z:
            if any(not (site/n).resolve().is_relative_to(site) for n in z.namelist()):
                raise ValueError("Invalid package path")
            z.extractall(site)
        if not cache:file.unlink()
    (bin_dir/'python312._pth').write_text(
        'python312.zip\n.\nLib/site-packages\nLib/site-packages/win32\n'
        'Lib/site-packages/win32/lib\nLib/site-packages/pythonwin\n'
        'Lib/site-packages/pywin32_system32\nimport site\n',encoding='ascii')
    subprocess.run([sys.executable,'-B','-c',
                    'import numpy, pythoncom, win32gui, win32com.client.dynamic'],check=True)
    (bin_dir/'ready-v1').write_text('CPython + NumPy + pywin32\n',encoding='ascii')


if __name__=='__main__':
    install()
