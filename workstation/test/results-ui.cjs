// Offline browser QA. This script can only connect to the separate loopback test instance.
const {chromium}=require('playwright');
const path=require('node:path'),fs=require('node:fs');
const {createHash}=require('node:crypto');
const assert=require('node:assert/strict');
const root=path.resolve('..','workstation-data','checks');
const base='http://127.0.0.1:18767/';
const cfg=JSON.parse(fs.readFileSync(path.join(root,'http-qa','settings.json'),'utf8'));
assert.equal(cfg.port,18767);
assert.equal(path.resolve(cfg.outputRoot),path.join(root,'http-qa','test-share'));
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 const errors=[];
 async function enter(user){
   const ctx=await browser.newContext({viewport:{width:1440,height:960}});
   const p=await ctx.newPage();
   p.setDefaultTimeout(6000);
   p.on('pageerror',e=>errors.push(e.message));
   await p.goto(base);await p.fill('#username',user);
   await p.fill('#password','workflow-preview');
   await p.click('#signin');await p.waitForSelector('#spec');
   return p;
 }
 const snap=(p,name)=>p.screenshot({path:path.join(root,name+'.png'),fullPage:true});
 async function post(p,url,body,token=true,origin=true){
   return p.evaluate(async({url,body,token})=>{
     const me=await(await fetch('/api/me')).json();
     const r=await fetch('/api/'+url,{method:'POST',headers:{'X-RP-Token':token?me.csrf:'','content-type':'application/json'},body:JSON.stringify(body)});
     return {code:r.status,data:await r.json()};
   },{url,body,token});
 }
 const get=(p,url)=>p.request.get(base+'api/'+url);
 const data=async(p,u)=>await(await get(p,u)).json();
 try{
   const p=await enter('预检员');
   assert.equal(await p.locator('[data-tab=admin]').count(),0);
   const st=await data(p,'status'),success=st.jobs.filter(j=>j.state==='complete');
   assert(!st.stations);
   assert(success.length&&st.jobs.some(j=>j.state==='timeout'));
   const a=await enter('检查管理员');
   const sa=await data(a,'status');
   assert.equal(sa.stations.length,5);
   const other=sa.jobs.find(j=>!st.jobs.some(x=>x.id===j.id));
   assert(other);
   assert.equal((await get(p,'jobs/'+other.id)).status(),404);
   assert.equal((await get(p,'jobs/'+other.id+'/original/0')).status(),404);
   assert.equal((await post(p,'admin/limit',{limit:1})).code,403);
   assert.equal((await post(a,'admin/limit',{limit:4},false)).code,403);
   assert.equal((await post(a,'admin/limit',{limit:6})).code,422);
   assert.equal((await post(p,'intakes',{spec:{type:'disc'},files:[]})).code,422);
   assert.equal((await get(p,'../settings.json')).status(),404);
   const missing=await a.request.post(base+'api/admin/limit',{data:{limit:3}});
   assert.equal(missing.status(),403);
   await a.click('[data-tab=admin]');
   await a.waitForSelector('#limit');
   await snap(a,'admin');
   try{
     await Promise.all([a.waitForResponse(r=>r.url().endsWith('/admin/limit')),a.selectOption('#limit','3')]);
     assert.equal((await data(p,'status')).quota.parallel,3);
     assert.equal((await data(a,'status')).stations.filter(x=>x.enabled).length,3);
   }finally{
     assert.equal((await post(a,'admin/limit',{limit:sa.quota.parallel})).code,200);
   }
   await p.click('[data-tab=jobs]');
   await p.click('[data-filter=failed]');
   await p.locator('[data-job]').first().click();
   await p.waitForSelector('dialog.details .message.red');
   const txt=await p.innerText('dialog.details');
   assert.match(txt,/超时已停止/);assert.match(txt,/60 分钟/);
   assert.equal(await p.locator('dialog .preview').count(),0);
   assert.equal(await p.locator('dialog [data-action=stop]').count(),0);
   await snap(p,'timeout');
   await p.click('[data-action=close]');
   await p.click('[data-filter=complete]');
   for(const j of success){
     const item=await data(p,'jobs/'+j.id);
     assert(!item.thread);
     assert(item.order.faces.length);
     await p.click('[data-job="'+j.id+'"]');
     await p.waitForFunction(()=>document.querySelector('dialog .preview img')?.naturalWidth>1000);
     assert.equal(await p.locator('dialog .resultfiles a').count(),item.files.length);
     if(j.id===success[0].id){
       if(item.feedback)await p.click('#editFeedback');
       const text='输入轴图面清楚，重点核对台阶。\n隔离验收版 '+String((item.feedback?.version||0)+1);
       const url='jobs/'+j.id+'/feedback';
       await p.fill('#feedbackText',text);
       await Promise.all([p.waitForResponse(r=>r.url().endsWith(url)&&r.status()===200),p.click('#saveFeedback')]);
       await p.waitForSelector('.feedbackCopy');
       assert.equal(await p.locator('.feedbackCopy').textContent(),text);
       assert.equal((await post(a,url,{text:'其他账号代改',version:0})).code,403);
       assert.equal((await post(p,url,{text:'旧版',version:0})).code,409);
       assert.equal((await data(p,'status')).quota.used,st.quota.used);
       await a.reload();await a.click('[data-tab=jobs]');await a.click('[data-filter=feedback]');
       await a.click('[data-job="'+j.id+'"]');
       await a.waitForSelector('.feedbackCopy');
       assert.equal(await a.locator('.feedbackCopy').textContent(),text);
       assert.equal(await a.locator('#feedbackText,#editFeedback').count(),0);
       await snap(a,'feedback-admin');await a.click('[data-action=close]');
       console.log('出图评价实写、重载、管理员查看、不可代写、冲突保护、不扣额通过');
     }
     await snap(p,'delivery-'+item.process);
     for(const [i,f]of item.files.entries()){
       const r=await get(p,'jobs/'+j.id+'/files/'+i);
       assert.equal(r.status(),200);
       const content=await r.body();
       assert.equal(content.length,f.size);
       const disk=fs.readFileSync(path.join(j.path,f.name));
       const sum=b=>createHash('sha256').update(b).digest('hex');
       assert.equal(sum(content),sum(disk));
     }
     console.log('已核对全部预览、原件、工艺输入及交付件',item.process,item.files.length);
     assert.equal((await get(p,'jobs/'+j.id+'/files/999')).status(),404);
     await p.setViewportSize({width:390,height:844});
     assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth+1));
     await p.click('[data-action=close]');
     await p.setViewportSize({width:1440,height:960});
   }
   await p.click('[data-filter=failed]');
   await p.locator('[data-job]').first().click();
   await p.click('[data-action=edit]');
   await p.waitForSelector('#place');
   assert.equal(await p.locator('#confirmed').count(),0);
   assert(await p.isEnabled('#place'));
   await p.click('#place');await p.waitForSelector('#finalCheck');
   assert(await p.isDisabled('#finalPlace'));
   await p.click('#returnEdit');
   const draft=(await data(p,'status')).drafts[0];
   const record=await data(p,'intakes/'+draft.id);
   assert.equal(record.saved[0].confirmed,false);
   await p.reload();
   await p.click('[data-tab=jobs]');
   await p.click('[data-resume="'+draft.id+'"]');
   await p.waitForSelector('#place');await p.click('#place');await p.waitForSelector('#finalCheck');
   assert.equal(await p.locator('input.ack:checked').count(),0);
   await p.click('#returnEdit');
   assert.equal((await post(p,'intakes/'+draft.id+'/discard',{})).code,200);
   await p.click('#logout');await p.waitForSelector('#signin');
   assert.equal((await get(p,'status')).status(),401);
   assert.equal(errors.length,0,errors.join(' / '));
   console.log('通过 角色隔离、输入校验、限额调整、超时提示、复用并自动保存草稿、退出失效');
 }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).slice(0,600));process.exitCode=1;});
