import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync,mkdtempSync,realpathSync,rmSync} from 'node:fs';
import {resolve,join,dirname,basename} from 'node:path';
import {Store} from '../lib/store.mjs';

const owner={id:'designer',name:'甲',role:'user'};
const admin={id:'admin',name:'管理员',role:'admin'};
const colleague={id:'second',name:'乙',role:'user'};
const at=Date.UTC(2026,11,24,1);
const status=code=>err=>err.status===code;
function fixture(t){
  const root=resolve(process.env.DRAWING_TEST_ROOT||'../workstation-data/checks');
  mkdirSync(root,{recursive:true});
  const top=realpathSync(root);
  const home=mkdtempSync(join(top,'feedback-'));
  const stores=[];
  const connect=()=>{
    const store=new Store(home);
    stores.push(store);
    return store;
  };
  t.after(()=>{
    while(stores.length)stores.pop().close();
    assert.equal(realpathSync(dirname(home)),top);
    assert.match(basename(home),/^feedback-[a-zA-Z0-9_-]+$/);
    assert.equal(realpathSync(home),home);
    rmSync(home,{recursive:true,force:true});
  });
  const db=connect();
  const [complete,active,failed]=['W11','W22','W33'].map(outputId=>{
    const spec={type:'shaft',stock:'',surfaces:['outer','end'],allowance:'2',blankMode:'default'};
    const parts=[{outputId,request:spec,spec:{type:'shaft',material:'DEMO-10'}}];
    const pairs=[{part:0,drawing:1,title:outputId,spec}];
    const files=['SLDPRT','SLDDRW'].map(ext=>({name:outputId+'.'+ext,size:120}));
    const d=db.newIntake(owner.id,{submitter:owner.name,spec,files,pairs,parts},at);
    db.saveIntake(d.id,{state:'ready'});
    const [job]=db.admit(d.id,owner.id,[{confirmed:true,reviewed:true,blankConfirmed:true}],at);
    return job;
  });
  assert.equal(new Set([complete.intake,active.intake,failed.intake]).size,3);
  db.move(complete.id,'starting',{state:'complete',output:{path:home,files:[1,2,3,4]}},at+200);
  db.move(failed.id,'starting',{state:'failed'},at+300);
  return {db,connect,reopen:()=>{stores.pop().close();return connect();},id:complete.id,active:active.id,failed:failed.id};
}

test('出图评价随任务持久保存，复开可见，保持额度、进度和交付文件不变',t=>{
  const {db,id,reopen}=fixture(t);
  const before=db.job(id),events=db.history(id),quota=db.quota(owner.id,at);
  assert.equal(db.feedback(id),null);
  const first=db.writeFeedback(id,owner,{text:'  外圆标注清晰\r\n有一处 R3 想合并。  ',version:0});
  assert.equal(first.text,'外圆标注清晰\n有一处 R3 想合并。');
  assert.equal(first.author,owner.name);
  assert.equal(first.version,1);
  assert(Number.isSafeInteger(first.at));
  const again=reopen();
  assert.deepEqual(again.feedback(id),first);
  const second=again.writeFeedback(id,owner,{text:'复核完成，可以直接使用',version:1});
  assert.equal(second.version,2);
  assert.equal(second.text,'复核完成，可以直接使用');
  assert.deepEqual(again.writeFeedback(id,owner,{text:second.text,version:2}),second);
  assert.deepEqual(again.job(id),before);
  assert.deepEqual(again.history(id),events);
  assert.deepEqual(again.quota(owner.id,at),quota);
});

