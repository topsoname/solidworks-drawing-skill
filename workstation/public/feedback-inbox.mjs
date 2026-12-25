import {api,esc,$,$$,toast} from './app.mjs';
import {icon} from './art.mjs';
import {types} from './spec.mjs';
import {feedbackTime} from './feedback.mjs';

export class FeedbackInbox{
  constructor(monitor){
    this.monitor=monitor;
    this.page=0;this.filter='all';this.seq=0;
    this.last=null;this.listKey=null;
  }
  counts(summary){
    if(!summary)return;
    const badge=$('#feedbackBadge');
    if(badge){
      badge.hidden=!summary.unread;
      badge.textContent=summary.unread>99?'99+':String(summary.unread);
      badge.setAttribute('aria-label',summary.unread+' 条未读评价');
    }
    document.title=(summary.unread?'('+summary.unread+' 条未读评价) ':'')+'工艺出图工作站';
    if(this.last&&summary.changes>this.last.changes&&summary.unread)toast('收到新的出图评价，可在“用户评价”查看');
    this.last=summary;
    const key=summary.changes+'-'+summary.unread;
    if($('#feedbackInbox')&&key!==this.listKey){
      if(this.listKey&&this.listKey.split('-')[0]!==String(summary.changes))this.page=0;
      this.load(key);
    }
  }
  show(){
    this.listKey=null;this.page=0;
    $('#view').innerHTML='<div class="title"><h1>用户评价</h1></div>'+
      '<section class="card" id="feedbackInbox"><div class="inboxTop"><div>'+
      '<button class="flat" data-mail="all">全部评价</button><button class="flat" data-mail="unread">未读</button></div>'+
      '<small id="inboxCount" role="status"></small></div>'+
      '<div id="inboxList"></div><div id="inboxPages"></div></section>';
    $$('[data-mail]').forEach(b=>b.onclick=()=>{this.filter=b.dataset.mail;this.page=0;this.load();});
    this.load();
  }
  async load(key){
    const seq=++this.seq,host=$('#feedbackInbox');
    if(!host)return;
    this.listKey=key||'pending';
    $$('[data-mail]',host).forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mail===this.filter)));
    const list=$('#inboxList',host),nav=$('#inboxPages',host);
    try{
      const data=await api('admin/feedback/'+this.filter+'/'+this.page);
      if(seq!==this.seq||!host.isConnected)return;
      this.page=data.page;
      this.listKey=data.changes+'-'+data.unread;
      $('#inboxCount',host).textContent='共 '+data.total+' 条，'+data.unread+' 条未读';
      list.innerHTML=data.items.length?data.items.map(f=>
        '<button class="inboxItem'+(f.unread?' unread':'')+'" data-review-id="'+esc(f.id)+'">'+
        '<span class="mailIcon">'+icon('doc',19)+'</span><span class="mailBody"><span class="mailTitle">'+
        '<b>'+esc(f.name||f.number||f.outputId)+'</b><span>'+esc(f.outputId||f.number||'')+'</span>'+
        (f.unread?'<em>未读</em>':'')+(f.imageCount?'<small>'+f.imageCount+' 张图片</small>':'')+'</span>'+
        '<span class="mailExcerpt">'+esc(f.excerpt||'图片评价')+'</span>'+
        '<small>'+esc(f.author)+' · '+esc(types[f.process]||'工程图')+' · '+feedbackTime(f.at)+(f.version>1?' · 已修改':'')+'</small></span>'+
        icon('right',16)+'</button>').join(''):
        '<div class="empty">'+icon('doc',38)+'<h3>'+(this.filter==='unread'?'暂无未读评价':'暂无用户评价')+'</h3></div>';
      $$('[data-review-id]',host).forEach(b=>b.onclick=async()=>{
        b.disabled=true;
        try{
          const j=await this.monitor.open(b.dataset.reviewId,true);
          if(!j?.feedback||this.monitor.current!==j||!this.monitor.dialog?.open)return;
          const result=await api('admin/feedback/read',{id:j.id,version:j.feedback.version});
          this.counts(result);
          await this.monitor.view.refresh();
        }catch(err){toast(err.message);this.listKey=null;}
        finally{b.disabled=false;}
      });
      nav.innerHTML=data.pages>1?'<button id="inboxBack" '+(data.page===0?'disabled':'')+'>上一页</button>'+
        '<span>'+(data.page+1)+' / '+data.pages+'</span><button id="inboxNext" '+(data.page+1>=data.pages?'disabled':'')+'>下一页</button>':'';
      if(data.pages>1){
        $('#inboxBack',nav).onclick=()=>{this.page--;this.load();};
        $('#inboxNext',nav).onclick=()=>{this.page++;this.load();};
      }
    }catch(err){
      if(seq!==this.seq||!host.isConnected)return;
      this.listKey=null;
      list.innerHTML='<p class="error inboxError">'+esc(err.message)+'</p>';
      nav.innerHTML='';
    }
  }
}
