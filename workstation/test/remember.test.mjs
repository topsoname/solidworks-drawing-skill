import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync,mkdtempSync,writeFileSync,readFileSync,existsSync,unlinkSync,rmdirSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {randomBytes} from 'node:crypto';
import {Sessions,accountHash} from '../lib/access.mjs';

const top=resolve(process.env.DRAWING_TEST_ROOT||'../workstation-data/checks');
mkdirSync(top,{recursive:true});
const password=randomBytes(18).toString('hex'),salt=randomBytes(16).toString('hex');
const user={id:'b'.repeat(24),role:'user',name:'测试用户',salt,hash:await accountHash(password,salt)};
function context(t) {
  const dir=mkdtempSync(join(top,'remember-login-')),accounts=join(dir,'accounts.json'),db=join(dir,'remembered.sqlite');
  const save=u=>writeFileSync(accounts,JSON.stringify([u]));
  save(user);
  let s=new Sessions(dir);
  t.after(()=>{s.close();for(const f of [accounts,db])if(existsSync(f))unlinkSync(f);rmdirSync(dir);});
  const req={method:'GET',headers:{},socket:{localAddress:'10.1.2.3',remoteAddress:'10.2.1.5',encrypted:false}};
  let cookie;
  const res={setHeader(k,v){assert.equal(k,'Set-Cookie');cookie=v;}};
  const login=async remember=>{
    const session=await s.login({name:user.name,password,remember},res,req);
    req.headers.cookie=cookie.split(';')[0];
    return session;
  };
  return {save,req,res,db,login,get s(){return s;},get cookie(){return cookie;},
    restart(){s.close();s=new Sessions(dir);}};
}
test('不勾选时只保留当前会话，不落盘，错误选项不能开启长期登录',async t=>{
  const c=context(t);
  await assert.rejects(c.login('false'),{status:422});
  await c.login(undefined);
  assert.doesNotMatch(c.cookie,/Max-Age|Expires/);
  assert.equal(c.s.get(c.req).user.name,user.name);
  assert.equal(existsSync(c.db),false);
  c.restart();assert.throws(()=>c.s.get(c.req),{status:401});
});
test('保持登录跨重启，保留来源与请求校验，退出后旧凭证不能复用',async t=>{
  const c=context(t);
  const s=await c.login(true);
  assert.match(c.cookie,/HttpOnly; SameSite=Strict; Path=\/; Max-Age=2592000/);
  const bytes=readFileSync(c.db);
  for(const item of [c.req.headers.cookie.split('=')[1],password,s.csrf,user.hash])assert.equal(bytes.includes(item),false);
  c.restart();
  assert.equal(c.s.get(c.req).user.name,user.name);
  assert.throws(()=>c.s.get({...c.req,socket:{...c.req.socket,remoteAddress:'10.2.1.6'}}),{status:401});
  c.req.method='POST';
  assert.throws(()=>c.s.get(c.req),{status:403});
  c.req.headers['x-rp-token']=s.csrf;
  c.s.logout(c.s.get(c.req),c.res);
  assert.match(c.cookie,/Max-Age=0/);
  c.restart();assert.throws(()=>c.s.get(c.req),{status:401});
});
test('勾选后重新登录时取消勾选会撤销旧凭证',async t=>{
  const c=context(t);
  await c.login(true);
  const old=c.req.headers.cookie;
  await c.login(false);
  assert.doesNotMatch(c.cookie,/Max-Age/);
  assert.equal(c.s.get(c.req).user.role,'user');
  c.req.headers.cookie=old;
  assert.throws(()=>c.s.get(c.req),{status:401});
  c.restart();assert.throws(()=>c.s.get(c.req),{status:401});
});
test('长期登录有固定截止时间，访问不会自动续期',async t=>{
  const c=context(t),s=await c.login(true);
  const now=Date.now;
  try{
    Date.now=()=>s.end-1;
    assert.equal(c.s.get(c.req).end,s.end);
    Date.now=()=>s.end;
    assert.throws(()=>c.s.get(c.req),{status:401});
  }finally{Date.now=now;}
  c.restart();assert.throws(()=>c.s.get(c.req),{status:401});
});
test('改密或权限变动后原登录立即失效，其他设备单独退出',async t=>{
  const c=context(t);
  await c.login(true);
  const old=c.req.headers.cookie;
  delete c.req.headers.cookie;
  c.req.socket.encrypted=true;
  const s=await c.login(true);
  assert.match(c.cookie,/^__Host-rp=.*; Secure$/);
  c.s.logout(s,c.res);
  c.req.socket.encrypted=false;c.req.headers.cookie=old;
  assert.equal(c.s.get(c.req).user.name,user.name);
  c.save({...user,role:'admin'});
  assert.throws(()=>c.s.get(c.req),{status:401});
  await c.login(true);
  c.save({...user,role:'admin',hash:'a'.repeat(128)});
  c.restart();assert.throws(()=>c.s.get(c.req),{status:401});
});
