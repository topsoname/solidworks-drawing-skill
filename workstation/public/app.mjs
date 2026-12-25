import {part,icon} from './art.mjs';
export const app=document.querySelector('#app');
export const $=(q,p=document)=>p.querySelector(q);
export const $$=(q,p=document)=>[...p.querySelectorAll(q)];
export const esc=s=>String(s??'').replace(/[&<>"']/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[t]));
export const brand='<div class="brand"><img width="34" height="34" src="/logo.svg" alt="">工艺出图工作站</div>';
export let session=null;
export async function api(url,data,method){
  const multipart=data instanceof FormData;
  const headers={'X-RP-Token':session?.csrf||''};
  if(!multipart)headers['Content-Type']='application/json';
  const r=await fetch('/api/'+url,{method:method||(data===undefined?'GET':'POST'),headers,
    body:data===undefined?undefined:multipart?data:JSON.stringify(data)});
  const v=await r.json();
  if(!r.ok){if(r.status===401&&session){session=null;login();}throw Object.assign(Error(v.error),{fields:v.fields,status:r.status});}
  return v;
}
let timer;
export function toast(text){const n=$('#toast');n.textContent=text;n.classList.add('on');clearTimeout(timer);timer=setTimeout(()=>n.classList.remove('on'),4500);}
export async function logout(){await api('logout',{});session=null;location.reload();}
async function show(s){
  session=s;
  const home=await import('./desk.mjs');
  await home.start();
}
function login(){
  $$('dialog[open]').forEach(d=>d.close());
  document.title='工艺出图工作站';
  app.innerHTML='<div class="auth"><section class="intro">'+brand+'<div class="artboard"><div class="target"></div>'+part('disc',true)+'<span class="guide a">ΦD</span><span class="guide b">A — A</span><span class="guide c">Φd</span></div><div class="introcopy"><h1>工艺出图</h1><p>选取零件，核对加工面，确认出图要求。</p></div><small>工艺制图 &nbsp; / &nbsp; MANUFACTURING DRAWINGS</small></section><main class="login"><form id="authform" method="post" autocomplete="on"><h2>登录工作站</h2><p>使用分配给你的账号登录</p><label for="username">用户名</label><div class="lineinput">'+icon('user',19)+'<input type="text" id="username" name="username" required maxlength="48" autocomplete="username" placeholder="请输入用户名"></div><label for="password">密码</label><div class="lineinput">'+icon('lock',19)+'<input id="password" name="password" required type="password" maxlength="256" autocomplete="current-password" placeholder="请输入密码"><button id="see" class="flat" aria-label="显示密码" type="button">'+icon('eye',19)+'</button></div>'+
    '<div class="remember-row"><label for="remember"><input id="remember" name="remember" type="checkbox" aria-describedby="remember-hint">保持登录 30 天</label><small id="remember-hint">共用电脑请勿勾选</small></div>'+
    '<div id="autherr" class="error" role="alert"></div><button class="primary wide" id="signin">登录'+icon('right')+'</button><div class="local"><i></i>'+(location.hostname==='127.0.0.1'?'本机访问':'局域网访问')+'</div></form></main></div>';
  $('#see').onclick=()=>{const p=$('#password');p.type=p.type==='password'?'text':'password';$('#see').ariaLabel=p.type==='text'?'隐藏密码':'显示密码';};
  $('#authform').onsubmit=async e=>{
    e.preventDefault();const b=$('#signin');b.disabled=true;$('#autherr').textContent='';
    try{await show(await api('login',{name:$('#username').value.trim(),password:$('#password').value,remember:$('#remember').checked}));}
    catch(err){if($('#autherr'))$('#autherr').textContent=err.message;else toast(err.message);b.disabled=false;}
  };
}
api('me').then(show).catch(err=>{if(err.status===401)login();else{login();$('#autherr').textContent=err.message;}});
