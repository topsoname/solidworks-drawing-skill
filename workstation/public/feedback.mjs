import {api,esc,$,$$} from './app.mjs';
import {icon} from './art.mjs';
import {imageLimit,perImage,totalBytes,acceptedTypes,maxPixels,imageHint} from './feedback-limits.mjs';

export const feedbackTime=t=>new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(t));
const photoPath=(job,id)=>'/api/jobs/'+job+'/feedbackimage/'+id;
function viewPictures(items,index){
  const viewer=document.createElement('dialog');
  viewer.className='feedbackViewer';
  viewer.setAttribute('aria-label','评价图片预览');
  viewer.innerHTML='<div class="fbViewBar"><strong>评价图片</strong><span></span><div>'+
    '<button data-zoom>原始大小</button><button data-prev aria-label="上一张" title="上一张">'+icon('right',16)+'</button>'+
    '<button data-next aria-label="下一张" title="下一张">'+icon('right',16)+'</button>'+
    '<button data-exit aria-label="关闭图片">'+icon('x',18)+'</button></div></div>'+
    '<div class="fbCanvas"><img alt="评价截图"><p role="alert" hidden>图片未能加载，请关闭图片后重新查看最新评价。</p></div>';
  const viewport=$('.fbCanvas',viewer),img=$('img',viewer),zoom=$('[data-zoom]',viewer);
  function size(native){
    viewport.classList.toggle('actual',native);
    zoom.textContent=native?'适应窗口':'原始大小';
  }
  function select(i){
    index=(i+items.length)%items.length;
    $('.fbViewBar span',viewer).textContent=(index+1)+' / '+items.length;
    size(false);$('p',viewport).hidden=true;img.hidden=false;img.src=items[index].url;
    img.alt='评价图片 '+(index+1);
  }
  img.onerror=()=>{img.hidden=true;$('p',viewport).hidden=false;};
  img.onclick=e=>{
    const r=img.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height;
    size(!viewport.classList.contains('actual'));
    viewport.scrollTo(x*img.offsetWidth-viewport.clientWidth/2,y*img.offsetHeight-viewport.clientHeight/2);
  };
  zoom.onclick=()=>size(!viewport.classList.contains('actual'));
  $('[data-exit]',viewer).onclick=()=>viewer.close();
  $('[data-prev]',viewer).onclick=()=>select(index-1);
  $('[data-next]',viewer).onclick=()=>select(index+1);
  if(items.length===1)$$('[data-prev],[data-next]',viewer).forEach(b=>b.remove());
  viewer.onkeydown=e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();select(index+(e.key==='ArrowLeft'?-1:1));}};
  viewer.onclose=()=>viewer.remove();
  document.body.append(viewer);select(index);viewer.showModal();
  return viewer;
}

