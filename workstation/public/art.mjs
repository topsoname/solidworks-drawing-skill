let serial=0;
export function part(kind,big=false){
  const id='piece'+(++serial),side='url(#'+id+'s)',top='url(#'+id+'t)',well='url(#'+id+'w)';
  const path=(s,fill='none',extra='')=>'<path d="'+s+'" fill="'+fill+'" '+extra+'/>';
  const ring=(x,y,r,h,fill='none',extra='')=>'<ellipse cx="'+x+'" cy="'+y+'" rx="'+r+'" ry="'+h+'" fill="'+fill+'" '+extra+'/>';
  const ln=(a,b,c,d)=>path('M'+a+' '+b+'L'+c+' '+d);
  function cylinder(x,y,r,h,k=.53){
    return path('M'+(x-r)+','+y+'v'+h+'a'+r+','+r*k+' 0 0 0 '+2*r+',0v-'+h+'Z',side)+ring(x,y,r,r*k,top);
  }
  function bore(x,y,r,h,k=.53){
    const slot=id+'h'+(++serial);
    return '<clipPath id="'+slot+'">'+ring(x,y,r,r*k)+'</clipPath>'+ring(x,y,r,r*k,well)+
      '<g clip-path="url(#'+slot+')">'+ring(x,y+h,r,r*k,side)+'</g>';
  }
  function disc(){
    let g=cylinder(0,20,111,29)+ring(0,20,106,106*.53);
    for(let i=0;i<10;i++){
      let a=Math.PI*2*(i+.4)/10;
      g+=bore(88*Math.cos(a),20+46.6*Math.sin(a),9.1,7);
    }
    g+=cylinder(0,9,65,11)+cylinder(0,-31,55,40)+ring(0,-31,51.5,27.3)+bore(0,-31,34,24)+ring(0,-31,36.5,19.3);
    if(big)g+=ring(0,20,88,46.6,'none','stroke-dasharray="8 3 1 3" opacity=".55"')+path('M0 -104V111M-140 20H140','none','stroke-dasharray="13 3 2 3" opacity=".7"');
    return '<g transform="translate(174 106) rotate(-14)">'+g+'</g>';
  }
  function shaft(){
    let g='';
    for(const [x,r,len]of [[-111,24,23],[-88,61,20],[-68,25,91],[23,38,22],[45,27,43],[88,21,24]]){
      g+=ring(x,0,r*.4,r,side)+path('M'+x+','+(-r)+'h'+len+'a'+r*.4+','+r+' 0 0 1 0,'+r*2+'h-'+len+'a'+r*.4+','+r+' 0 0 0 0,-'+r*2+'Z',side)+ring(x+len,0,r*.4,r,top);
    }
    return '<g transform="translate(178 126) rotate(-23)">'+g+(big?path('M-144 0H143','none','stroke-dasharray="12 3 2 3"'):'')+'</g>';
  }
  function fixture(){
    const block=(cx,y,w,d,h)=>{
      const pt=(x,z)=>[cx+x-z, y+(x+z)*.42],a=pt(-w,-d),b=pt(w,-d),c=pt(w,d),e=pt(-w,d);
      return path('M'+e+'L'+c+'v'+h+'L'+[e[0],e[1]+h]+'Z',side)+
        path('M'+b+'L'+c+'v'+h+'L'+[b[0],b[1]+h]+'Z',well)+path('M'+a+'L'+b+'L'+c+'L'+e+'Z',top);
    };
    let v=block(175,129,88,49,19);
    for(const x of [-72,-48,0,48,72])for(const z of [-36,36])v+=bore(175+x-z,129+(x+z)*.42,6,3,.44);
    for(const x of [-48,36]){
      v+=block(175+x,129+x*.42-34,17,27,34)+block(175+x+8,129+x*.42-49,17,19,12);
      for(const z of [-9,9])v+=bore(183+x-z,129+x*.42-49+z*.42,5.6,3,.44);
    }
    return v;
  }
  function plate(){
    const s='M-98 -57H98L104 -51V54L99 59H69V8A15 15 0 0 0 39 8V59H-39V8A15 15 0 0 0 -69 8V59H-99L-104 54V-51Z';
    return '<g transform="translate(174 112) scale(1 .58) rotate(-29) skewX(13)">'+path(s,side,'transform="translate(-19 23)"')+
      ['M-104 -51l-19 23v105l19 -23Z','M-99 59l-19 23h30l19 -23Z','M-39 59l-19 23h78l19 -23Z','M69 59l-19 23h30l19 -23Z','M-39 8l-19 23v51l19 -23Z','M69 8L50 31v51l19 -23Z','M104 54l-19 23-5 5 19 -23Z'].map(z=>path(z,side)).join('')+path(s,top)+'</g>';
  }
  return '<svg viewBox="0 0 350 242" fill="none" aria-hidden="true" class="part"><defs><linearGradient id="'+id+'s"><stop stop-color="#7cafff"/><stop offset=".32" stop-color="#d7ebff"/><stop offset=".69" stop-color="#9ac6ff"/><stop offset="1" stop-color="#568de5"/></linearGradient><linearGradient id="'+id+'t" x1="0%" y1="0%" x2="75%" y2="100%"><stop stop-color="#fff"/><stop offset="1" stop-color="#d1e8ff"/></linearGradient><linearGradient id="'+id+'w"><stop stop-color="#477ecb"/><stop offset="1" stop-color="#84aff1"/></linearGradient></defs><g stroke="#174c9c" stroke-linejoin="round" stroke-width="'+(big?.96:3.5)+'">'+(kind==='fixture'?fixture():kind==='shaft'?shaft():kind==='plate'?plate():disc())+'</g></svg>';
}
const paths={
 right:'M5 12h14m-6-6 6 6-6 6',left:'M19 12H5m6-6-6 6 6 6',tick:'m5 12 4 4L19 6',x:'m6 6 12 12M6 18 18 6',
 user:'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 5v2',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
 upload:'M12 16V3m-5 5 5-5 5 5M4 14v6h16v-6',
 download:'M12 3v13m-5-5 5 5 5-5M4 17v4h16v-4',
 eye:'M2 12s3-7 10-7 10 7 10 7-3 7-10 7S2 12 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.3',
 logout:'M9 4H4v16h5m-1-8h13m-5-5 5 5-5 5',
 copy:'M9 9h12v12H9zM15 6V3H3v12h3',folder:'M3 5h7l2 3h9v11H3Z',plus:'M4 12h16M12 4v16',
 refresh:'M3 11a9 9 0 1 1 2 7M3 5v6h6',cube:'m12 2 9 5v10l-9 5-9-5V7zm-9 5 9 5 9-5m-9 5v10',
 doc:'M5 3h10l4 4v14H5zm9 0v5h5M9 12h6M9 16h6',chev:'m6 9 6 6 6-6'
};
export const icon=(n,s=18)=>'<svg aria-hidden="true" width="'+s+'" height="'+s+'" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" viewBox="0 0 24 24"><path d="'+paths[n]+'"/></svg>';
