// Test the downloadable HTML as a local file, in a fresh browser with the network off.
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const {readFile} = require('node:fs/promises');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function check(page, kind) {
  await page.click('[data-sample="'+kind+'"]');
  await page.waitForSelector('canvas');
  await page.waitForFunction(()=>document.querySelector('canvas')?.width>0&&document.querySelector('#modelmsg')?.hidden);
  const ready=page.locator('#place'),blank=page.locator('#blankConfirmed');
  if(kind!=='fixture'){
    assert.ok(await blank.isChecked());
    assert.ok(await ready.isEnabled());
  }
  if (kind === 'disc') {
    assert.match(await page.innerText('#outline'), /151/);
    await page.fill('[data-amount="outer"]', '2');
    assert.match(await page.innerText('#outline'), /152/);
    assert.ok(!await blank.isChecked());
    assert.ok(await ready.isDisabled());
    await blank.check();
  }
  if(kind==='plate'){
    await blank.uncheck();
    assert.ok(await ready.isDisabled());
    await page.check('#editBlank [name=blankMode][value=custom]');
    await page.fill('#reviseBlankInfo','10');
    await page.click('#applyBlank');
    assert.ok(!await blank.isChecked());
    await blank.check();
  }
  let selected;
  if (kind === 'fixture') {
    assert.equal(await blank.count(),0);
    await ready.click();
    assert.match(await page.innerText('#finalCheck'),/本序孔范围[\s\S]*面 2（Φ12）/);
    await page.click('#returnEdit');
    await page.waitForSelector('#finalCheck',{state:'detached'});
    if (await page.isVisible('#fxEdit')) await page.click('#fxEdit');
    const faces=page.locator('#fxMount');
    const options=await faces.locator('option').evaluateAll(nodes=>nodes.map(n=>n.value).filter(v=>/^\d+$/.test(v)));
    const original=await faces.inputValue();
    const target=options.find(v=>v!==original);
    assert.ok(target);
    const side=options.find(v=>v!==original&&v!==target);
    assert.ok(side);
    await faces.selectOption(side);
    assert.ok(await ready.isDisabled());
    assert.match(await page.innerText('#submitbar'),/实测有 0 个孔口/);
    selected=Number(target);
    await faces.selectOption(target);
    if (await page.isVisible('#fxDone')) await page.click('#fxDone');
  }
  assert.ok(await ready.isEnabled(),await page.innerText('.layout'));
  await page.click('#place');
  const text=await page.innerText('#finalCheck');
  if(kind==='disc'){
    assert.match(text,/默认毛坯.*Φ160 × 72/);
    assert.match(text,/本序外圆[\s\S]*Φ152/);
    assert.match(text,/本序内孔[\s\S]*Φ35/);
    assert.match(text,/实际单边共 3\.5 mm/);
  }
  if(kind==='plate')assert.match(text,/自填毛坯.*板厚 10 mm/);
  if(kind==='fixture')assert.match(text,/本序孔范围[\s\S]*面 1（Φ10）/);
  const submit=page.locator('#finalPlace');
  assert.ok(await submit.isDisabled());
  assert.equal(await page.locator('input.ack').count(),1);
  await page.locator('input.ack').check();
  const [file]=await Promise.all([page.waitForEvent('download'),submit.click()]);
  const orders=JSON.parse(await readFile(await file.path(),'utf8'));
  assert.equal(orders.length,1);
  const [order]=orders;
  assert.equal(order.demo,true);
  assert.equal(order.dispatched,false);
  assert.equal(order.request.type,kind==='disc'?'turn':kind);
  const m=order.manufacturing;
  assert.equal(m.files.length,kind==='fixture'?1:2);
  assert.equal(m.units,'mm');
  if(kind!=='fixture'){
    assert.equal(m.blankConfirmed,true);
    assert.equal(order.plan.blankConfirmed,true);
    assert.equal(order.request.blankMode,m.blankMode);
    assert.ok(text.includes(m.blankSummary));
  }
  if(kind==='disc'){
    assert.ok(Object.values(order.plan.picks).some(p=>Number(p.allow)===2));
    assert.equal(m.blankMode,'default');
    assert.equal(m.blankFacts.outerMm,160);
    assert.deepEqual(m.turning.outer,[66,84,152]);
    assert.deepEqual(m.turning.inner,[35]);
    assert.deepEqual(m.turning.lands.map(t=>t.diameter),[66,84,152,84,35]);
    assert.equal(m.smallSteps.length,1);
    const [s]=m.smallSteps;
    assert.deepEqual([s.normalPerSideMm,s.extraFromStepMm,s.remainingPerSideMm],[1.5,2,3.5]);
    assert.ok(text.includes(s.description));
    for(const id of s.deferFaces)assert.equal(m.faces[id-1].mode,'later');
    assert.equal(m.faces[s.retainFace-1].mode,'rough');
  }
  if(kind==='plate'){
    assert.equal(m.blankMode,'custom');
    assert.equal(m.blankInfo,'板厚 10 mm');
    assert.equal(Number(m.confirmed.stock),10);
    assert.equal(m.faces.filter(f=>f.kind==='hole'&&f.mode==='laser').length,4);
  }
  if(kind==='fixture'){
    assert.equal(order.plan.mount,selected);
    assert.equal(m.confirmed.mount.face,selected+1);
    assert.equal(m.blankMode,undefined);
    assert.ok(text.includes(m.confirmed.holeScope));
    assert.deepEqual(m.confirmed.deferredHoles.map(h=>h.entryFace),[1,1]);
    assert.ok(m.confirmed.deferredHoles.every(h=>h.xyz[2]===0&&h.wallFaces.length===1));
    assert.ok(m.technicalItems.length>0);
  }
  await page.waitForSelector('#finalCheck',{state:'detached'});
  console.log('Offline demo OK',kind);
}