export function renderFeedback(monitor,j,editing=false,notice=''){
  monitor.releaseFeedback?.();
  const host=monitor.dialog,container=$('.feedback',host),f=j.feedback;
  const canWrite=j.canFeedback&&(!f||editing);
  const caption=f?'<small>'+esc(f.author)+' · '+feedbackTime(f.at)+(f.version>1?' · 已修改':'')+'</small>':'';
  const button=f&&j.canFeedback&&!editing?'<button type="button" id="editFeedback" class="flat">修改评价</button>':'';
  const gallery='<div class="feedbackGallery" aria-label="评价图片"></div>';
  container.innerHTML='<div class="feedbackTitle"><h3>出图评价</h3>'+caption+button+'</div>'+
    (canWrite?'<form id="feedbackForm"><textarea id="feedbackText" maxlength="2000" rows="3" aria-label="出图评价内容" placeholder="图纸能否直接使用？可写下修改意见或粘贴截图。">'+esc(f?.text||'')+'</textarea>'+
      '<input id="feedbackFiles" type="file" accept="'+acceptedTypes.join(',')+'" multiple hidden>'+
      '<button type="button" id="addFeedbackImages">'+icon('plus',16)+'<b>添加图片</b><span>拖入或按 Ctrl + V 粘贴截图</span></button>'+
      '<div class="pictureHint"><small>'+imageHint+'</small><small id="feedbackFileCount"></small></div>'+gallery+
      '<div class="feedbackControls"><small id="feedbackCount"></small><div>'+(f?'<button id="cancelFeedback" type="button">取消</button>':'')+
      '<button class="primary" id="saveFeedback" type="submit" disabled>'+(f?'保存修改':'提交评价')+'</button></div></div>'+
      '<div role="alert" class="error" id="feedbackError"></div></form>':
      (f?.text||!f?'<p class="feedbackCopy">'+(f?esc(f.text):'提交人还没有填写评价。')+'</p>':'')+gallery)+
    '<div class="feedbackNotice" role="status">'+esc(notice)+'</div>';
  const original=f?.images||[];
  const items=original.map(p=>({...p,url:photoPath(j.id,p.id)}));
  const list=$('.feedbackGallery',container);
  const edit=$('#editFeedback',container);
  if(edit)edit.onclick=()=>renderFeedback(monitor,j,true);
  let viewer=null,alive=true,saving=false,conflict=false,pending=0;
  const dispose=p=>{if(p.file)URL.revokeObjectURL(p.url);};
  monitor.releaseFeedback=()=>{
    alive=false;
    if(viewer?.open)viewer.close();
    items.forEach(dispose);
    host.removeEventListener('paste',paste);
    monitor.releaseFeedback=null;
  };
  function paint(){
    list.innerHTML=items.map((p,i)=>'<div><button type="button" class="fbPhoto" aria-label="查看图片 '+(i+1)+'"><img src="'+esc(p.url)+'" alt="图片 '+(i+1)+'"></button>'+
      (canWrite?'<button type="button" class="removePhoto" aria-label="移除图片 '+(i+1)+'">'+icon('x',14)+'</button>':'')+'</div>').join('');
    $$('.fbPhoto',list).forEach((b,i)=>b.onclick=()=>{viewer=viewPictures(items,i);});
    $$('.removePhoto',list).forEach((b,i)=>b.onclick=()=>{
      if(saving||pending||conflict)return;
      dispose(items.splice(i,1)[0]);error.textContent='';paint();update();
    });
  }
  paint();
  if(!canWrite)return;
  const form=$('#feedbackForm',container),field=$('#feedbackText',form),save=$('#saveFeedback',form);
  const cancel=$('#cancelFeedback',form),error=$('#feedbackError',form);
  const picker=$('#feedbackFiles',form),add=$('#addFeedbackImages',form);
  if(cancel)cancel.onclick=()=>renderFeedback(monitor,j);
  function update(){
    const changed=field.value.trim()!==(f?.text||'')||items.length!==original.length||items.some((v,i)=>v.id!==original[i]?.id);
    $('#feedbackCount',form).textContent=field.value.length+' / 2000 字';
    $('#feedbackFileCount',form).textContent=pending?'检查中…':items.length+' / '+imageLimit;
    save.disabled=saving||conflict||pending>0||(!field.value.trim()&&!items.length)||!changed;
    save.textContent=saving?'提交中…':f?'保存修改':'提交评价';
    add.disabled=saving||conflict||items.length>=imageLimit;
    if(cancel)cancel.disabled=saving;
    field.readOnly=saving;
    $$('.removePhoto',list).forEach(b=>b.disabled=saving||conflict||pending>0);
  }
  let queue=Promise.resolve();
  function addFiles(files){
    if(!alive||!files.length||saving||conflict)return;
    pending++;update();
    queue=queue.then(async()=>{
      if(!alive)return;
      const selected=[];
      error.textContent='';
      try{
        if(files.length+items.length>imageLimit||files.some(p=>p.size>perImage||!p.size)||
           [...items,...files].reduce((s,p)=>s+p.size,0)>totalBytes)throw Error(imageHint);
        for(const file of files){
          if(!acceptedTypes.includes(file.type))throw Error('请选择 PNG、JPG 或 WebP 图片');
          const entry={file,size:file.size,url:URL.createObjectURL(file)};
          selected.push(entry);
          const image=new Image();image.src=entry.url;
          try{await image.decode();}catch{throw Error('图片无法读取，请换一张再试');}
          if(image.naturalWidth*image.naturalHeight>maxPixels||Math.max(image.naturalWidth,image.naturalHeight)>16384)
            throw Error('图片尺寸过大，请缩小到 3200 万像素以内');
          if(!alive)return;
        }
        items.push(...selected.splice(0));paint();
      }catch(err){if(alive)error.textContent=err.message;}
      finally{selected.forEach(dispose);}
    }).finally(()=>{pending--;if(alive)update();});
  }
  function paste(e){
    const images=Array.from(e.clipboardData?.files||[]).filter(f=>f.type.startsWith('image/'));
    if(images.length&&alive&&!viewer?.open){e.preventDefault();addFiles(images);}
  }
  host.addEventListener('paste',paste);
  add.onclick=()=>picker.click();
  picker.onchange=()=>{addFiles([...picker.files]);picker.value='';};
  form.ondragover=e=>{if(e.dataTransfer.types.includes('Files')){e.preventDefault();add.classList.add('dropHere');}};
  form.ondragleave=e=>{if(!form.contains(e.relatedTarget))add.classList.remove('dropHere');};
  form.ondrop=e=>{e.preventDefault();add.classList.remove('dropHere');addFiles([...e.dataTransfer.files]);};
  field.oninput=update;update();
  if(editing)field.focus();
  form.onsubmit=async e=>{
    e.preventDefault();
    if(save.disabled)return;
    saving=true;update();error.textContent='';
    const base={text:field.value,version:f?.version||0,keep:items.filter(v=>v.id).map(v=>v.id)};
    const files=items.filter(v=>v.file);
    let data=base;
    if(files.length){
      data=new FormData();
      data.set('text',base.text);data.set('version',String(base.version));data.set('keep',JSON.stringify(base.keep));
      files.forEach(v=>data.append('image',v.file));
    }
    try{
      const {feedback}=await api('jobs/'+j.id+'/feedback',data);
      j.feedback=feedback;
      if(alive&&form.isConnected&&monitor.current===j)renderFeedback(monitor,j,false,f?'评价已更新，管理员会收到提醒':'评价已提交，管理员会收到提醒');
      await monitor.view.refresh().catch(()=>{});
    }catch(err){
      if(!alive)return;
      error.textContent=err.message;
      if(err.status===409){
        conflict=true;
        const reload=document.createElement('button');
        reload.type='button';reload.className='flat';reload.textContent='查看最新评价';
        reload.onclick=()=>monitor.open(j.id);
        error.append(reload);
      }
    }finally{if(alive){saving=false;update();}}
  };
}
