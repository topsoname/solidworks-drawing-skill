// Launched by check_workstation.py. Test only the disposable loopback server it creates.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');

async function main(){
  const input=[];
  for await(const q of process.stdin)input.push(q);
  const {origin,name,password}=JSON.parse(Buffer.concat(input).toString('utf8'));
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
  assert.match(name,/^qa-[a-f0-9]+$/);
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1360,height:950}});
    const errors=[];
    page.setDefaultTimeout(12000);
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>{
      const url=new URL(route.request().url());
      if(url.origin===origin&&!/\/api\/intakes/.test(url.pathname))return route.continue();
      errors.push('Unexpected request during local form check');
      return route.abort();
    });
    await page.goto(origin);
    await page.fill('#username',name);
    await page.fill('#password',password);
    await page.click('#signin');
    const select=type=>page.click('[data-template="'+type+'"]');
    const brief=()=>page.inputValue('#brief');
    await select('turn');
    assert.match(await brief(),/单边留/);
    await select('plate');
    assert.match(await brief(),/板厚/);
    // Only file names reach the browser's pairing form. No CAD inputs are uploaded.
    const mock=name=>({name,mimeType:'application/octet-stream',buffer:Buffer.from('demo')});
    await page.setInputFiles('#files',[mock('070001 plate.SLDPRT'),mock('070001 drawing.SLDDRW')]);
    await page.locator('.paircount').waitFor();
    assert.equal(await page.locator('.filepair').count(),1);
    assert.ok(await page.locator('#send').isEnabled());
    await select('fixture');
    assert.equal(await page.inputValue('#technical'),'1. 去毛刺。');
    await page.fill('#technical','技术要求\n1. 去除毛刺。\n2. 清洗。');
    await Promise.all([page.waitForResponse(r=>r.url().endsWith('/fixture-technical')&&r.ok()),page.click('#saveTech')]);
    await page.reload();
    await select('fixture');
    assert.equal(await page.inputValue('#technical'),'1. 去除毛刺。\n2. 清洗。');
    await page.setInputFiles('#files',['底板','定位块','700003'].map(n=>mock(n+'.SLDPRT')));
    await page.locator('[data-edit="0"]').waitFor();
    assert.match(await brief(),/安装面 Ra 1\.6/);
    assert.equal(await page.locator('.filepair').count(),3);
    await page.click('[data-edit="1"]');
    assert.match(await brief(),/安装面 Ra 3\.2/);
    const change=await brief()+' 本件按确认配置加工。';
    await page.fill('#brief',change);
    await page.click('[data-edit="2"]');
    assert.match(await brief(),/安装面 Ra 3\.2/);
    assert.notEqual(await brief(),change);
    await page.click('[data-edit="1"]');
    assert.equal(await brief(),change);
    await page.click('#restore');
    assert.notEqual(await brief(),change);
    await page.click('[data-tab="admin"]');
    await page.locator('.stations > div').first().waitFor();
    assert.equal(await page.locator('.stations > div').count(),8);
    assert.equal(await page.locator('a[href^="codex:"]').count(),0);
    await page.click('[data-tab="jobs"]');
    await page.waitForSelector('h1');
    assert.match(await page.innerText('h1'),/任务管理/);
    await page.click('#logout');
    await page.waitForSelector('#signin');
    assert.deepEqual(errors,[]);
    console.log('Web workflow OK: login, instructions, matching, saved notes, batch edits, admin, jobs, logout');
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
