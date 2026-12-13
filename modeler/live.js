// WebGL2 editor viewport. Numerical changes update uniforms, not shader source.
const get=(x,k)=>x.find(v=>Array.isArray(v)&&v[0]===k)
const val=(x,k,d=[])=>get(x,k)?.slice(1).map(Number)??d
const zero=[0,0,0],id=[1,0,0,0,1,0,0,0,1]
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0)
const times=(a,s)=>a.map(x=>x*s)
const add=(a,b)=>a.map((x,i)=>x+b[i])
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a]
const unit=a=>times(a,1/Math.hypot(...a))
const mul=(r,p)=>[0,1,2].map(i=>dot(r.slice(3*i,3*i+3),p))
const transpose=r=>r.map((_,i)=>r[3*(i%3)+Math.floor(i/3)])
function rot(deg){
  const [x,y,z]=deg.map(v=>v*Math.PI/180)
  const [a,b,c]=[x,y,z].map(Math.cos),[i,j,k]=[x,y,z].map(Math.sin)
  return [c*b,c*j*i-k*a,c*j*a+k*i,k*b,k*j*i+c*a,k*j*a-c*i,-j,b*i,b*a]
}
export function flatten(tree){
  const nodes=new Map(),children=new Set(),out=[]
  tree.forEach((x,i)=>{
    if(['object','instance','group'].includes(x[0]))nodes.set(x[1],{x,i})
    if(x[0]==='group')get(x,'children').slice(1).forEach(n=>children.add(n))
  })
  const visit=(name,p,r,s,depth)=>{
    if(depth>nodes.size||!nodes.has(name))throw Error('グループ参照エラー')
    const {x,i}=nodes.get(name)
    p=add(p,times(mul(r,val(x,'offset',zero)),s))
    const m=rot(val(x,'rotate',zero))
    r=[0,3,6].flatMap(j=>mul(transpose(m),r.slice(j,j+3)))
    s*=val(x,'scale',[1])[0]
    if(x[0]==='group')return get(x,'children').slice(1).forEach(n=>visit(n,p,r,s,depth+1))
    const obj=x[0]==='instance'?nodes.get(get(x,'source')[1]).x:x
    const material=(get(x,'material')??get(obj,'material'))?.[1]
    const mat=tree.find(t=>t[0]==='material'&&t[1]===material)??[]
    out.push({obj,i,p,r,s,color:val(mat,'color',[.5,.5,.5]),rough:val(mat,'roughness',[.5])[0],metal:val(mat,'metallic',[0])[0]})
  }
  for(const n of nodes.keys())if(!children.has(n))visit(n,zero,id,1,0)
  return out
}

export function triangles(raw){
  const v=[],buffer=[]
  for(const line of raw.split('\n')){
    const [op,...args]=line.split('#')[0].trim().split(/\s+/)
    if(op==='v')v.push(args.slice(0,3).map(Number))
    if(op==='f'){
      const face=args.map(token=>{const i=Number(token.split('/')[0]);return v[i<0?v.length+i:i-1]})
      for(let k=2;k<face.length;k++)buffer.push(...face[0],...face[k-1],...face[k])
    }
  }
  if(!buffer.length)throw Error('OBJ に面がありません')
  return new Float32Array(buffer)
}

