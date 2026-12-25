// Test the downloadable HTML as a local file, in a fresh browser with the network off.
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const {readFile} = require('node:fs/promises');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function check(page, kind) {
  await page.click('[data-sample="'+kind+'"]');
  await page.waitForSelector('canvas');
  await page.waitForFunction(()=>document.querySelector('canvas')?.width>0);
  if (kind === 'disc') {
    assert.match(await page.innerText('#outline'), /151/);
    await page.fill('[data-amount="outer"]', '2');
    assert.match(await page.innerText('#outline'), /152/);
  }
  let selected;
  if (kind === 'fixture') {
    if (await page.isVisible('#fxEdit')) await page.click('#fxEdit');
    const faces=page.locator('#fxMount');
    const options=await faces.locator('option').evaluateAll(nodes=>nodes.map(n=>n.value).filter(v=>/^\d+$/.test(v)));
    const original=await faces.inputValue();
    const target=options.find(v=>v!==original);
    assert.ok(target);
    selected=Number(target);
    await faces.selectOption(target);
    if (await page.isVisible('#fxDone')) await page.click('#fxDone');
  }
  await page.click('#place');
  const submit=page.locator('#finalPlace');
  assert.ok(await submit.isDisabled());
  await page.locator('input.ack').check();
  const [file]=await Promise.all([page.waitForEvent('download'),submit.click()]);
  const orders=JSON.parse(await readFile(await file.path(),'utf8'));
  assert.equal(orders.length,1);
  const [order]=orders;
  assert.equal(order.demo,true);
  assert.equal(order.dispatched,false);
  assert.equal(order.request.type,kind==='disc'?'turn':kind);
  if(kind==='disc')assert.ok(Object.values(order.plan.picks).some(p=>Number(p.allow)===2));
  if(kind==='fixture')assert.equal(order.plan.mount,selected);
  await page.waitForSelector('#finalCheck',{state:'detached'});
  console.log('Offline demo OK',kind);
}

(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
  try {
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:950}});
    page.setDefaultTimeout(10000);
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Network request from offline HTML');});
    await page.goto(pathToFileURL(path.resolve(__dirname,'../docs/index.html')).href);
    for (const kind of ['disc','plate','fixture'])await check(page,kind);
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
