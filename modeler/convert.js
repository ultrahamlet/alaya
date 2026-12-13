// Mesh/SDF conversions use object-local coordinates. Keep placement and material intact.
function convexSdf(raw){
  const verts=[],faces=[],edges=new Map()
  for(const line of raw.split('\n')){
    const [op,...a]=line.split('#')[0].trim().split(/\s+/)
    if(op==='v')verts.push([-Number(a[0]),Number(a[2]),-Number(a[1])])
    if(op==='f'){
      const face=a.map(w=>{const i=Number(w.split('/')[0]);return i<0?verts.length+i:i-1})
      if(face.length<3)throw Error('面の頂点が不足しています')
      faces.push(face)
      face.forEach((i,j)=>{
        const k=face[(j+1)%face.length],key=[Math.min(i,k),Math.max(i,k)].join('/')
        edges.set(key,(edges.get(key)||0)+1)
      })
    }
  }
  if(verts.length<4||faces.length<4||[...edges.values()].some(n=>n!==2))throw Error('閉じた多面体を指定してください')
  if(verts.length*faces.length>5000000)throw Error('凸判定の対象が大きすぎます')
  const planes=[],radius=verts.reduce((m,p)=>Math.max(m,Math.hypot(...p)),0),eps=radius*1e-6
  for(const face of faces){
    const [a,b,c]=face.map(i=>verts[i])
    let normal=unit(cross(sub(b,a),sub(c,a))),h=dot(a,normal)
    if(!Number.isFinite(h)||face.some(i=>Math.abs(dot(verts[i],normal)-h)>eps))throw Error('非平面または縮退した面があります')
    let low=0,high=0
    for(const p of verts){const d=dot(p,normal)-h;low=Math.min(low,d);high=Math.max(high,d)}
    if(low< -eps&&high>eps)throw Error('凹形状や穴のある形状は変換できません')
    if(high>eps){normal=normal.map(v=>-v);h=-h}
    if(!planes.some(([n,d])=>Math.hypot(...sub(n,normal))<1e-6&&Math.abs(d-h)<eps))planes.push([normal,h])
    if(planes.length>64)throw Error('平面は64枚までです')
  }
  if(planes.length<4)throw Error('体積がありません')
  function combine(arr){
    if(arr.length===1)return ['plane',['normal',...arr[0][0].map(String)],['distance',String(arr[0][1])]]
    const mid=arr.length>>1
    return ['intersection',combine(arr.slice(0,mid)),combine(arr.slice(mid))]
  }
  return {sdf:['sdf',combine(planes)],bound:['radius',String(radius*1.03)]}
}