export function fieldCode(obj){
  const data=[],body=[]
  function param(a){
    const i=data.length/4
    data.push(...a,...Array(4-a.length).fill(0))
    return 'u['+i+'].'+'xyzw'.slice(0,a.length)
  }
  const f=a=>param([a])
  function emit(expr,type='float'){
    const k='t'+body.length
    body.push(type+' '+k+'='+expr+';')
    return k
  }
  function shape(x,p){
    const op=x[0],last=x.at(-1),v=k=>param(val(x,k)),num=k=>f(val(x,k)[0])
    if(['union','intersection','subtract','smooth-union','smooth-subtract'].includes(op)){
      const a=shape(x.at(-2),p),b=shape(last,p)
      if(op==='union')return emit('min('+a+','+b+')')
      if(op==='intersection')return emit('max('+a+','+b+')')
      if(op==='subtract')return emit('max('+a+',-'+b+')')
      return emit((op==='smooth-union'?'sm(':'-sm(-')+a+','+b+','+num('k')+')')
    }
    if(op==='translate')return shape(last,emit(p+'-'+v('t'),'vec3'))
    if(op==='mirror')return shape(last,emit('mirrorP('+p+','+v('normal')+')','vec3'))
    if(op==='scale'){
      const s=num('s')
      return emit(s+'*'+shape(last,emit(p+'/'+s,'vec3')))
    }
    if(op==='rotate'||op==='rotate-mat'){
      const r=op==='rotate'?rot(val(x,'deg')):x.slice(1,10).map(Number)
      const cols=[0,3,6].map(i=>param(r.slice(i,i+3)))
      return shape(last,emit('mat3('+cols.join(',')+')*'+p,'vec3'))
    }
    if(op==='plane')return emit('dot('+p+',normalize('+v('normal')+'))-'+num('distance'))
    if(op==='capsule')return emit('capsule('+p+','+v('a')+','+v('b')+')-'+num('radius'))
    const q=emit(p+'-'+param(val(x,'center',zero)),'vec3')
    if(op==='sphere')return emit('length('+q+')-'+num('radius'))
    if(op==='ellipsoid')return emit('ellipsoid('+q+','+v('radii')+')')
    if(op==='box')return emit('boxD('+q+','+v('half')+')')
    if(op==='torus')return emit('length(vec2(length('+q+'.xz)-'+num('major')+','+q+'.y))-'+num('minor'))
    throw Error('未対応の形状 '+op)
  }
  const blob=get(obj,'blob')
  let result,radius,step=0
  if(blob){
    result=f(val(blob,'iso')[0]);radius=0;step=Infinity
    for(const b of blob.filter(v=>v[0]==='ball')){
      const pos=val(b,'pos'),axes=val(b,'scale'),ex=val(b,'super',[2,2,2])
      radius=Math.max(radius,Math.hypot(...pos)+Math.hypot(...axes))
      step=Math.min(step,Math.min(...axes)*.15)
      const q=emit('abs((p-'+param(pos)+')/'+param(axes)+')','vec3')
      const power=ex.every(n=>n===2)?'dot('+q+','+q+')':'dot(pow('+q+','+param(ex)+'),vec3(1.))'
      result=emit(result+'-'+f(val(b,'weight')[0])+'*wy('+power+')')
    }
  }else{
    radius=val(obj,'radius',[9])[0]
    result=shape(get(obj,'sdf')[1],emit('vec3(-p.x,p.z,-p.y)','vec3'))
  }
  if(!data.every(Number.isFinite)||!(radius>0))throw Error('形状パラメータを確認してください')
  return {data,radius,step,src:'uniform vec4 u['+data.length/4+'];\nfloat field(vec3 p){'+body.join('\n')+'return '+result+';}\n'}
}

