import {viewport,flatten,fieldCode,triangles} from './live.js'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const {tree,assets}=JSON.parse(fs.readFileSync(0,'utf8'))
const draws=[]
let current,verts,compiles=0
const gl={
  VERTEX_SHADER:1,FRAGMENT_SHADER:2,
  isContextLost:()=>false,createProgram:()=>({}),createShader:k=>({k}),shaderSource:(s,src)=>s.src=src,
  attachShader:(p,s)=>p[s.k]=s.src,getProgramParameter:()=>true,getShaderParameter:()=>true,
  getUniformLocation:(_,k)=>k,createBuffer:()=>({}),compileShader:()=>compiles++,
  useProgram:p=>current={vs:p[1],fs:p[2],uniforms:{}},
  bindBuffer:(_,b)=>verts=b,bufferData:(_,v)=>verts.data=Array.from(v),
  drawArrays:(_,a,n)=>draws.push({...current,verts:current.vs.includes('coord;')?verts.data:null,n})
}
for(const k of ['uniform3fv','uniform4fv','uniform1f','uniform1i','uniformMatrix3fv'])
  gl[k]=(name,...v)=>current.uniforms[name]=[k,v.at(-1)]
for(const k of ['viewport','enable','disable','clearColor','clear','deleteShader','linkProgram','enableVertexAttribArray','disableVertexAttribArray','vertexAttribPointer'])gl[k]=()=>{}
const view=viewport({getContext:()=>gl,parentElement:{clientWidth:240,clientHeight:320}})
view.draw(tree,assets,-1)
const n=draws.length
assert.equal(n,flatten(tree).length)
assert(n>=4)
assert.equal(triangles(assets['plinth.obj']).length,108)
const first=compiles
tree.find(a=>a[0]==='camera')[1][1]='7'
view.draw(tree,assets,-1)
assert.equal(first,compiles)
const obj=['object','test',['sdf',['smooth-union',['k','.2'],['sphere',['radius','1']],['box',['half','1','1','1']]]]]
const field=fieldCode(obj)
obj[2][1][2][1][1]='2'
assert.equal(field.src,fieldCode(obj).src)
assert.notDeepEqual(field.data,fieldCode(obj).data)
process.stdout.write(JSON.stringify(draws.slice(0,n)))
