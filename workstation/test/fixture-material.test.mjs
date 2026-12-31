import {test} from 'node:test';
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {mkdtemp,mkdir,writeFile,unlink,rmdir} from 'node:fs/promises';
import {materialName,grade} from '../public/spec.mjs';
import {resolveFixture} from '../lib/fixture.mjs';
import {verifyFixture} from '../lib/fixture-verify.mjs';

test('原生材料名区分材料库、材料名称和可选编号，保留纯数字钢号',()=>{
  for(const [raw,display,normalized] of [
    ['示例库|合金甲|731','合金甲','合金甲'],
    [' Demo | Alloy Z | 0042 ','Alloy Z','ALLOYZ'],
    ['示例库|45','45','45'],
    ['45','45','45'],
    ['示例库|45|731','45','45'],
    ['示例库|45钢|731','45钢','45'],
    ['示例库|42CrMo','42CrMo','42CRMO'],
    ['示例库||731','',''],
    [null,'','']
  ]){
    assert.equal(materialName(raw),display);
    assert.equal(grade(raw),normalized);
  }
  assert.notEqual(grade('示例库|合金甲|731'),grade('示例库|合金乙|731'));
});

async function fixture(t,material,property){
  const root=await mkdtemp(join(tmpdir(),'material-'));
  const folder=join(root,'cfg-0'),file=join(folder,'scan.json');
  await mkdir(folder);
  const config='demo',geometryKey='unit',bounds=[0,0,0,31,27,5];
  const row={material,partProps:{材质:property},bounds,config,geometryKey,bodies:1,
    faces:[{j:0,code:[4001,837,[0,0,0,31,27,0]],props:[0,0,-1]}]};
  await writeFile(file,JSON.stringify(row),{flag:'wx'});
  t.after(async()=>{await unlink(file);await rmdir(folder);await rmdir(root);});
  const input={ok:true,fixture:true,model:{model_digest:'unit'},configurations:[
    {index:0,name:config,key:geometryKey,count:1,bounds}
  ]};
  const request={type:'fixture',text:'按模型加工。'};
  const files=[{name:'00073 示例夹块.SLDPRT',digest:'unit',size:500}];
  return overrides=>resolveFixture(input,files,request,root,overrides);
}

test('预检和原生图签按实际材料比对，不能用编号、错误材料或未解析的属性代替',async t=>{
  const intake=await fixture(t,'示例库|合金甲|731','"SW-Material@demo.SLDPRT"');
  const part=await intake();
  assert.equal(part.material,'合金甲');
  assert.equal(part.spec.material,'合金甲');
  assert.equal(part.knownMaterial,true);
  await assert.rejects(intake({material:'731'}),/材料/);
  const read=material=>{
    const links=Object.entries({图号:part.id,名称:part.name,版本:part.rev,图类:'工装图',材质:material})
      .map(([key,value])=>['"'+key+'"',value]);
    const scan={fixture:true,model:{config:part.config},sheets:[{links}],finished:{marks:[]}};
    const plan={role:'block',configuration:part.configIndex};
    return verifyFixture({part,plan},scan,[{digest:'unit'},{}],part.extent,()=>true,[]);
  };
  assert.equal(read('合金甲'),true);
  for(const bad of ['731','合金乙','示例库|合金甲|731',''])assert.throws(()=>read(bad),/材质/);
});

test('原生材料为空时保留实际自定义牌号，不将中英文属性链接当成牌号',async t=>{
  for(const name of ['SW-材质','SW-Material']){
    const intake=await fixture(t,'','"'+name+'@demo.SLDPRT"');
    assert.equal((await intake()).knownMaterial,false);
    assert.equal((await intake({material:'6063'})).material,'6063');
  }
  const intake=await fixture(t,'','6063');
  assert.equal((await intake()).material,'6063');
});
