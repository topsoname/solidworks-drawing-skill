"""Check a clean source tree or downloaded ZIP contents, with no CAD or third-party imports."""
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile
import io
import json
import re
import urllib.parse

ROOT=Path(__file__).resolve().parents[1]
SKIP={'.git','.venv','__pycache__','node_modules','workstation-data','.local'}
TEXT={'','.py','.mjs','.cjs','.md','.html','.cmd','.ps1','.cs','.json','.yml','.yaml',
      '.css','.svg','.txt','.gitignore','.gitattributes'}
SIGNATURE=b'\x89PNG\r\n\x1a\n'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def source_files():
    for f in ROOT.rglob('*'):
        name=f.relative_to(ROOT)
        if SKIP.intersection(name.parts) or name.parts[:2] in (
                ('workstation','frozen'),('workstation','references'),('workstation','jobs')):
            continue
        require(not f.is_symlink(), 'Unexpected link '+str(name))
        if f.is_file():
            yield f


class Page(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in ('script','link','img','iframe','source','object','video','audio'):
            for key,value in attrs:
                if key in ('src','href','srcset','data') and value:
                    require(value.startswith('data:'),'External resource in offline demo')


def inspect(f):
    data=f.read_bytes()
    name=f.relative_to(ROOT).as_posix()
    if name=='docs/offline-demo.zip':
        with ZipFile(io.BytesIO(data)) as demo:
            require(demo.namelist()==['index.html'] and not demo.comment and
                    demo.read('index.html')==(ROOT/'docs/index.html').read_bytes(),name)
        return
    if f.suffix=='.png':
        require(name in ('docs/workstation-preview.png','docs/web-face.png',
                         'docs/web-upload.png','docs/web-confirm.png') and
                data.startswith(SIGNATURE) and data.endswith(b'IEND\xaeB\x60\x82'),name)
        return
    if f.suffix=='.docx':
        require(name in ('skills/solidworks-drawing/references/drawing-guide.docx',
                         'skills/solidworks-process-drawing/references/drawing-guide.docx'),name)
        with ZipFile(io.BytesIO(data)) as doc:
            require(doc.testzip() is None and 'word/document.xml' in doc.namelist(),name)
            for entry in doc.namelist():
                if entry.endswith(('.rels','.xml')):
                    ElementTree.fromstring(doc.read(entry))
                elif entry.startswith('word/media/') and entry.endswith('.png'):
                    require(doc.read(entry).startswith(SIGNATURE),name)
                else:
                    require(entry=='docProps/thumbnail.jpeg' and doc.read(entry).startswith(b'\xff\xd8'),name)
        return
    require(f.suffix.lower() in TEXT,'Unexpected file '+name)
    s=data.decode('utf-8-sig')
    require('\0' not in s and '\ufffd' not in s,'Unreadable text in '+name)
    if f.suffix=='.py':
        compile(data,name,'exec')
    if f.suffix=='.json':
        json.loads(s)
    if f.suffix=='.svg':
        ElementTree.fromstring(s)
    if name=='docs/index.html':
        page=Page()
        page.feed(s)
        page.close()
    # Anonymous contributors must be able to run without an author's home or a secret.
    require(not re.search(r'(?i)(?:sk-[a-z0-9]{22,}|gh[porsu]_[a-z0-9]{24,}|github[_]pat[_][a-z0-9_]{25,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',s),
            'Possible secret in '+name)


def guide(name, other):
    source=(ROOT/name).read_text('utf8')
    links=re.findall(r'\]\(([^)\s]+)\)|<img[^>]+src="([^"]+)"',source)
    local={a or b for a,b in links if not urllib.parse.urlsplit(a or b).scheme}
    require(other in local and {'#web','#native'}<=local,'Missing language or workflow link in '+name)
    for path in local:
        ref,_,anchor=path.partition('#')
        f=ROOT/ref if ref else ROOT/name
        require(f.resolve().is_relative_to(ROOT) and f.exists(),'Broken link '+path)
        if anchor:
            page=f.read_text('utf-8-sig')
            titles=[re.sub(r'[^\w\- ]','',t.lower()).strip().replace(' ','-')
                    for t in re.findall('^#+ +(.+)$',page,re.M)]
            require(anchor in titles or 'id="'+anchor+'"' in page,'Broken section link '+path)
    print('Guide links OK',name,len(local))


def main():
    n=0
    for f in source_files():
        try:
            inspect(f)
        except Exception as exc:
            raise SystemExit(f'Check {f.relative_to(ROOT)} ({type(exc).__name__})') from None
        n+=1
    guide('README.md','README.en.md')
    guide('README.en.md','README.md')
    print('Public files readable',n)


if __name__=='__main__':
    main()
