import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { lanConfig, tlsServer, verifyOrigin } from './lib/lan.mjs';
import { join, resolve, dirname, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Sessions, Problem, check } from './lib/access.mjs';
import { Store } from './lib/store.mjs';
import { Portal } from './lib/portal.mjs';

export const root=dirname(fileURLToPath(import.meta.url));
const home=resolve(process.env.DRAWING_PORTAL_HOME||join(root,'..','workstation-data'));
const cfg=JSON.parse((await readFile(join(home,'settings.json'),'utf8')).replace(/^\uFEFF/,''));
const lan=lanConfig(cfg.lan);
const store=new Store(home,cfg.parallel);
const sessions=new Sessions(home);
const port=cfg.port;
const origin='http://127.0.0.1:'+port;
const mime={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.mjs':'text/javascript; charset=utf-8','.svg':'image/svg+xml'};
const portal=new Portal(store,cfg,home);
let ready=false;
async function json(req,limit=1024*1024) {
  check(req.headers['content-type']?.split(';')[0]==='application/json','请使用网页表单',415);
  const a=[];let n=0;
  for await(const buf of req){n+=buf.length;check(n<=limit,'表单超出大小限制',413);a.push(buf);}
  try{
    const body=JSON.parse(Buffer.concat(a).toString('utf8'));
    if(!body||Array.isArray(body)||typeof body!=='object')throw new Error();
    return body;
  }catch{throw new Problem(400,'表单格式错误');}
}
async function handle(req,res){
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; connect-src 'self'");
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('Cross-Origin-Resource-Policy','same-origin');
  function send(o,status=200){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8'});res.end(JSON.stringify(o));}
  try{
    const path=verifyOrigin(req,port,lan);
    const method=req.method;
    if(!path.startsWith('/api/')){
      const file=path==='/'?'index.html':path.slice(1);
      check(method==='GET'&&/^[a-z0-9\-]+\.(?:css|html|mjs|svg)$/.test(file),'页面不存在',404);
      const body=await readFile(join(root,'public',file));
      res.writeHead(200,{'Content-Type':mime[extname(file)]});res.end(body);return;
    }
    if(path==='/api/health'&&method==='GET')return send({site:'rough-drawing',ready});
    const login=path==='/api/login'&&method==='POST';
    const s=login?await sessions.login(await json(req,2048),res,req):sessions.get(req);
    const u=s.user;
    if(login||(method==='GET'&&path==='/api/me'))return send({user:u,csrf:s.csrf,ready,quota:portal.quota(u),fixtureTechnical:store.fixtureTechnical(u.id)});
    if(path==='/api/logout'&&method==='POST'){sessions.logout(s,res);return send({ok:true});}
    return await portal.route({req,res,path,method,u,json,send});
  }catch(e){
    if(res.headersSent){res.destroy();return;}
    if(!(e instanceof Problem)&&e.code!=='ENOENT')console.error(new Date().toISOString(),e);
    send({error:e instanceof Problem?e.message:e.code==='ENOENT'?'文件未找到':'本次操作未完成，请稍后重试',fields:e.fields||{}},e.status||(e.code==='ENOENT'?404:500));
  }
}
const server=createServer(handle);
server.requestTimeout=300000;
let network=null;
function listen(listener,host){
  return new Promise((ok,fail)=>{
    listener.once('error',fail);
    listener.listen({port,host,exclusive:true},()=>{listener.off('error',fail);ok();});
  });
}
try{
  await listen(server,'127.0.0.1');
  if(lan){
    try{
      network=lan.protocol==='http'?createServer(handle):await tlsServer(home,lan,handle);
      network.requestTimeout=300000;
      network.headersTimeout=20000;
      await listen(network,lan.host);
    }catch(e){
      network?.close();network=null;
      console.error('局域网未启用，仅提供本机服务',e.message);
    }
  }
  await portal.init();ready=true;
  console.log('工艺出图工作站 '+origin+(network?' · '+lan.protocol+'://'+lan.host+':'+port:''));
}catch(e){
  console.error('工位初始化失败',e);
  server.close();network?.close();sessions.close();store.close();process.exitCode=1;
}
async function close(){
  if(!ready)return;
  ready=false;portal.ready=false;
  server.close();network?.close();
  await Promise.allSettled([...portal.scheduler.tasks.values()].map(t=>t.promise));
  await Promise.allSettled([...portal.checks]);
  sessions.close();store.close();
}
process.once('SIGINT',close);
process.once('SIGTERM',close);
