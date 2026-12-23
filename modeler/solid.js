// Editable Sculta-Pipe recipes are stored as one standard OBJ comment.
const marker='# AlayaSculta1 '
const presets={
  '穴あきプレート':'box(3,2,0.6) | bevel(vertical,0.22,segs=4) | cut(cyl(0.52,1.4))',
  'ベベル':'box(2.6,2,1.4) | bevel(vertical,0.3,segs=5)',
  '和 / Union':'box(2,2,1) | add(cyl(0.6,2))',
  '差 / Cut':'box(2,2,1) | cut(cyl(0.6,2))',
  '積 / Intersect':'box(2,2,1) | intersect(cyl(1.2,2))',
  '面の押し出し':'box(3,2,1.5,at=(0,0,0.25))',
  '断面の押し出し':'extrude2d([(-1,-1),(1,-1),(1,0),(0,0),(0,1),(-1,1)],0,1)',
  '回転体':'revolve([(0.7,0),(0.85,0.15),(0.48,0.45),(0.95,1.3),(0.42,1.95),(0.48,2.1)],segs=48)',
  'スイープ':'sweep([(-0.2,-0.2),(0.2,-0.2),(0.2,0.2),(-0.2,0.2)],[(-1,0,0),(-1,0,1),(0,0,2),(1,0,1),(1,0,0)])'
}
function unpack(raw){
  if(!raw.startsWith(marker))return {code:'part = load("input.obj",yup=false)',input:raw}
  const recipe=JSON.parse(raw.slice(marker.length,raw.indexOf('\n')))
  if(typeof recipe.code!=='string'||typeof recipe.input!=='string')throw Error('壊れた生成履歴')
  return recipe
}
function pack(recipe,raw){return marker+JSON.stringify(recipe)+'\n'+raw}
let worker,workerSrc
function solidEngine(){
  return typeof serverSolidEngine!=='undefined'&&serverSolidEngine==='bob'?'Bob':'Sculta'
}
async function execute(recipe){
  if(solidEngine()==='Bob'){
    const response=await fetch('/solid',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(recipe)})
    const raw=await response.text()
    if(!response.ok)throw Error(raw||'Bob の計算に失敗しました')
    return raw
  }
  if(!workerSrc){
    const source=typeof embeddedWorker==='string'?embeddedWorker:await (await fetch('/sculta-worker.js')).text()
    workerSrc=URL.createObjectURL(new Blob([source],{type:'text/javascript'}))
  }
  if(!worker)worker=new Worker(workerSrc,{type:'module'})
  return new Promise((resolve,reject)=>{
    const stop=msg=>{clearTimeout(timer);worker.terminate();worker=null;reject(Error(msg))}
    const timer=setTimeout(()=>stop('計算を中断しました。分割数を減らしてください。'),15000)
    worker.onerror=e=>stop(e.message||'Sculta WASM のロードに失敗')
    worker.onmessage=e=>{
      clearTimeout(timer)
      if(e.data.error)reject(Error(e.data.error))
      else resolve(e.data.raw)
    }
    worker.postMessage(recipe)
  })
}
function launchSolid(index=null){
  const target=index===null?null:tree[index],file=target&&field(target,'mesh')[1]
  const initial=target?unpack(assets[file]):{code:'part = '+Object.values(presets)[0],input:''}
  const panel=document.createElement('dialog')
  panel.className='solid'
  panel.innerHTML=`<h3>${solidEngine()}　/　ソリッド編集</h3><div class="solidgrid">
  <div><label>プリセット</label><select class="presets"></select>
  <label>${solidEngine()}-Pipe</label><textarea spellcheck="false"></textarea>
  <div class="ops"></div><label>数値を選んで調整</label><div class="row"><select class="param"></select><input class="quantity" type="number" step="0.05"></div>
  </div><div class="sample"><canvas></canvas></div></div>
  <p class="message"></p><div class="row"><button class="cancel">閉じる</button>
  <button class="run">再計算</button><span class="space"></span><button class="commit accent" disabled>適用</button></div>`
  document.body.append(panel)
  const el=k=>panel.querySelector(k),code=el('textarea'),list=el('.presets'),msg=el('.message'),commit=el('.commit')
  const param=el('.param'),quantity=el('.quantity')
  code.value=initial.code
  list.add(new Option(target?'選択中の形状':'プリセットを選択',''))
  for(const k in presets)list.add(new Option(k,k))
  let yaw=0.5,view,last,recipe,token=0,timeout,pending=false,again=false,draw=()=>{}
  function numbers(){
    const keep=param.selectedIndex
    param.replaceChildren()
    const values=[...code.value.matchAll(/(?<![\w.])-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/g)]
    values.forEach((m,i)=>param.add(new Option((i+1)+' · '+m[0],i)))
    param.selectedIndex=Math.max(0,Math.min(keep,values.length-1))
    param.onchange=()=>{quantity.value=values[param.selectedIndex]?.[0]??''}
    param.onchange()
    quantity.onchange=()=>{
      const m=values[param.selectedIndex]
      if(!m||!Number.isFinite(quantity.valueAsNumber))return
      code.value=code.value.slice(0,m.index)+quantity.value+code.value.slice(m.index+m[0].length)
      changed()
    }
  }
  function changed(){
    token++;commit.disabled=true;clearTimeout(timeout);numbers()
    msg.textContent='更新中…';timeout=setTimeout(run,400)
  }
  list.onchange=()=>{code.value=list.value?'part = '+presets[list.value]:initial.code;changed()}
  for(const [k,v] of Object.entries({'ベベル':'bevel(vertical,0.1,segs=3)','押出':'extrude(top,0.3)','和':'add(cyl(0.5,2))','差':'cut(cyl(0.4,3))','積':'intersect(cyl(1.1,3))'})){
    if(k==='押出'&&solidEngine()==='Bob')continue
    button(el('.ops'),k,()=>{code.value+='\n  | '+v;changed()})
  }
  async function run(){
    clearTimeout(timeout)
    if(pending){again=true;return}
    if(!panel.open)return
    const id=token
    pending=true;commit.disabled=true;msg.textContent=solidEngine()+' で計算中…'
    const candidate={code:code.value,input:code.value.includes('input.obj')?initial.input:''}
    try{
      const raw=await execute(candidate)
      if(id!==token||!panel.open)return
      const vertices=raw.split('\n').filter(l=>l.startsWith('v ')).map(l=>l.trim().split(/\s+/).slice(1,4).map(Number))
      const low=[Infinity,Infinity,Infinity],high=low.map(v=>-v)
      for(const v of vertices)v.forEach((x,i)=>{low[i]=Math.min(low[i],x);high[i]=Math.max(high[i],x)})
      const center=low.map((v,i)=>(v+high[i])/2),radius=Math.max(.001,Math.hypot(...sub(high,low))*.5)
      last=raw;recipe=candidate;commit.disabled=false
      msg.textContent=vertices.length+' 頂点　'+raw.match(/^f /gm).length+' 面　·　ドラッグで回転'
      const mod=typeof gpu!=='undefined'?gpu:await import('/live.js')
      view??=mod.viewport(el('canvas'))
      if(!view){msg.textContent+='　WebGL2 無効';return}
      draw=()=>{
        const eye=center.map((x,i)=>x+radius*[2.6*Math.sin(yaw),2.6*Math.cos(yaw),1.65][i])
        view.draw(['scene',['version','0.3'],['camera',['from',...eye],['at',...center],['up',0,0,1],['fov',47]],
          ['light','key',['direction',.5,-.5,-1],['color',1,.96,.88],['intensity',4]],
          ['material','solid',['color',.12,.58,.49],['roughness',.36],['metallic',.25]],
          ['object','part',['mesh','preview.obj'],['material','solid']]],{'preview.obj':raw},-1)
      }
      draw()
    }catch(err){if(id===token)msg.textContent=err.message}
    finally{pending=false;if(again){again=false;run()}}
  }
  const canvas=el('canvas')
  canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId)
  canvas.onpointermove=e=>{if(canvas.hasPointerCapture(e.pointerId)){yaw+=e.movementX*.015;draw()}}
  code.oninput=changed
  el('.run').onclick=run
  el('.cancel').onclick=()=>panel.close()
  panel.onclose=()=>{clearTimeout(timeout);panel.remove()}
  commit.textContent=target?'選択形状を更新':'シーンに追加'
  commit.onclick=()=>{
    if(!last||recipe.code!==code.value)return
    const name=target?file:unique('solid')+'.obj'
    if(!target&&Object.hasOwn(assets,name)){msg.textContent='同名の OBJ があります';return}
    edit(()=>{
      assets[name]=pack(recipe,last)
      if(!target){
        const mat=tree.find(x=>x[0]==='material')
        const x=['object',unique('solid'),['mesh',name],['offset','0','2','2']]
        if(mat)x.push(['material',mat[1]])
        tree.push(x);selected=tree.length-1
      }
    })
    panel.close()
  }
  panel.showModal();numbers();run()
}