test('只有已交付图纸的提交人可以写评价，管理员不能代填',t=>{
  const {db,id,active,failed}=fixture(t),body={text:'可用',version:0};
  assert.throws(()=>db.writeFeedback(id,admin,body),status(403));
  assert.throws(()=>db.writeFeedback(id,colleague,body),status(404));
  assert.throws(()=>db.writeFeedback('不存在',owner,body),status(404));
  assert.throws(()=>db.writeFeedback(active,owner,body),status(409));
  assert.throws(()=>db.writeFeedback(failed,owner,body),status(409));
  for(const given of [null,{}, {...body,version:'0'},{...body,version:-1},{...body,author:'乙'},
     {...body,text:' \t\n '},{...body,text:'无效\0内容'},{...body,text:'字'.repeat(2001)},{...body,text:{}}]){
    assert.throws(()=>db.writeFeedback(id,owner,given),status(422));
  }
  assert.equal(db.feedback(id),null);
  assert.equal(db.writeFeedback(id,owner,{...body,text:'字'.repeat(2000)}).text.length,2000);
  assert.equal(db.feedback(active),null);
  assert.equal(db.feedback(failed),null);
});

test('并发评价沿用服务端版本，拒绝覆盖已保存的新意见',t=>{
  const {db,id,connect}=fixture(t);
  const other=connect();
  const first=db.writeFeedback(id,owner,{text:'初次核对',version:0});
  assert.throws(()=>other.writeFeedback(id,owner,{text:'重复提交',version:0}),status(409));
  assert.deepEqual(other.feedback(id),first);
  const fresh=other.writeFeedback(id,owner,{text:'<图号> 改用 A4 & 核对直径',version:1});
  assert.throws(()=>db.writeFeedback(id,owner,{text:'旧页面的内容',version:1}),status(409));
  assert.deepEqual(db.feedback(id),fresh);
});

const photo={mime:'image/png',data:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=','base64')};
test('图片随评价入箱，管理员各自已读，后续修改重新提醒且不误读新版本',t=>{
  const {db,id,reopen}=fixture(t);
  const first=db.writeFeedback(id,owner,{text:'',version:0},[photo]);
  const key=first.images[0].id;
  assert.equal(db.feedbackInbox(admin,true,0).items[0].imageCount,1);
  assert.equal(db.feedbackCounts(admin).unread,1);
  assert.deepEqual(Buffer.from(db.feedbackImage(id,key,admin).data),photo.data);
  assert.throws(()=>db.feedbackImage(id,key,colleague),status(404));
  assert.throws(()=>db.feedbackInbox(owner,true,0),status(403));
  assert.throws(()=>db.markFeedbackRead(owner,id,1),status(403));
  assert.equal(db.markFeedbackRead(admin,id,1).unread,0);
  const fresh=reopen();
  assert.equal(fresh.feedbackCounts(admin).unread,0);
  assert.equal(fresh.feedbackCounts({...admin,id:'other'}).unread,1);
  assert.deepEqual(fresh.feedback(id),first);
  const second=fresh.writeFeedback(id,owner,{text:'见截图',version:1});
  assert.deepEqual(second.images,first.images);
  assert.throws(()=>fresh.markFeedbackRead(admin,id,1),status(409));
  assert.equal(fresh.feedbackCounts(admin).unread,1);
  fresh.writeFeedback(id,owner,{text:'重新核对',version:2,keep:[]});
  assert.throws(()=>fresh.feedbackImage(id,key,admin),status(404));
  const inbox=fresh.feedbackInbox(admin,true,0);
  assert.equal(inbox.items.length,1);
  assert.equal(inbox.items[0].version,3);
  assert.equal(inbox.items[0].imageCount,0);
  assert.equal(fresh.markFeedbackRead(admin,id,3).unread,0);
  assert.equal(fresh.feedbackInbox(admin,true,0).items.length,0);
});

test('图片重复、超量或引用失效时评价整体不变',t=>{
  const {db,id}=fixture(t);
  const first=db.writeFeedback(id,owner,{text:'原内容',version:0},[photo]);
  const body={text:'新内容',version:1};
  assert.throws(()=>db.writeFeedback(id,owner,body,[photo]),status(422));
  assert.throws(()=>db.writeFeedback(id,owner,body,Array(6).fill(photo)),status(413));
  assert.throws(()=>db.writeFeedback(id,owner,{...body,keep:['other']}),status(409));
  assert.deepEqual(db.feedback(id),first);
});