function evaluator(node){
  const op=node[0],v=(key,def)=>field(node,key)?.slice(1).map(Number)??def
  const minus=(a,b)=>a.map((x,i)=>x-b[i])
  if(['union','intersection','subtract','smooth-union','smooth-subtract'].includes(op)){
    const a=evaluator(node.at(-2)),b=evaluator(node.at(-1)),k=v('k',[0])[0]
    const sm=(x,y)=>Math.min(x,y)-Math.max(k-Math.abs(x-y),0)**2/(4*k)
    return p=>{
      const x=a(p),y=b(p)
      if(op==='union')return Math.min(x,y)
      if(op==='intersection')return Math.max(x,y)
      if(op==='subtract')return Math.max(x,-y)
      return op==='smooth-union'?sm(x,y):-sm(-x,y)
    }
  }
  if(['translate','mirror','scale','rotate','rotate-mat'].includes(op)){
    const child=evaluator(node.at(-1))
    if(op==='translate'){const t=v('t');return p=>child(minus(p,t))}
    if(op==='mirror'){const n=unit(v('normal'));return p=>child(p.map((x,i)=>x-2*Math.max(0,dot(p,n))*n[i]))}
    if(op==='scale'){const s=v('s')[0];return p=>s*child(p.map(x=>x/s))}
    let m
    if(op==='rotate-mat')m=node.slice(1,10).map(Number)
    else{
      const [x,y,z]=v('deg').map(n=>n*Math.PI/180)
      const [a,b,c]=[x,y,z].map(Math.cos),[i,j,k]=[x,y,z].map(Math.sin)
      m=[c*b,c*j*i-k*a,c*j*a+k*i,k*b,k*j*i+c*a,k*j*a-c*i,-j,b*i,b*a]
    }
    return p=>child([0,1,2].map(i=>m[i]*p[0]+m[i+3]*p[1]+m[i+6]*p[2]))
  }
  if(op==='plane'){const n=unit(v('normal')),h=v('distance')[0];return p=>dot(n,p)-h}
  const center=v('center',[0,0,0]),r=v('radius',[0])[0],axes=v('radii'),half=v('half')
  if(op==='sphere')return p=>Math.hypot(...minus(p,center))-r
  if(op==='ellipsoid')return p=>(Math.hypot(...minus(p,center).map((x,i)=>x/axes[i]))-1)*Math.min(...axes)
  if(op==='box')return p=>{const q=minus(p,center).map((x,i)=>Math.abs(x)-half[i]);return Math.hypot(...q.map(x=>Math.max(0,x)))+Math.min(0,Math.max(...q))}
  if(op==='torus'){
    const major=v('major')[0],minor=v('minor')[0]
    return p=>{const [x,y,z]=minus(p,center);return Math.hypot(Math.hypot(x,z)-major,y)-minor}
  }
  if(op==='capsule'){
    const a=v('a'),d=minus(v('b'),a)
    return p=>{const q=minus(p,a),h=Math.max(0,Math.min(1,dot(q,d)/Math.max(1e-20,dot(d,d))));return Math.hypot(...q.map((x,i)=>x-h*d[i]))-r}
  }
  throw Error('未対応の形状 '+op)
}

function triangulateSdf(node,bound,N=48){
  const fn=evaluator(node),sample=([x,y,z])=>fn([-x,z,-y])
  // Tighten the sampling region with a coarse pass, retaining a two-cell margin.
  let lo=[bound,bound,bound],hi=lo.map(x=>-x)
  const h=bound/16
  for(let i=-16;i<=16;i++)for(let j=-16;j<=16;j++)for(let k=-16;k<=16;k++){
    const p=[i*h,j*h,k*h]
    if(sample(p)<=h*1.2)p.forEach((x,t)=>{lo[t]=Math.min(lo[t],x-2*h);hi[t]=Math.max(hi[t],x+2*h)})
  }
  const stride=N+1,layer=stride*stride,steps=hi.map((x,i)=>(x-lo[i])/N)
  const pos=i=>[i%stride,Math.floor(i/stride)%stride,Math.floor(i/layer)].map((v,j)=>lo[j]+steps[j]*v)
  const value=new Float64Array(layer*stride)
  for(let i=0;i<value.length;i++){
    const v=sample(pos(i))
    if(!Number.isFinite(v))throw Error('不正な距離場')
    if(v<0&&[i%stride,Math.floor(i/stride)%stride,Math.floor(i/layer)].some(k=>k===0||k===N))throw Error('境界を超えています。radius を増やしてください')
    value[i]=Math.abs(v)<1e-8?1e-8:v
  }
  const cache=new Map(),verts=[],faces=[]
  function edge(a,b){
    const key=Math.min(a,b)*value.length+Math.max(a,b)
    if(!cache.has(key)){
      const t=value[a]/(value[a]-value[b]),q=pos(b)
      cache.set(key,verts.push(pos(a).map((x,i)=>x+(q[i]-x)*t)))
    }
    return cache.get(key)
  }
  function tri(a,b,c,out){
    const u=verts[a-1],n=cross(sub(verts[b-1],u),sub(verts[c-1],u))
    faces.push(dot(n,out)>0?[a,b,c]:[a,c,b])
  }
  const offsets=[0,1,stride,stride+1,layer,layer+1,layer+stride,layer+stride+1]
  for(let z=0;z<N;z++)for(let y=0;y<N;y++)for(let x=0;x<N;x++){
    const q=offsets.map(k=>k+x+y*stride+z*layer)
    if(q.every(i=>value[i]>0)||q.every(i=>value[i]<0))continue
    for(const [j,k] of [[1,3],[3,2],[2,6],[6,4],[4,5],[5,1]]){
      const a=[],b=[]
      for(const i of [q[0],q[j],q[k],q[7]])(value[i]<0?a:b).push(i)
      if(!a.length||!b.length)continue
      const out=sub(pos(b[0]),pos(a[0]))
      if(a.length===2){
        const v=edge(a[0],b[0]),w=edge(a[0],b[1]),r=edge(a[1],b[1]),s=edge(a[1],b[0])
        tri(v,w,r,out);tri(v,r,s,out)
      }else{
        const [one,many]=a.length===1?[a,b]:[b,a]
        tri(...many.map(i=>edge(one[0],i)),out)
      }
    }
  }
  if(!faces.length)throw Error('表面を検出できません。境界と形状の寸法を確認してください')
  return ['o solid','sm 1',...verts.map(v=>'v '+v.join(' ')),...faces.map(f=>'f '+f.join(' '))].join('\n')+'\n'
}

