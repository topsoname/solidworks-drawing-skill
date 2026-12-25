import { createServer } from 'node:https';
import { X509Certificate, createPrivateKey } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { isIPv4 } from 'node:net';
import { check } from './access.mjs';

const local = '127.0.0.1';
const privateIPv4 = host => typeof host === 'string' && isIPv4(host) &&
  /^(?:10\.|172\.(?:1[6-9]|2\d|3[01])\.|192\.168\.)/.test(host);

export function lanConfig(lan) {
  if (lan == null || lan.enabled === false) return null;
  const host = lan.address;
  check(lan.enabled === true && privateIPv4(host) && !/\.(?:0|255)$/.test(host), '局域网必须指定有效的内网 IPv4 地址');
  const prefix = host.slice(0, host.lastIndexOf('.') + 1);
  // Omitted scope preserves earlier installations. Broader access must be explicit.
  const anyPrivate = lan.scope === 'private';
  check(anyPrivate ? lan.subnet===undefined : lan.scope===undefined && lan.subnet===prefix+'0/24',
    '局域网来源配置无效');
  // Plain HTTP is an explicit per-site setting. Never downgrade a failed TLS listener.
  const protocol=lan.protocol===undefined?'https':lan.protocol;
  check(protocol==='http'||protocol==='https','局域网协议配置无效');
  return { host, prefix, protocol, anyPrivate };
}

// Ignore proxy headers. These two listeners serve the workstation directly.
export function verifyOrigin(req, port, lan) {
  const secure = req.socket.encrypted === true;
  const host = req.socket.localAddress,peer = req.socket.remoteAddress;
  const loopback = host === local;
  const allowed = loopback ? !secure && peer===local :
    lan && host===lan.host && secure===(lan.protocol==='https') &&
    privateIPv4(peer) && (lan.anyPrivate || (peer.startsWith(lan.prefix) && !/\.(?:0|255)$/.test(peer)));
  check(allowed,'此地址无权访问工作站',403);
  const expected = host + ':' + port;
  const origin = (secure ? 'https://' : 'http://') + expected;
  check(req.headers.host === expected, '请使用工作站地址', 403);
  if (req.method !== 'GET' || req.headers.origin !== undefined)
    check(req.headers.origin === origin, '请从当前工作站页面操作', 403);
  check(/^\/(?![\/\\])/.test(req.url), '请求地址无效', 400);
  const url = new URL(req.url, origin);
  check(url.origin === origin, '请求地址无效', 400);
  return url.pathname;
}

export async function tlsServer(home, lan, handler) {
  const [cert, key] = await Promise.all(['site-cert.pem','site-key.pem'].map(name=>readFile(join(home,'tls',name))));
  try {
    const site = new X509Certificate(cert);
    const now = Date.now();
    check(!site.ca && site.checkIP(lan.host) && site.checkPrivateKey(createPrivateKey(key)) &&
          site.validFromDate.getTime() <= now && site.validToDate.getTime() > now, '局域网证书无效或已过期');
    const server = createServer({key,cert,minVersion:'TLSv1.2',handshakeTimeout:10000},handler);
    server.requestTimeout = 300000;
    server.headersTimeout = 20000;
    return server;
  } finally {
    key.fill(0);
  }
}
