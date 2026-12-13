import {serializePretty} from '/sexpr.js'
const $=id=>document.getElementById(id), dialog=document.querySelector('dialog')
let tree,assets={},selected=0,history=[],future=[],timer,revision=0,running=false,queued=false,url,dirty=false
const flat=x=>Array.isArray(x)?'('+x.map(flat).join(' ')+')':x
const field=(x,k)=>Array.isArray(x)?x.find(v=>Array.isArray(v)&&v[0]===k):undefined
const named=['object','group','instance','light','material']
const title=x=>named.includes(x[0])?x[1]:x[0]
const types=x=>x[0]==='object'?(field(x,'mesh')?'OBJ':field(x,'blob')?'Blob':'SDF'):x[0]
function text(){
  function quote(a){
    return a.map((v,i)=>Array.isArray(v)?quote(v):
      i&&((i===1&&named.includes(a[0]))||['mesh','children','source'].includes(a[0]))?JSON.stringify(v):v)
  }
  const t=quote(tree)
  return (serializePretty?serializePretty(t,0,96):'(scene\n  '+t.slice(1).map(flat).join('\n  ')+')')+'\n'
}
function say(s,bad=false){$('status').textContent=s;$('status').className=bad?'bad':''}
function fail(e){say(e.message,true)}
function snapshot(){return {tree:structuredClone(tree),assets:{...assets},selected}}
function remember(){history.push(snapshot());if(history.length>60)history.shift();future=[]}
function edit(fn,draw=true){remember();fn();dirty=true;if(draw)ui();else handles();schedule()}
function restore(from,to){
  if(!from.length)return
  to.push(snapshot());({tree,assets,selected}=from.pop());dirty=true;ui();schedule()
}
async function request(action,source=text(),files=assets){
  const res=await fetch('/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source,assets:files,backend:action==='render'?$('backend').value:'cpu'})})
  if(!res.ok)throw Error(await res.text())
  if(action==='open')return res.json()
  const blob=await res.blob()
  if(action!=='save')blob.backend=res.headers.get('X-Alaya-Backend')||'cpu'
  return blob
}
let live=null,frameID=0,liveMode=true
function refresh(fast=false){
  if(!live||!liveMode||!tree)return false
  cancelAnimationFrame(frameID)
  frameID=requestAnimationFrame(()=>{
    if(!liveMode)return
    try{
      live.draw(tree,assets,selected,false,fast)
      $('frame').hidden=true;$('gl').hidden=false;$('png').disabled=false
      $('quality').textContent='WebGL2 · '+$('gl').width+' × '+$('gl').height
      if(!running){$('busy').hidden=true;say('リアルタイム表示')}
    }catch(e){
      liveMode=false;say('WebGL エラー '+e.message,true)
      console.error(e);timer=setTimeout(()=>paint(false),500)
    }
  })
  return true
}
function schedule(){
  revision++;clearTimeout(timer);$('png').disabled=true
  $('undo').disabled=!history.length;$('redo').disabled=!future.length
  if(refresh())return
  say('変更を反映中…');timer=setTimeout(()=>paint(false),370)
}
async function paint(full){
  clearTimeout(timer)
  liveMode=false
  if(running){queued=full?'render':'preview';return}
  const token=revision
  running=true;$('busy').hidden=false;$('render').disabled=true
  say(full?'本番レンダリング中…':'プレビューを描画中…')
  try{
    const requested=full?$('backend').value:'cpu'
    const blob=await request(full?'render':'preview')
    if(token!==revision||liveMode)return
    $('gl').hidden=true;$('frame').hidden=false
    if(url)URL.revokeObjectURL(url)
    url=URL.createObjectURL(blob);$('frame').src=url;$('png').disabled=false
    const r=field(tree,'render'),h=full?field(r,'height')[1]:448
    $('quality').textContent=blob.backend.toUpperCase()+'  ·  '+Math.floor(h*.75)+' × '+h+'  ·  '+(full?field(r,'spp')[1]:4)+' spp'
    say(requested!=='cpu'&&blob.backend==='cpu'?'GPU を利用できないため CPU で完了':full?'レンダリング完了':'プレビュー完了')
  }catch(e){if(token===revision)fail(e)}
  finally{
    running=false;$('busy').hidden=true;$('render').disabled=false
    if(queued){let fullNext=queued==='render';queued=false;paint(fullNext)}
  }
}
async function load(src,files,name,apply=false){
  const data=await request('open',src,files)
  if(apply)remember()
  else {history=[];future=[];$('name').textContent=name}
  tree=data.tree;assets=data.assets;dirty=apply
  selected=tree.findLastIndex(x=>x[0]==='object')
  if(selected<0)selected=2
  ui();schedule()
}
function add(parent,tag,txt,cls){
  const el=document.createElement(tag);el.textContent=txt||'';if(cls)el.className=cls;parent.append(el);return el
}
function button(parent,name,fn){const b=add(parent,'button',name);b.onclick=fn;return b}
function row(parent,label,values,start=1,change=null){
  add(parent,'label',label)
  const r=add(parent,'div','','row')
  values.slice(start).forEach((v,j)=>{
    const i=j+start,input=add(r,'input')
    input.type='number';input.step=['height','spp','depth'].includes(values[0])?'1':'.05'
    input.value=Number(v);input.setAttribute('aria-label',label+' '+(j+1))
    input.oninput=()=>{
      if(!liveMode||!live||!Number.isFinite(input.valueAsNumber)||change)return
      const old=values[i];values[i]=input.value
      try{live.draw(tree,assets,selected,false,true)}catch{}finally{values[i]=old}
    }
    input.onchange=()=>{
      if(!Number.isFinite(input.valueAsNumber)){input.value=values[i];return}
      edit(()=>{values[i]=input.value;if(change)change(values)},false)
    }
  })
}
function matSelect(box,x){
  add(box,'label','材質')
  const s=add(box,'select'),m=field(x,'material')
  if(!m)s.add(new Option('継承 / OBJ',''))
  tree.filter(a=>a[0]==='material').forEach(a=>s.add(new Option(a[1],a[1])))
  s.value=m?.[1]||''
  s.onchange=()=>edit(()=>m?m[1]=s.value:x.push(['material',s.value]))
}
function inspect(box,x){
  let n=0
  for(const part of x.filter(Array.isArray)){
    const key=part[0]
    if(['material','source','children','mesh'].includes(key))continue
    if(part.slice(1).every(a=>!Array.isArray(a))){row(box,key,part);continue}
    const sub=add(box,'details');sub.open=key!=='ball'||n===0
    add(sub,'summary',key==='ball'?'Ball '+(++n):key)
    inspect(sub,part)
    if(key==='ball'){
      button(sub,'複製',()=>edit(()=>{const c=structuredClone(part);field(c,'pos')[1]=String(+field(c,'pos')[1]+.5);x.push(c)}))
      if(x.filter(v=>v[0]==='ball').length>1)button(sub,'削除',()=>edit(()=>x.splice(x.indexOf(part),1)))
    }
  }
}
function meshEditor(box,x){
  const file=field(x,'mesh')[1],lines=assets[file].split('\n')
  const ids=lines.map((v,i)=>/^\s*v\s+/.test(v)?i:-1).filter(i=>i>=0)
  add(box,'label',file+' · '+ids.length+' 頂点（共有）')
  if(!ids.length)return
  let pick=add(box,'input');pick.type='number';pick.min=1;pick.max=ids.length;pick.value=1
  let target=add(box,'div')
  function show(){
    const id=ids[+pick.value-1];if(id===undefined)return
    target.replaceChildren()
    const v=lines[id].trim().split(/\s+/)
    row(target,'頂点 X / Y / Z',v.slice(0,4),1,a=>{
      lines[id]=a.concat(v.slice(4)).join(' ');assets[file]=lines.join('\n').replace(/^# AlayaSculta1 .*\n/,'')
    })
  }
  pick.onchange=show;show()
}
function unique(prefix){let i=1;while(tree.some(x=>x[1]===prefix+i))i++;return prefix+i}
function ui(){
  const list=$('tree'),box=$('properties')
  list.replaceChildren();box.replaceChildren();$('count').textContent=tree.length-2
  tree.forEach((x,i)=>{
    if(i<2)return
    const b=button(list,'',()=>{selected=i;ui();refresh()})
    add(b,'small',types(x));add(b,'span',title(x))
    if(i===selected)b.className='active'
  })
  const x=tree[selected]
  add(box,'strong',title(x))
  if(['object','instance','group'].includes(x[0])){
    hierarchyUI(box,x)
    if(x[0]!=='group')matSelect(box,x)
    if(x[0]==='object')conversionUI(box,x)
    for(const k of ['offset','rotate','scale']){
      if(!field(x,k)){
        const v=k==='scale'?[k,'1']:[k,'0','0','0']
        row(box,k,v,1,()=>{if(!field(x,k))x.push(v)})
      }
    }
    if(x[0]==='object')button(box,'インスタンス追加',()=>edit(()=>{
      tree.push(['instance',unique('copy'),['source',x[1]],['offset','1','0','0']]);selected=tree.length-1
    }))
    if(x[0]==='instance')add(box,'label','参照元 '+field(x,'source')[1])
    if(x[0]==='group')add(box,'label',field(x,'children').slice(1).join(' / '))
    const used=tree.some(a=>field(a,'source')?.[1]===x[1]||field(a,'children')?.slice(1).includes(x[1]))
    if(!used)button(box,'削除',()=>edit(()=>{tree.splice(selected,1);selected=2}))
    if(field(x,'mesh')){
      button(box,'Sculta で編集',()=>launchSolid(selected))
      add(box,'label','共有 OBJ を更新します。頂点の直接変更で生成履歴は解除されます。')
      meshEditor(box,x)
    }
  }
  inspect(box,x)
  handles()
}
function create(kind,data){
  edit(()=>{
    if(kind==='blob')tree[1][1]='0.3'
    const material=tree.find(x=>x[0]==='material')
    if(!material)tree.push(['material','defaultMat',['color','.4','.6','.7'],['roughness','.4'],['metallic','0']])
    tree.push(['object',unique(kind),['material',material?.[1]||'defaultMat'],['offset','0','2','2'],[kind,data]])
    selected=tree.length-1
  })
}
$('newmat').onclick=()=>edit(()=>{
  const name=unique('material')
  tree.push(['material',name,['color','.3','.5','.65'],['roughness','.36'],['metallic','0']])
  if(['object','instance'].includes(tree[selected][0])){
    const x=tree[selected],m=field(x,'material')
    if(m)m[1]=name;else x.push(['material',name])
  }
  selected=tree.length-1
})
$('sculta').onclick=()=>launchSolid()
$('sphere').onclick=()=>create('sdf',['sphere',['radius','.8']])
$('blob').onclick=()=>{create('blob',['iso','1']);field(tree[selected],'blob').push(['ball',['pos','0','0','0'],['scale','1','1','1'],['weight','3']]);ui()}
$('mesh').onclick=()=>$('obj').click()
$('obj').onchange=async e=>{
  const f=e.target.files[0];if(!f)return
  const raw=await f.text(),name=Object.hasOwn(assets,f.name)?unique('mesh')+'-'+f.name:f.name
  assets[name]=raw;create('mesh',name);e.target.value=''
}
$('undo').onclick=()=>restore(history,future)
$('redo').onclick=()=>restore(future,history)
$('preview').onclick=()=>paint(false)
$('render').onclick=()=>paint(true)
function download(href,name){const a=document.createElement('a');a.download=name;a.href=href;a.click()}
$('png').onclick=()=>download($('gl').hidden?url:$('gl').toDataURL(),'Alaya.png')
$('live').onclick=()=>{liveMode=true;revision++;clearTimeout(timer);refresh()}
$('save').onclick=async()=>{
  try{const token=revision,href=URL.createObjectURL(await request('save'));download(href,'Alaya-scene.zip');setTimeout(()=>URL.revokeObjectURL(href),30000);if(token===revision)dirty=false}
  catch(e){fail(e)}
}
$('source').onclick=()=>{dialog.querySelector('textarea').value=text();$('error').textContent='';dialog.showModal()}
$('close').onclick=()=>dialog.close()
$('apply').onclick=async()=>{
  try{await load(dialog.querySelector('textarea').value,assets,'',true);dialog.close()}
  catch(e){$('error').textContent=e.message}
}
const discard=()=>!dirty||confirm('未保存の変更を破棄しますか？')
$('open').onclick=()=>{if(discard())$('files').click()}
$('files').onchange=async e=>{
  try{
    const files=[...e.target.files],scene=files.find(f=>f.name.endsWith('.alaya'))
    if(!scene)throw Error('.alaya と参照する OBJ を選択してください')
    const map={}
    for(const f of files)if(/\.obj$/i.test(f.name))map[f.name]=await f.text()
    await load(await scene.text(),map,scene.name)
  }catch(e){fail(e)}
  e.target.value=''
}
async function sample(){
  const name=$('sample').value+'.alaya'
  await load(await (await fetch('/'+name)).text(),{},name)
}
$('sample').onchange=()=>{if(discard())sample().catch(fail)}
const stage=$('stage')
let drag=null
function transform(dx,dy){
  const cam=field(tree,'camera'),from=field(cam,'from'),at=field(cam,'at')
  const dist=sub(drag.eye,drag.target),r=Math.hypot(...dist)
  const front=unit(dist),right=unit(cross(values(cam,'up'),front)),up=cross(front,right)
  const lens=Math.min(stage.clientHeight,stage.clientWidth/.75)/2/Math.tan(values(cam,'fov')[0]*Math.PI/360)
  const shift=(depth)=>right.map((v,i)=>(v*dx-up[i]*dy)*depth/lens)
  const put=(arr,v)=>arr.splice(1,3,...v.map(n=>String(+n.toFixed(6))))
  if(drag.mode==='pan'){
    const d=shift(r)
    put(from,sub(drag.eye,d));put(at,sub(drag.target,d))
  }else if(drag.mode==='orbit'){
    const a=Math.atan2(dist[1],dist[0])+dx*.008,b=Math.max(-1.53,Math.min(1.53,Math.asin(dist[2]/r)+dy*.008))
    put(from,[Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)].map((v,i)=>drag.target[i]+r*v))
  }else{
    const key={translate:'offset',rotate:'rotate',scale:'scale'}[drag.mode]
    let arr=field(drag.node,key)
    if(!arr){arr=[key];drag.node.push(arr)}
    if(key==='scale')put(arr,[Math.max(.001,drag.scale*Math.exp((dx-dy)*.008))])
    else if(key==='rotate')put(arr,[drag.rot[0]+dy*.5,drag.rot[1],drag.rot[2]+dx*.5])
    else{
      const delta=shift(Math.max(.1,dot(sub(drag.eye,drag.pos),front)))
      put(arr,delta.map((v,i)=>drag.pos[i]+v))
    }
  }
}
stage.onpointerdown=e=>{
  if(!tree||e.button!==0)return
  const cam=field(tree,'camera'),node=tree[selected]
  const mode=e.shiftKey?'pan':$('tool').value
  if(!['pan','orbit'].includes(mode)&&!['object','instance','group'].includes(node[0])){
    say('左の一覧で対象を選択してください',true);return
  }
  drag={x:e.clientX,y:e.clientY,mode,node,eye:values(cam,'from'),target:values(cam,'at'),
        pos:values(node,'offset'),rot:values(node,'rotate'),scale:values(node,'scale',[1])[0]}
  stage.setPointerCapture(e.pointerId)
}
stage.onpointermove=e=>{
  if(!drag||!stage.hasPointerCapture(e.pointerId))return
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y
  if(!drag.moved){
    if(Math.hypot(dx,dy)<3)return
    remember();drag.moved=true;dirty=true;revision++
  }
  transform(dx,dy);handles();refresh(true)
}
stage.onpointerup=e=>{
  if(!drag)return
  if(drag.moved){ui();schedule()}
  else if(live&&liveMode){
    const i=live.pick(tree,assets,e.clientX,e.clientY)
    if(i>=2&&tree[i]){selected=i;ui()}
    refresh()
  }
  drag=null
}
stage.onpointercancel=()=>{if(drag?.moved){ui();schedule()}drag=null}
stage.onwheel=e=>{
  if(!tree)return
  e.preventDefault()
  const f=field(field(tree,'camera'),'fov')
  edit(()=>f[1]=String(Math.max(5,Math.min(140,+f[1]+Math.sign(e.deltaY)*2))))
}
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}}
sample().catch(fail)

