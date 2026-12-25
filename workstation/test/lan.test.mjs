import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, writeFileSync, readFileSync, unlinkSync, rmdirSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { homedir } from 'node:os';
import { resolve, join } from 'node:path';
import { once } from 'node:events';
import { request } from 'node:https';
import { checkServerIdentity } from 'node:tls';
import { Sessions, accountHash } from '../lib/access.mjs';
import { lanConfig, verifyOrigin, tlsServer } from '../lib/lan.mjs';

const config = {enabled:true,address:'10.1.2.3',subnet:'10.1.2.0/24'};
const lan = lanConfig(config), port=8766;
const mockRequest=(secure=true)=>{
  const host=(secure?lan.host:'127.0.0.1')+':'+port;
  return {method:'POST',url:'/api/login',socket:{encrypted:secure,localAddress:secure?lan.host:'127.0.0.1',
    remoteAddress:secure?'10.1.2.55':'127.0.0.1'},headers:{host,origin:(secure?'https://':'http://')+host}};
};

test('默认仅本机，局域网限指定内网网段',()=>{
  assert.equal(lanConfig(undefined),null);
  assert.equal(lanConfig({enabled:false}),null);
  for(const host of ['0.0.0.0','127.0.0.1','::','198.18.0.1','8.8.8.8','10.1.2.255','10.1.2.0'])
    assert.throws(()=>lanConfig({...config,address:host}));
  for(const subnet of ['0.0.0.0/0','10.0.0.0/8','10.1.5.0/24'])assert.throws(()=>lanConfig({...config,subnet}));
  for(const secure of [false,true]){
    const req=mockRequest(secure);
    assert.equal(verifyOrigin(req,port,lan),'/api/login');
    assert.equal(verifyOrigin({...req,method:'GET',headers:{host:req.headers.host}},port,lan),'/api/login');
    assert.throws(()=>verifyOrigin({...req,headers:{host:req.headers.host}},port,lan),{status:403});
    for(const change of [{host:'invalid.test:8766'},{origin:'https://invalid.test'},{origin:'null'}])
      assert.throws(()=>verifyOrigin({...req,headers:{...req.headers,...change}},port,lan),{status:403});
    for(const url of ['//other.test/path','https://other.test/path','/\\other.test/path'])
      assert.throws(()=>verifyOrigin({...req,url},port,lan),{status:400});
    for(const remoteAddress of ['198.18.0.1','10.1.22.1','::1','10.1.2.255','10.1.2.0',secure?'127.0.0.1':'10.1.2.54'])
      assert.throws(()=>verifyOrigin({...req,socket:{...req.socket,remoteAddress},
        headers:{...req.headers,'x-forwarded-for':req.socket.remoteAddress}},port,lan),{status:403});
    assert.throws(()=>verifyOrigin({...req,socket:{...req.socket,localAddress:'0.0.0.0'}},port,lan),{status:403});
  }
  assert.throws(()=>verifyOrigin(mockRequest(),port,null),{status:403});
});

const lanHttpRequest=()=>{
  const req=mockRequest(true);
  req.socket.encrypted=false;
  req.headers.origin='http://'+req.headers.host;
  return req;
};
test('内网 HTTP 需显式指定，网段、主机、协议与来源必须同时匹配',()=>{
  assert.equal(lan.protocol,'https');
  const http=lanConfig({...config,protocol:'http'});
  const req=lanHttpRequest();
  assert.equal(verifyOrigin(req,port,http),'/api/login');
  assert.equal(verifyOrigin(mockRequest(false),port,http),'/api/login');
  assert.throws(()=>verifyOrigin(req,port,lan),{status:403});
  assert.throws(()=>verifyOrigin(mockRequest(true),port,http),{status:403});
  assert.throws(()=>verifyOrigin(req,port,null),{status:403});
  assert.throws(()=>lanConfig({...config,protocol:'any'}));
  for(const v of ['127.0.0.1','10.1.4.55','198.18.0.1','::1']){
    const other=lanHttpRequest();
    other.socket.remoteAddress=v;
    other.headers['x-forwarded-for']=req.socket.remoteAddress;
    assert.throws(()=>verifyOrigin(other,port,http),{status:403});
  }
  for(const h of [{origin:'https://'+req.headers.host},{origin:'http://127.0.0.1:8766'},{host:'example.test:8766'},{origin:undefined}])
    assert.throws(()=>verifyOrigin({...req,headers:{...req.headers,...h}},port,http),{status:403});
});