function conversionUI(box,x){
  if(field(x,'mesh'))button(box,'凸 OBJ → SDF',()=>{
    try{
      const {sdf,bound}=convexSdf(assets[field(x,'mesh')[1]])
      edit(()=>{
        x.splice(x.indexOf(field(x,'mesh')),1,sdf,bound)
        if(!field(x,'material')){
          const mat=tree.find(a=>a[0]==='material')
          if(!mat)tree.push(['material','neutral',['color','.6','.6','.6'],['metallic','0'],['roughness','.5']])
          x.push(['material',mat?.[1]??'neutral'])
        }
      })
    }catch(e){fail(e)}
  })
  if(field(x,'sdf'))button(box,'SDF → OBJ',()=>{
    try{
      const raw=triangulateSdf(field(x,'sdf')[1],values(x,'radius',[9])[0])
      let n=1;while(Object.hasOwn(assets,'surface'+n+'.obj'))n++
      const name='surface'+n+'.obj'
      edit(()=>{
        assets[name]=raw
        x.splice(x.indexOf(field(x,'sdf')),1,['mesh',name])
        if(field(x,'radius'))x.splice(x.indexOf(field(x,'radius')),1)
      })
    }catch(e){fail(e)}
  })
}

function hierarchyUI(box,x){
  const groups=tree.filter(a=>a[0]==='group')
  const parent=groups.find(a=>field(a,'children').slice(1).includes(x[1]))
  const excluded=new Set([x[1]])
  for(let i=0;i<groups.length;i++)for(const group of groups)
    if(excluded.has(group[1]))for(const child of field(group,'children').slice(1))excluded.add(child)
  add(box,'label','親グループ（ローカル座標を保持）')
  const s=add(box,'select')
  s.add(new Option('ルート',''))
  for(const group of groups)if(!excluded.has(group[1]))s.add(new Option(group[1],group[1]))
  s.value=parent?.[1]??''
  s.onchange=()=>edit(()=>{
    if(parent){
      const children=field(parent,'children')
      children.splice(children.lastIndexOf(x[1]),1)
    }
    if(s.value)field(groups.find(g=>g[1]===s.value),'children').push(x[1])
  })
  button(box,'グループ化',()=>edit(()=>{
    const name=unique('group')
    if(parent){
      const children=field(parent,'children')
      children[children.lastIndexOf(x[1])]=name
    }
    tree.push(['group',name,['children',x[1]]]);selected=tree.length-1
  }))
}
