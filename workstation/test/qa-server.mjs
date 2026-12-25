// Isolated browser tests use real scans and a non-dispatching scheduler.
import {resolve,join} from 'node:path';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {Scheduler} from '../lib/scheduler.mjs';
const home=resolve(process.env.DRAWING_PORTAL_HOME);
assert.equal(home,resolve('..','workstation-data','checks','http-qa'));
const cfg=JSON.parse(readFileSync(join(home,'settings.json'),'utf8'));
assert(!cfg.lan);assert.equal(cfg.port,18767);assert.equal(cfg.outputRoot,join(home,'test-share'));
const now=Date.now.bind(Date),epoch=now();
Date.now=()=>Date.UTC(2026,11,28,1)+now()-epoch;
Scheduler.prototype.begin=function(job){
  this.db.move(job.id,'starting',{state:'failed',reason:'隔离验收完成，未调用真实工位'});
};
await import('../server.mjs');