test('跨网段模式接受各内网段，仍禁止公网、代理伪造地址、回环混用及错误来源',()=>{
  const address='10.77.3.186';
  for(const protocol of ['http','https']){
    const network=lanConfig({enabled:true,address,scope:'private',protocol});
    const host=address+':8766';
    const request=(peer,method='GET')=>({method,url:'/',socket:{localAddress:address,remoteAddress:peer,encrypted:protocol==='https'},
      headers:{host,origin:protocol+'://'+host,'x-forwarded-for':'10.77.3.11'}});
    for(const peer of ['10.77.1.149','10.77.3.55','10.0.0.1','10.255.255.254','172.16.0.1','172.31.255.254',
      '192.168.77.252','192.168.0.1','192.168.255.254','10.88.12.0','172.16.83.255']){
      assert.equal(verifyOrigin(request(peer),port,network),'/');
      assert.equal(verifyOrigin(request(peer,'POST'),port,network),'/');
    }
    for(const peer of ['127.0.0.1','8.8.8.8','198.18.0.1','11.0.0.1','172.15.255.255','172.32.0.1','100.64.0.1','192.169.0.1','169.254.1.1','0.0.0.0','::1','10.invalid'])
      assert.throws(()=>verifyOrigin(request(peer),port,network),{status:403});
    const wrong=request('10.77.1.149','POST');
    wrong.headers.origin='http://other.local';
    assert.throws(()=>verifyOrigin(wrong,port,network),{status:403});
  }
  assert.throws(()=>lanConfig({...config,scope:'private'}));
  assert.throws(()=>lanConfig({enabled:true,address,scope:'all'}));
});
test('本机与局域网各入口登录隔离，令牌与退出生效',async t=>{
  const top=resolve(process.env.DRAWING_TEST_ROOT||'../workstation-data/checks');
  mkdirSync(top,{recursive:true});
  const dir=mkdtempSync(join(top,'isolated-login-'));
  const path=join(dir,'accounts.json');
  const salt='2'.repeat(32);
  const body={name:'test-login',password:'sample-password'};
  writeFileSync(path,JSON.stringify([{id:'e'.repeat(24),name:body.name,role:'user',salt,hash:await accountHash(body.password,salt)}]),{flag:'wx'});
  t.after(()=>{unlinkSync(path);rmdirSync(dir);});
  const sessions=new Sessions(dir);
  let cookie;
  const res={setHeader(k,v){assert.equal(k,'Set-Cookie');cookie=v;}};
  for(const req of [mockRequest(false),mockRequest(true),lanHttpRequest()]){
    const secure=req.socket.encrypted;
    const s=await sessions.login(body,res,req);
    assert.equal(cookie.startsWith('__Host-rp='),secure);
    assert.equal(cookie.includes('; Secure'),secure);
    assert.match(cookie,/HttpOnly; SameSite=Strict; Path=\//);
    const pair=cookie.split(';')[0];
    req.headers.cookie=pair;
    assert.throws(()=>sessions.get(req),{status:403});
    req.headers['x-rp-token']=s.csrf;
    assert.equal(sessions.get(req).user.name,body.name);
    const opposite=mockRequest(!secure);
    opposite.headers.cookie=(secure?'rp=':'__Host-rp=')+pair.split('=')[1];
    opposite.headers['x-rp-token']=s.csrf;
    assert.throws(()=>sessions.get(opposite),{status:401});
    const other=lanHttpRequest();
    other.headers.cookie=pair;
    other.headers['x-rp-token']=s.csrf;
    if(req.socket.localAddress===lan.host)other.socket.remoteAddress='10.1.2.56';
    assert.throws(()=>sessions.get(other),{status:401});
    const local=mockRequest(false);
    local.headers.cookie=pair;
    local.headers['x-rp-token']=s.csrf;
    if(req.socket.localAddress===lan.host)assert.throws(()=>sessions.get(local),{status:401});
    sessions.logout(s,res);
    assert.match(cookie,/Max-Age=0/);
    assert.equal(cookie.includes('; Secure'),secure);
    assert.throws(()=>sessions.get(req),{status:401});
  }
});

// Use a disposable leaf. Never read the production key or bind a LAN interface.
const python=process.env.ROUGH_TEST_PYTHON||'python';
test('独立证书检查与临时本机端口 HTTPS 通信',{timeout:30000},async t=>{
  const top=resolve(process.env.DRAWING_TEST_ROOT||'../workstation-data/checks');
  mkdirSync(top,{recursive:true});
  const fixture=mkdtempSync(join(top,'isolated-tls-'));
  const tls=join(fixture,'tls');
  mkdirSync(tls);
  t.after(()=>{
    for(const name of ['site-key.pem','site-cert.pem']){
      const f=join(tls,name);
      if(existsSync(f))unlinkSync(f);
    }
    rmdirSync(tls);rmdirSync(fixture);
  });
  execFileSync(python,['-B','-Xutf8','-c',[
    'from cryptography import x509',
    'from cryptography.hazmat.primitives import hashes,serialization as s',
    'from cryptography.hazmat.primitives.asymmetric import ec',
    'from datetime import datetime,timezone,timedelta',
    'from ipaddress import ip_address',
    'from pathlib import Path',
    'key=ec.generate_private_key(ec.SECP256R1())',
    'name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"test")])',
    'now=datetime.now(timezone.utc)',
    'cert=x509.CertificateBuilder().issuer_name(name).subject_name(name).serial_number(1).public_key(key.public_key()).not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(minutes=5)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("10.1.2.3"))]),critical=False).sign(key,hashes.SHA256())',
    'Path("site-key.pem").write_bytes(key.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption()))',
    'Path("site-cert.pem").write_bytes(cert.public_bytes(s.Encoding.PEM))'
  ].join('\n')],{cwd:tls,windowsHide:true});
  await assert.rejects(tlsServer(fixture,{host:'10.9.1.1'},()=>{}),/证书/);
  const server=await tlsServer(fixture,lan,(_req,res)=>res.end('TLS OK'));
  t.after(()=>server.close());
  server.listen({host:'127.0.0.1',port:0,exclusive:true});
  await once(server,'listening');
  const result=await new Promise((ok,fail)=>{
    const client=request({hostname:'127.0.0.1',port:server.address().port,agent:false,autoSelectFamily:false,
      ca:readFileSync(join(fixture,'tls','site-cert.pem')),family:4,timeout:4500,
      checkServerIdentity:(_host,cert)=>checkServerIdentity(lan.host,cert)
    },r=>{let data='';r.on('data',d=>{data+=d;});r.on('end',()=>ok(data));});
    client.on('error',fail);client.on('timeout',()=>client.destroy(Error('timeout')));client.end();
  });
  assert.equal(result,'TLS OK');
});