const common=`#version 300 es
precision highp float;
uniform vec3 eye,front,rightV,upV,offsetV,tint;
uniform mat3 model;
uniform float zoom,sizeV,aspect,rough,metal,selected,pick;
uniform vec4 lights[8];
uniform vec3 powers[8];
uniform int countL;
`
const shade=`
out vec4 color;
void finish(vec3 pt,vec3 n){
  if(pick>0.){color=vec4(pick/255.,0,0,1);return;}
  vec3 view=normalize(eye-pt);
  if(dot(n,view)<0.)n=-n;
  vec3 c=tint*(.14+.24*max(0.,n.z));
  for(int i=0;i<countL;i++){
    vec3 d=lights[i].w>0.?lights[i].xyz-pt:-lights[i].xyz;
    vec3 l=normalize(d);
    float a=max(0.,dot(l,n));
    float expn=mix(150.,3.,rough);
    float spec=pow(max(dot(n,normalize(l+view)),0.),expn);
    c+=powers[i]*(a*(1.-.7*metal)*tint*.31+spec*mix(vec3(.22),tint,metal))/
        (lights[i].w>0.?max(.01,dot(d,d)):1.);
  }
  float rim=pow(1.-clamp(dot(n,view),0.,1.),3.);
  c+=rim*(mix(vec3(.11,.16,.2),vec3(.1,.85,.65),selected)+metal*tint);
  color=vec4(pow(c/(1.+c),vec3(.4545)),1.);
}`
export const meshVS=common+`
layout(location=0) in vec3 coord;
out vec3 world;
void main(){
  world=offsetV+model*coord*sizeV;
  vec3 delta=world-eye;
  float z=-dot(front,delta);
  gl_Position=vec4(dot(delta,rightV)*zoom/aspect,dot(delta,upV)*zoom,z-.02,z);
}`
export const meshFS=common+shade+`
in vec3 world;
void main(){finish(world,normalize(cross(dFdx(world),dFdy(world))));}`
export const quadVS=common+`
out vec2 uv;
void main(){
  uv=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
  gl_Position=vec4(uv,0.,1.);
}`
export const frag=src=>common+shade+`
in vec2 uv;
uniform float bound,stepV;
float sm(float a,float b,float k){float h=max(k-abs(a-b),0.);return min(a,b)-.25*h*h/k;}
vec3 mirrorP(vec3 p,vec3 n){n=normalize(n);return p-2.*n*max(0.,dot(p,n));}
float capsule(vec3 p,vec3 a,vec3 b){
 vec3 d=b-a;return length(p-a-d*clamp(dot(p-a,d)/max(dot(d,d),1e-12),0.,1.));
}
float ellipsoid(vec3 p,vec3 r){return (length(p/r)-1.)*min(r.x,min(r.y,r.z));}
float boxD(vec3 p,vec3 b){vec3 q=abs(p)-b;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.);}
float wy(float q){float h=max(0.,1.-q);return h*h*(1.-4./9.*q);}
`+src+`
void main(){
 vec3 rd=normalize(rightV*uv.x*aspect+upV*uv.y-front*zoom);
 vec3 o=transpose(model)*(eye-offsetV)/sizeV,d=transpose(model)*rd;
 float b=dot(o,d),h=b*b-dot(o,o)+bound*bound;
 if(h<0.)discard;
 float t=max(.01/sizeV,-b-sqrt(h)),endT=-b+sqrt(h);
 float a=field(o+t*d);
 bool found=false;
 for(int j=0;j<240;j++){
   if(t>endT)break;
   if(abs(a)<.0004){found=true;break;}
   float nextT=t+(stepV>0.?max(stepV,2.*sqrt(h)/235.):.93*abs(a));
   float v=field(o+d*nextT);
   if((v<0.)!=(a<0.)){
     for(int k=0;k<10;k++){
       float mid=.5*(nextT+t);
       if((field(o+d*mid)<0.)==(a<0.))t=mid;else nextT=mid;
     }
     found=true;break;
   }
   t=nextT;a=v;
 }
 if(!found)discard;
 vec3 p=o+t*d,e=vec3(.0008,0,0);
 vec3 n=vec3(field(p+e.xyy)-field(p-e.xyy),field(p+e.yxy)-field(p-e.yxy),field(p+e.yyx)-field(p-e.yyx));
 float z=-t*sizeV*dot(front,rd);
 if(z<.01)discard;
 gl_FragDepth=1.-.01/z;
 finish(eye+rd*t*sizeV,normalize(model*n));
}`