// Drag on the camera plane at a fixed depth. Nested groups use numeric local coordinates.
const sub=(a,b)=>a.map((v,i)=>v-b[i])
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0)
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a]
const unit=a=>a.map(v=>v/Math.hypot(...a))
const values=(a,k,def=[0,0,0])=>field(a,k)?.slice(1).map(Number)??def
function handles(){
  stage.querySelectorAll('.handle').forEach(b=>b.remove())
  if(!tree||!$('move').checked)return
  const x=tree[selected]
  if(!['object','group','instance'].includes(x[0])||tree.some(t=>field(t,'children')?.slice(1).includes(x[1])))return
  const cam=field(tree,'camera'),eye=values(cam,'from'),front=unit(sub(eye,values(cam,'at')))
  const right=unit(cross(values(cam,'up'),front)),up=cross(front,right)
  const w=stage.clientWidth,h=stage.clientHeight
  const lens=Math.min(h,w/.75)/2/Math.tan(values(cam,'fov')[0]*Math.PI/360)
  const offset=values(x,'offset'),scale=values(x,'scale',[1])[0]
  function place(node,key,point,label,factor){
    const delta=sub(point,eye),depth=-dot(delta,front)
    if(depth<=0)return
    const left=w/2+dot(delta,right)*lens/depth,top=h/2-dot(delta,up)*lens/depth
    if(left<0||left>w||top<0||top>h)return
    const btn=add(stage,'button',label,'handle')
    btn.title=key==='offset'?'全体を移動':'Ball '+label
    btn.style.left=left+'px';btn.style.top=top+'px'
    btn.onpointerdown=e=>{
      e.stopPropagation();btn.setPointerCapture(e.pointerId)
      const start=values(node,key)
      let changed=false
      const move=(ev,apply)=>{
        const dx=ev.clientX-e.clientX,dy=ev.clientY-e.clientY
        btn.style.left=left+dx+'px';btn.style.top=top+dy+'px'
        if(!changed&&(dx||dy)){remember();changed=true;dirty=true;revision++}
        if(changed){
          const v=start.map((value,i)=>String(+(value+(dx*right[i]-dy*up[i])*depth/lens/factor).toFixed(5)))
          const arr=field(node,key)
          if(arr)arr.splice(1,3,...v);else node.push([key,...v])
          if(apply){ui();schedule()}else refresh(true)
        }
      }
      btn.onpointermove=ev=>move(ev,false)
      btn.onpointerup=ev=>{ev.stopPropagation();btn.onpointermove=null;move(ev,true)}
      btn.onpointercancel=()=>{ui();schedule()}
    }
  }
  place(x,'offset',offset,'✥',1)
  if(!values(x,'rotate').some(Boolean))field(x,'blob')?.filter(v=>v[0]==='ball').forEach((ball,i)=>{
    const p=values(ball,'pos').map((v,k)=>offset[k]+scale*v)
    place(ball,'pos',p,String(i+1),scale)
  })
}
$('move').onchange=handles
window.addEventListener?.('resize',()=>{handles();refresh()})
if($('gl').getContext){
  try{
    const {viewport}=await import('/live.js')
    live=viewport($('gl'))
  }catch(e){console.warn(e)}
  if(!live){$('live').disabled=true;$('live').textContent='WebGL 不可';liveMode=false}
  else if(tree){revision++;clearTimeout(timer);refresh()}
}
