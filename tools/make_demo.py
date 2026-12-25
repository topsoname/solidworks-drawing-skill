"""Rebuild the self-contained offline example from the shipped browser code."""
from base64 import b64encode
from pathlib import Path
import json
import re
import sys

root=Path(__file__).resolve().parents[1]
public=root/'workstation/public'
docs=root/'docs'


def text(p):
    return p.read_text('utf-8-sig')


def inline(mime,data):
    return 'data:'+mime+';base64,'+b64encode(data.encode('utf8')).decode('ascii')


def build():
    modules={}
    logo=inline('image/svg+xml',text(public/'logo.svg'))
    for name in ['app','art','fixture-profile','fixture-technical','fixture-suggest','instructions',
                 'spec','fixture','fixture-review','mesh','plan','review']:
        code=text(public/(name+'.mjs'))
        if name=='app':
            code=code.split('export const brand=')[0]+"""
export const api=(...args)=>globalThis.sampleRequest(...args);
let timer;
export function toast(message){
  const el=$('#toast');el.textContent=message;el.classList.add('on');
  clearTimeout(timer);timer=setTimeout(()=>el.classList.remove('on'),3400);
}
"""
        if name=='review':
            code=code.replace("fetch('/api/'+this.base+'/mesh/'+this.i)","globalThis.sampleMesh()")
            code=code.replace("}else $('#drawing').onclick=()=>this.sheet();","}else $('#drawing').remove();")
            code=code.replace('重新选件','重置样件').replace('确认工单 · ','确认示例 · ')
            code=code.replace('本机预检，确认后下载工单','离线演示，确认后可下载示例工单')
            code=code.replace('工艺确认单.json','虚构样件-工艺确认单.json')
            code=code.replace('已导出本机工单，尚未派单出图','已下载示例工单。演示不会启动 CAD。')
        code=re.sub(r"""from ['"]\./([a-z-]+)\.mjs['"]""",r"from 'sw-\1'",code)
        if re.search(r'\b(fetch|XMLHttpRequest|WebSocket)\s*\(',code):
            raise ValueError('Unexpected network call in '+name)
        modules['sw-'+name]=inline('text/javascript',code)
    css='\n'.join(text(public/(s+'.css')) for s in ('site','confirm','pairs','fixture'))
    entry=text(docs/'demo.mjs').replace('__LOGO__',logo)
    assert '</script' not in entry.lower()
    return """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none'; img-src data: blob:; script-src 'unsafe-inline' data:; style-src 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>工艺出图工作站 · 交互示例</title>
<link rel="icon" href=\""""+logo+"""">
<style>
"""+css+"""
.demo-tag{color:var(--muted);font-size:13px}.profile a{color:var(--blue);text-decoration:none;font-weight:600}
@media(max-width:680px){.demo-tag{font-size:12px}.top .profile a{display:none}.title{flex-wrap:wrap}}
</style>
<script type="importmap">"""+json.dumps({'imports':modules},separators=(',',':'))+"""</script>
</head>
<body>
<div id="app"><p>请在新版 Edge、Chrome 或 Firefox 中打开下载好的 HTML 文件。</p></div>
<div id="toast" role="status" aria-live="polite"></div>
<script type="module">
"""+entry+"""
</script></body></html>
"""


if __name__=='__main__':
    result=build()
    output=docs/'index.html'
    if '--check' in sys.argv:
        if not output.is_file() or text(output)!=result:raise SystemExit('Run python tools/make_demo.py')
    else:
        output.write_text(result,encoding='utf8',newline='\n')
    print('Offline demo:',len(result.encode('utf8')),'bytes')
