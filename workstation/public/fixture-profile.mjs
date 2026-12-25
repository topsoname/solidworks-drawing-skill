// Shared by the upload form, preview and dispatch. Only values the operator
// may need to change belong in a brief. Drafting methods stay in the engine.
export function fixtureRole(filename=''){
  const name=filename.normalize('NFKC').replace(/\s/g,'').replace(/\.sldprt$/i,'');
  // The component being held may come first, e.g. 滑块-夹具底板.
  const last=[...name.matchAll(/底板|孔板|墩子|焊接墩|块|定位盘|连接盘|过渡盘|法兰盘|转接盘|分度盘|定位座|压板|销轴|定位销|导向套|压紧杆|螺母|衬套|夹具体|挡板|心轴/g)].at(-1)?.[0];
  if(!last)return '';
  if(/底板|孔板/.test(last))return 'base';
  if(/墩子|焊接墩/.test(last))return 'pier';
  return last==='块'?'block':'other';
}

export const requireContact=role=>role==='base'||role==='pier';
export function surfaceDefaults(role,name=''){
  if(requireContact(role))return {mount:1.6,contact:3.2,rest:6.3};
  // Editable general proposal. The two special support classes override it.
  return {mount:3.2,rest:6.3};
}
const common='配合及公差按模型。';
export function fixtureBrief(name='',role=fixtureRole(name)){
  const {mount,contact,rest}=surfaceDefaults(role,name);
  const items=[];
  if(mount)items.push('安装面 Ra '+mount);
  if(contact)items.push('主要接触面 Ra '+contact);
  items.push('其余加工面 Ra '+rest);
  return items.join('，')+'。'+common;
}

// Existing drafts retain their original text in the archive. Migrate only
// the factory sentences, preserving additions and user-entered exceptions.
const previous='按模型实际加工配置出图，参照同类夹具图确定视向及统一尺寸基准。底板采用原生孔表，背面沉孔在表内注明，其余零件采用连续尺寸链。';
const previousRa='块件安装面 Ra 3.2，底板及墩子安装面 Ra 1.6，主要接触面 Ra 3.2，其余加工面 Ra 6.3。';
export function briefForPart(text,name,role=fixtureRole(name)){
  const standard=fixtureBrief(name,role);
  if((!fixtureRole(name)&&text===fixtureBrief())||text==='其余加工面 Ra 6.3。配合及公差按模型。')return standard;
  if(!text?.includes(previous)&&!text?.includes(previousRa))return text;
  return text.replace(previous,'').replace(previousRa,standard.slice(0,-common.length)).trim()||standard;
}