// Edit the actual form, never its in-memory plan. Check both what the
// operator approves and the values downloaded by a downstream consumer.
async function checkText(page,kind,requirement,verify,choose){
  await page.click('[data-sample="'+kind+'"]');
  await page.click('details.requirements summary');
  await page.fill('#reviseBrief',requirement);
  await page.click('#applyBrief');
  await page.waitForSelector('details.requirements:not([open])');
  if(choose)await choose(page);
  await page.check('#blankConfirmed');
  assert.ok(await page.isEnabled('#place'),await page.innerText('#submitbar'));
  await page.click('#place');
  const text=await page.innerText('#finalCheck');
  assert.ok(text.includes(requirement));
  await page.check('input.ack');
  const [file]=await Promise.all([page.waitForEvent('download'),page.click('#finalPlace')]);
  const [order]=JSON.parse(await readFile(await file.path(),'utf8'));
  assert.equal(order.request.text,requirement);
  assert.equal(order.manufacturing.requirements,requirement);
  for(const f of order.manufacturing.faces)assert.equal(f.mode,order.plan.picks[f.face-1].mode);
  const {rules,decisions}=order.manufacturing.interpretation;
  assert.ok(rules.every(row=>requirement.includes(row.quote)));
  assert.deepEqual(decisions.map(d=>[d.face,d.mode,d.allowance]),order.manufacturing.faces.map(d=>[d.face,d.mode,d.allowance]));
  verify(order.manufacturing,text);
  await page.waitForSelector('#finalCheck',{state:'detached'});
  console.log('Offline confirmed',requirement);
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge',headless:true});
  try {
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:950}});
    page.setDefaultTimeout(10000);
    const errors=[];
    page.on('pageerror',e=>{errors.push(e.message);console.error(e.message);});
    page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Network request from offline HTML');});
    await page.goto(pathToFileURL(path.resolve(__dirname,'../docs/index.html')).href);
    assert.equal(await page.locator('input[type=file],a[href^=http]').count(),0);
    for (const kind of ['disc','plate','fixture'])await check(page,kind);
    await checkText(page,'plate','板厚8mm，通孔全部留到后序。',(m,text)=>{
      assert.match(text,/普通通孔 4 个，本序切割 0 个，留后序 4 个/);
      assert.equal(m.confirmed.holes,'later');
      assert.deepEqual(m.plate.holes.map(h=>h.mode),Array(4).fill('later'));
      assert.deepEqual(m.faces.filter(f=>f.kind==='hole').map(f=>f.mode),Array(4).fill('later'));
    });
    const mixed='外圆单边留2mm、内孔单边留1mm、两端面单边留0.5mm';
    await checkText(page,'disc',mixed,(m,text)=>{
      assert.match(text,/Φ36/);assert.match(text,/总厚 63/);
      assert.deepEqual(m.turning.inner,[36]);
      assert.deepEqual([m.confirmed.outer,m.confirmed.inner,m.confirmed.end],['2','1','0.5']);
      assert.equal(Math.max(...m.turning.cuts.filter(c=>c.kind==='end').map(c=>c.fromDatum)),63);
    });
    await checkText(page,'disc',mixed+'，粗糙度Ra≤3.2',(m,text)=>{
      assert.equal(m.confirmed.ra,'3.2');
      assert.equal(m.confirmed.raLimits.all,true);
      assert.match(text,/Ra≤3\.2/);
    });
    await checkText(page,'disc','一般单边留1.5mm，仅前凸台Φ80外圆单边留3mm。',(m,text)=>{
      assert.match(text,/Φ83/);assert.match(text,/Φ86/);
      assert.deepEqual(m.faces.filter(f=>/凸台/.test(f.name)).map(f=>f.target),['Φ86','Φ83']);
      assert.equal(m.confirmed.outer,undefined);
    });
    const lands=m=>m.faces.filter(f=>/凸台|法兰外圆/.test(f.name)).map(f=>f.target);
    await checkText(page,'disc','一般单边留1.5mm，除前凸台Φ80外其余外圆单边留2mm。',(m,text)=>{
      assert.deepEqual(lands(m),['Φ83','Φ152','Φ84']);
      assert.match(text,/已排除在成组要求外/);
    });
    await checkText(page,'disc','一般单边留1.5mm，Φ80外圆短段单边留2.5mm。',m=>{
      assert.deepEqual(lands(m),['Φ83','Φ151','Φ85']);
    });
    await checkText(page,'disc',mixed+'。内孔精车后Ra1.6，本序Ra6.3。',m=>{
      assert.equal(m.confirmed.ra,'6.3');assert.equal(m.confirmed.raBySurface,undefined);
      assert.ok(m.interpretation.rules.some(k=>k.stage==='later'&&k.value==='1.6'));
    });
    await checkText(page,'disc','一般单边留1.5，Φ80外圆长段留2，短段留1。',m=>{
      assert.deepEqual(lands(m),['Φ84','Φ151','Φ82']);
    });
    for(const clause of ['四个通孔下道钻床加工','所有孔装配时配钻','4-Φ16通孔由钳工配钻',
                         '普通通孔严禁激光切割','4-Φ16孔不允许切割']){
      await checkText(page,'plate','板厚8mm，外形按图，'+clause+'。',(m,text)=>{
        assert.equal(m.confirmed.holes,'later');assert.match(text,/切割 0 个/);
        assert.ok(m.plate.holes.every(h=>h.mode==='later'));
      });
    }
    await checkText(page,'plate','板厚8，四个通孔按图切到位后由钳工去毛刺。',(m,text)=>{
      assert.equal(m.confirmed.holes,'through');assert.match(text,/切割 4 个，留后序 0 个/);
      assert.ok(m.plate.holes.every(h=>h.mode==='laser'));
    });
    await checkText(page,'plate','板厚8，普通通孔按图切割。',(m,text)=>{
      assert.match(text,/切割 2 个，留后序 2 个/);
      assert.deepEqual(m.plate.holes.map(h=>h.mode),['later','laser','later','laser']);
      assert.deepEqual(m.interpretation.decisions.filter(d=>d.reason==='manual').map(d=>d.face),
        m.plate.holes.filter(h=>h.mode==='later').map(h=>h.face));
    },async page=>{
      const group=page.locator('details[data-family="hole"]');
      if(await group.getAttribute('open')===null)await group.locator('summary').click();
      for(const i of [0,2]){
        await page.check('#blankConfirmed');
        await group.locator('[data-row] select[data-mode]').nth(i).selectOption('later');
        assert.ok(!await page.isChecked('#blankConfirmed'));
        assert.ok(await page.isDisabled('#place'));
      }
    });
    await checkText(page,'plate','板厚8，除Φ16通孔外，所有孔本序严禁激光切割。',(m,text)=>{
      assert.equal(m.plate.holes.filter(h=>h.mode==='laser').length,4);
      assert.doesNotMatch(text,/冲突孔/);
      assert.ok(m.interpretation.decisions.every(d=>!d.conflictingRules&&d.reason!=='manual'));
    });
    await checkText(page,'plate','板厚8，4-Φ16通孔本序切割，所有孔本序严禁激光切割。',(m,text)=>{
      assert.match(text,/已确认冲突孔/);assert.doesNotMatch(text,/已排除在成组要求外/);
      assert.deepEqual(m.plate.holes.map(h=>h.mode),['laser','later','later','later']);
      const picked=m.interpretation.decisions.filter(d=>d.conflictingRules);
      assert.equal(picked.length,4);
      assert.ok(picked.every(d=>d.reason==='manual'&&d.conflictingRules.length===2&&!d.excludedBy));
    },async page=>{
      const group=page.locator('details[data-family="hole"]');
      const alert=await group.locator('[role="alert"]').innerText();
      assert.match(alert,/4-Φ16通孔本序切割/);assert.match(alert,/所有孔本序严禁激光切割/);
      assert.match(await page.innerText('#cutScope'),/待选 4 个/);
      await page.check('#blankConfirmed');
      assert.ok(await page.isDisabled('#place'));
      await group.locator('[data-row] select[data-mode]').first().selectOption('laser');
      assert.match(await page.innerText('#cutScope'),/待选 3 个/);
      assert.ok(!await page.isChecked('#blankConfirmed'));
      await page.check('#blankConfirmed');
      assert.ok(await page.isDisabled('#place'));
      await group.locator('[data-conflict]').selectOption('later');
      assert.ok(!await page.isChecked('#blankConfirmed'));
      assert.match(await page.innerText('#cutScope'),/切割 1 个，留后序 3 个/);
    });
    await checkText(page,'plate','板厚8mm，外形按图，通孔执行临时方案。',(m,text)=>{
      assert.equal(m.confirmed.holes,'later');assert.match(text,/逐面选择/);
      assert.equal(m.interpretation.decisions.filter(d=>d.reason==='manual'&&d.clarified).length,4);
    },async page=>{
      assert.ok(await page.isDisabled('#place'));
      assert.equal(await page.locator('[data-row] select[data-mode]').count(),4);
      assert.match(await page.innerText('#cutScope'),/待选 4 个/);
      await page.selectOption('[data-mode="hole"]','later');
    });
    await page.click('[data-sample="plate"]');
    await page.click('details.requirements summary');
    await page.fill('#reviseBrief','板厚8mm，外轮廓单边留2mm，通孔切到位。');
    assert.ok(await page.isDisabled('#applyBrief'));
    assert.ok(await page.isDisabled('#place'));
    assert.match(await page.innerText('#editIssue'),/轮廓放量/);
    await page.fill('#reviseBrief','板厚8，通孔本序只割引孔，后续再铰。');
    assert.ok(await page.isDisabled('#applyBrief'));
    assert.ok(await page.isDisabled('#place'));
    assert.match(await page.innerText('#editIssue'),/不支持.*引孔/);
    console.log('Offline unsupported profile stock blocked before confirmation');
    await page.click('[data-sample="disc"]');
    await page.uncheck('#blankConfirmed');
    await page.check('#editBlank [name=blankMode][value=custom]');
    await page.fill('#reviseBlankInfo','圆钢 Φ150 × 72 mm');
    await page.click('#applyBlank');
    assert.match(await page.innerText('#blankConflict'),/Φ150 小于本序所需 Φ151/);
    assert.ok(await page.isDisabled('#place'));
    await page.fill('#reviseBlankInfo','圆钢 Φ155 × 72 mm');
    await page.click('#applyBlank');
    await page.check('#blankConfirmed');
    await page.click('#place');
    assert.match(await page.innerText('#finalCheck'),/自填毛坯.*Φ155/);
    assert.ok(await page.isDisabled('#finalPlace'));
    await page.click('#returnEdit');
    await page.waitForSelector('#finalCheck',{state:'detached'});
    await page.uncheck('#blankConfirmed');
    await page.check('#editBlank [name=blankMode][value=default]');
    await page.click('#applyBlank');
    await page.check('#blankConfirmed');
    await page.click('#place');
    assert.match(await page.innerText('#finalCheck'),/默认毛坯.*Φ160/);
    assert.doesNotMatch(await page.innerText('#finalCheck'),/Φ155/);
    console.log('Offline demo OK blank conflict and correction');
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
