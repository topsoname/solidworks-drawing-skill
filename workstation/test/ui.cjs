const { chromium }=require('playwright');
const path=require('node:path');
const root=process.env.DRAWING_PORTAL_HOME||path.resolve('..','workstation-data');
const base=process.env.TEST_URL||'http://127.0.0.1:8766/';
const assert=require('node:assert/strict');
(async()=>{
  const b=await chromium.launch({channel:'msedge',headless:true});
  const ctx=await b.newContext({viewport:{width:1440,height:960}});
  const page=await ctx.newPage();
  const snap=n=>page.screenshot({path:path.join(root,'checks',n+'.png'),fullPage:true});
  const errors=[];
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message);});
  page.setDefaultTimeout(7000);
  try{
    await page.goto(base);
    await page.waitForSelector('#username');
    await snap('login');
    await page.fill('#username',process.env.TEST_NAME);
    await page.fill('#password',process.env.TEST_PASS);
    await page.click('#signin');
    await page.waitForSelector('#spec');
    await snap('desk');
    await page.click('[data-type="plate"]');
    await page.click('[data-size="10"]');
    assert.equal(await page.inputValue('#size'),'10');
    await page.waitForSelector('#files',{state:'attached'});
    await page.setInputFiles('#files',[{name:'demo.SLDPRT',mimeType:'application/octet-stream',buffer:Buffer.from('123')}]);
    assert.match(await page.innerText('#panel'),/缺少/);
    await page.setInputFiles('#files',[{name:'demo.SLDDRW',mimeType:'application/octet-stream',buffer:Buffer.from('456')}]);
    assert.match(await page.innerText('#panel'),/已配对/);
    await snap('upload');
    await page.click('[data-rm="1"]');
    await page.setViewportSize({width:390,height:844});
    await page.click('[data-type=shaft]');
    await snap('mobile');
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.click('#logout');
    await page.waitForSelector('#username');
    assert.equal(errors.length,0);
    console.log('通过 登录、选型、板厚选择、文件配对、手机布局及退出');
  } catch(e) {
    await snap('error-ui'); console.error(e.message.slice(0,450));process.exitCode=1;
  }finally{await b.close();}
})();
