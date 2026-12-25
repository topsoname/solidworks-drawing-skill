import { createHash, randomBytes, timingSafeEqual, scrypt } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { promisify } from 'node:util';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const derive = promisify(scrypt);
const token = () => randomBytes(32).toString('hex');
const options = { N:65536, r:8, p:1, maxmem:128*1024*1024 };
const ttl = 12*60*60*1000;
const rememberedTtl = 30*24*60*60*1000;
const digest = value => createHash('sha256').update(value).digest('hex');
const accountVersion = u => digest(JSON.stringify([u.id,u.name,u.role,u.salt,u.hash]));
function readId(req) {
  const pattern=req?.socket?.encrypted===true
    ? /(?:^|;\s*)__Host-rp=([a-f0-9]{64})(?:;|$)/
    : /(?:^|;\s*)rp=([a-f0-9]{64})(?:;|$)/;
  return pattern.exec(req?.headers?.cookie||'')?.[1];
}
const cookie = (secure, value, age) => (secure ? '__Host-rp=' : 'rp=') + value +
  '; HttpOnly; SameSite=Strict; Path=/'+(age==null?'':'; Max-Age='+age)+(secure ? '; Secure' : '');
export const accountHash = async (password, salt) =>
  (await derive(password, Buffer.from(salt,'hex'), 64, options)).toString('hex');
export const publicUser = ({id,name,role}) => ({id,name,role});
export class Problem extends Error {
  constructor(status, message, fields = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}
export function check(ok,message,status=422,fields) {
  if (!ok) throw new Problem(status,message,fields);
}
export class Sessions {
  #users;
  #table = new Map();
  #attempts = new Map();
  #hashing = 0;
  #fallback = { salt:randomBytes(16).toString('hex'), hash:randomBytes(64).toString('hex') };
  #accounts;
  #modified;
  #path;
  #db;
  constructor(home) {
    this.#accounts=join(home,'accounts.json');
    this.#path=join(home,'remembered.sqlite');
    this.#refresh();
    if(existsSync(this.#path)) this.#saved().prepare('DELETE FROM remembered WHERE expires<=?').run(Date.now());
  }
  #refresh() {
    const stat=statSync(this.#accounts,{bigint:true});
    const modified=[stat.ino,stat.mtimeNs,stat.ctimeNs,stat.size].join('/');
    if(this.#modified===modified) return;
    const users=JSON.parse(readFileSync(this.#accounts,'utf8').replace(/^\uFEFF/,''));
    if (!Array.isArray(users) || users.some(u =>
      !['user','admin'].includes(u.role) || !/^[a-f0-9]{24}$/.test(u.id)
      || !u.name || !/^[0-9a-f]{32}$/.test(u.salt) || !/^[0-9a-f]{128}$/.test(u.hash))) {
      throw Error('请检查本机账户配置');
    }
    this.#users=users;
    this.#modified=modified;
  }
  #saved() {
    if(!this.#db) {
      const db=new DatabaseSync(this.#path);
      try {
        db.exec('CREATE TABLE IF NOT EXISTS remembered('+
          'key TEXT PRIMARY KEY, uid TEXT NOT NULL, version TEXT NOT NULL,'+
          'expires INTEGER NOT NULL, tls INTEGER NOT NULL, iface TEXT NOT NULL, peer TEXT NOT NULL) STRICT');
      } catch(e) {db.close();throw e;}
      this.#db=db;
    }
    return this.#db;
  }
  #forget(key) {
    this.#table.delete(key);
    this.#db?.prepare('DELETE FROM remembered WHERE key=?').run(key);
  }
  close() {
    this.#db?.close();
    this.#db=undefined;
    this.#table.clear();
  }
  async login(body, res, req) {
    const now = Date.now();
    const peer=req?.socket?.remoteAddress||'127.0.0.1',secure=req?.socket?.encrypted===true;
    const attempts=(this.#attempts.get(peer)||[]).filter(at=>now-at<60000);
    check(attempts.length<8,'登录尝试过多，一分钟后再试',429);
    check(this.#hashing<4,'登录请求繁忙，请稍后重试',429);
    check(typeof body.name==='string' && body.name.length<=60 && typeof body.password==='string' &&
          body.password.length<=256,'请填写用户名和密码');
    check(body.remember===undefined || typeof body.remember==='boolean','请重新选择是否保持登录');
    this.#refresh();
    this.#attempts.set(peer,[...attempts,now]);
    const user = this.#users.find(u=>u.name===body.name.trim());
    const {salt,hash} = user || this.#fallback;
    let actual;
    this.#hashing++;
    try{actual=await accountHash(body.password,salt);}finally{this.#hashing--;}
    check(timingSafeEqual(Buffer.from(actual,'hex'),Buffer.from(hash,'hex')) && user,'用户名或密码不正确',401);
    this.#refresh();
    check(this.#users.some(u=>accountVersion(u)===accountVersion(user)),'账号已更新，请重新登录',401);
    this.#attempts.delete(peer);
    for(const [k,v] of this.#table) if(v.expires<=now) this.#table.delete(k);
    const remember=body.remember===true;
    const id=token(),key=digest(id),previous=readId(req);
    const record={uid:user.id,version:accountVersion(user),expires:now+(remember?rememberedTtl:ttl),
      tls:Number(secure),iface:req?.socket?.localAddress||'127.0.0.1',peer};
    if(remember) {
      const db=this.#saved();
      db.prepare('DELETE FROM remembered WHERE expires<=?').run(now);
      db.prepare('INSERT INTO remembered(key,uid,version,expires,tls,iface,peer) VALUES(?,?,?,?,?,?,?)')
        .run(key,record.uid,record.version,record.expires,record.tls,record.iface,record.peer);
    } else this.#table.set(key,record);
    if(previous) this.#forget(digest(previous));
    res.setHeader('Set-Cookie',cookie(secure,id,remember?rememberedTtl/1000:null));
    return this.#session(id,record,user);
  }
  #session(id,record,user) {
    // Keep only a digest on disk. A page still open after a restart can use its CSRF header.
    return {key:digest(id),user:publicUser(user),csrf:digest('rp-csrf\0'+id),
      end:record.expires,secure:!!record.tls,interface:record.iface,peer:record.peer};
  }
  get(req) {
    const secure=req.socket?.encrypted===true;
    const id=readId(req);
    check(id,'请重新登录',401);
    const key=digest(id);
    const record=this.#table.get(key)||this.#db?.prepare('SELECT * FROM remembered WHERE key=?').get(key);
    check(record && record.tls===Number(secure) &&
      record.iface===(req.socket?.localAddress||'127.0.0.1') &&
      record.peer===(req.socket?.remoteAddress||'127.0.0.1'),'请重新登录',401);
    this.#refresh();
    const user=this.#users.find(u=>u.id===record.uid);
    if(!user || record.expires<=Date.now() || record.version!==accountVersion(user)) {
      this.#forget(key);
      throw new Problem(401,'请重新登录');
    }
    const s=this.#session(id,record,user);
    if(req.method!=='GET') check(req.headers['x-rp-token']===s.csrf,'页面已失效，请刷新后再试',403);
    return s;
  }
  logout(session,res) {
    this.#forget(session.key);
    res.setHeader('Set-Cookie',cookie(session.secure,'',0));
  }
}