export function viewport(canvas){
  const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,preserveDrawingBuffer:true})
  if(!gl)return null
  const programs=new Map(),buffers=new Map()
  function program(v,f){
    if(programs.has(f))return programs.get(f)
    const p=gl.createProgram()
    for(const [kind,code] of [[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){
      const shader=gl.createShader(kind)
      gl.shaderSource(shader,code);gl.compileShader(shader)
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
      gl.attachShader(p,shader);gl.deleteShader(shader)
    }
    gl.linkProgram(p)
    if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p))
    if(programs.size>=48){const key=programs.keys().next().value;gl.deleteProgram(programs.get(key));programs.delete(key)}
    programs.set(f,p);return p
  }
  function draw(tree,assets,selected,picking=false,fast=false){
    if(gl.isContextLost())throw Error('WebGL context lost')
    const stage=canvas.parentElement
    const height=Math.max(4,Math.round(Math.min(stage.clientHeight,stage.clientWidth/.75,fast?384:960)/4)*4)
    if(canvas.height!==height||canvas.width!==height*.75){canvas.height=height;canvas.width=height*.75}
    gl.viewport(0,0,canvas.width,height);gl.enable(gl.DEPTH_TEST);gl.disable(gl.DITHER)
    if(picking)gl.clearColor(0,0,0,1);else gl.clearColor(.135,.161,.196,1)
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
    const c=get(tree,'camera'),eye=val(c,'from'),front=unit(add(eye,times(val(c,'at'),-1)))
    const rightV=unit(cross(val(c,'up'),front)),upV=cross(front,rightV)
    const lights=tree.filter(t=>t[0]==='light').slice(0,8)
    for(const {obj,i,p,r,s,color,rough,metal} of flatten(tree)){
      const file=get(obj,'mesh')?.[1],field=file?null:fieldCode(obj)
      const prog=file?program(meshVS,meshFS):program(quadVS,frag(field.src))
      gl.useProgram(prog)
      const loc=k=>gl.getUniformLocation(prog,k)
      for(const [k,v] of Object.entries({eye,front,rightV,upV,offsetV:p,tint:color}))gl.uniform3fv(loc(k),v)
      for(const [k,v] of Object.entries({aspect:.75,zoom:1/Math.tan(val(c,'fov')[0]*Math.PI/360),sizeV:s,metal,rough,selected:+(i===selected),pick:picking?i:0}))gl.uniform1f(loc(k),v)
      gl.uniformMatrix3fv(loc('model'),false,transpose(r))
      gl.uniform1i(loc('countL'),lights.length)
      lights.forEach((l,k)=>{
        const point=!!get(l,'position')
        gl.uniform4fv(loc('lights['+k+']'),[...val(l,point?'position':'direction'),+point])
        gl.uniform3fv(loc('powers['+k+']'),times(val(l,'color'),val(l,'intensity')[0]))
      })
      if(file){
        const raw=assets[file]
        let buf=buffers.get(file)
        if(!buf||buf.raw!==raw){
          const vertices=triangles(raw)
          if(buf)gl.deleteBuffer(buf.handle)
          buf={raw,handle:gl.createBuffer(),count:vertices.length/3}
          buffers.set(file,buf);gl.bindBuffer(gl.ARRAY_BUFFER,buf.handle)
          gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW)
        }
        gl.bindBuffer(gl.ARRAY_BUFFER,buf.handle);gl.enableVertexAttribArray(0)
        gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);gl.drawArrays(gl.TRIANGLES,0,buf.count)
        gl.disableVertexAttribArray(0)
      }else{
        gl.uniform4fv(loc('u[0]'),field.data)
        gl.uniform1f(loc('bound'),field.radius);gl.uniform1f(loc('stepV'),field.step)
        gl.drawArrays(gl.TRIANGLES,0,3)
      }
    }
    for(const [key,b] of buffers)if(!Object.hasOwn(assets,key)){gl.deleteBuffer(b.handle);buffers.delete(key)}
  }
  function pick(tree,assets,x,y){
    const b=canvas.getBoundingClientRect(),s=Math.min(b.width/canvas.width,b.height/canvas.height)
    const u=Math.floor((x-b.left-b.width/2)/s+canvas.width/2),v=Math.floor((b.bottom-y-b.height/2)/s+canvas.height/2)
    if(u<0||v<0||u>=canvas.width||v>=canvas.height)return 0
    draw(tree,assets,0,true)
    const px=new Uint8Array(4)
    gl.readPixels(u,v,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px)
    return px[0]
  }
  return {draw,pick}
}
