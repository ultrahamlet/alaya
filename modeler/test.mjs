// Execute the production UI event handlers with an in-memory DOM adapter.
import fs from 'node:fs'
import assert from 'node:assert/strict'
const state=JSON.parse(fs.readFileSync(0,'utf8'))
class El {
  constructor(tag){this.style={};this.tag=tag;this.children=[];this.value=''}
  append(e){this.children.push(e)}
  add(e){this.append(e)}
  setAttribute(k,v){this[k]=v}
  addEventListener(){}
  replaceChildren(){this.children=[]}
  setPointerCapture(){}
  remove(){this.removed=true}
  querySelectorAll(){return this.children.filter(x=>x.className==='handle'&&!x.removed)}
  querySelector(k){return get(k)}
  click(){this.onclick()}
  showModal(){}
  close(){}
}
const els={},get=k=>els[k]??=new El(k)
globalThis.window=globalThis
globalThis.document={querySelector:get,getElementById:get,createElement:k=>new El(k)}
globalThis.Option=El
globalThis.fetch=async path=>({ok:true,text:()=>'',json:()=>state})
get('sample').value='Fusion'
let js=fs.readFileSync('modeler/app.js','utf8').replace("'/sexpr.js'",JSON.stringify(state.serializer))
js+='\n'+fs.readFileSync('modeler/convert.js','utf8')
await import('data:text/javascript;base64,'+Buffer.from(js).toString('base64'))
await new Promise(r=>setImmediate(r))
const all=x=>[x,...x.children.flatMap(all)]
const field=(label,value)=>{
 const input=all(get('properties')).find(x=>x['aria-label']===label)
 assert(input,label)
 input.value=String(value);input.valueAsNumber=value;input.onchange()
}
const select=name=>get('tree').children.find(x=>x.children[1].textContent===name).click()
const scene=()=>{get('source').click();return get('textarea').value}
const original=scene()
const stage=get('stage')
stage.clientWidth=600;stage.clientHeight=800
get('move').checked=true
get('move').onchange()
const handle=stage.querySelectorAll().find(b=>b.textContent==='3')
assert(handle)
const evt={clientX:200,clientY:300,stopPropagation(){}}
handle.onpointerdown(evt)
handle.onpointerup({...evt,clientX:230})
assert.notEqual(scene(),original)
get('undo').click()
assert.equal(scene(),original)
get('move').checked=false
select('flow');field('weight 1',4)
select('orbit');field('major 1',2.6)
select('pedestal');field('頂点 X / Y / Z 1',-2.25)
get('sphere').click()
get('blob').click()
get('undo').click()
get('redo').click()
const edited=scene()
assert(edited.includes('(weight 4)') && edited.includes('(major 2.6)'))
let saved
globalThis.fetch=async (path,req)=>{saved=JSON.parse(req.body);return {ok:true,blob:async()=>new Blob([])}}
await get('save').onclick()
assert(saved.assets['plinth.obj'].includes('-2.25'))
get('undo').click()
get('undo').click()
get('undo').click()
get('undo').click()
get('undo').click()
assert.equal(original,scene())
process.stdout.write(JSON.stringify({source:edited,assets:saved.assets}))
process.exit(0)
