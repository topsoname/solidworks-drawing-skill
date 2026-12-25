// Only the body is editable. The drawing supplies its own single heading.
export const standardTechnical='1. 锐角倒钝、去毛刺。\n2. 未注倒角 C1。';
export const maxTechnical=2400;
const header=/^[ \t　\uFEFF]*(?:技[ \t　]*术[ \t　]*要[ \t　]*求[ \t　]*(?:[:：][ \t　]*|(?=$|[\d（(①-⑳一二三四五六七八九十]+[、.．)）]?)))[ \t　]*/u;
export function technicalBody(value){
  if(typeof value!=='string')return '';
  return value.replace(/\r\n?/g,'\n').split('\n').map(row=>{
    let line=row.trim();
    while(header.test(line))line=line.replace(header,'').trim();
    return line;
  }).filter(Boolean).join('\n');
}
export function technicalError(value){
  if(value===undefined)return '';
  if(typeof value!=='string'||value.length>maxTechnical||/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value))
    return '技术要求限 '+maxTechnical+' 字，请使用纯文本';
  return '';
}
export function technicalItems(value){
  const body=technicalBody(value);
  return body?body.split('\n'):[];
}
