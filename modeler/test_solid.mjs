import fs from 'node:fs'
import assert from 'node:assert/strict'
import {triangles,fieldCode} from './live.js'
const html=fs.readFileSync('build/AlayaModeler.html','utf8')
const payload=JSON.parse(html.split('const embeddedWorker=')[1].split(';\nconst bundled=')[0])
const {solid}=await import('data:text/javascript;base64,'+Buffer.from(payload).toString('base64'))
const lib=fs.readFileSync('modeler/solid.js','utf8')+'\n'+fs.readFileSync('modeler/convert.js','utf8')
const util=fs.readFileSync('modeler/app.js','utf8')
const helpers=util.split('const sub=').at(-1).split('function handles')[0]
const src='const field=(x,k)=>x.find(v=>Array.isArray(v)&&v[0]===k);const sub='+helpers+lib+'\nexport {pack,unpack,presets,convexSdf,triangulateSdf,evaluator}'
const {pack,unpack,presets,convexSdf,triangulateSdf,evaluator}=await import('data:text/javascript;base64,'+Buffer.from(src).toString('base64'))
for(const [name,expr] of Object.entries(presets)){
  const recipe={input:'',code:'part = '+expr}
  const raw=await solid(recipe)
  assert(triangles(raw).length>0)
  const restored=unpack(pack(recipe,raw))
  assert.deepEqual(recipe,restored)
  assert.equal(raw,await solid(restored))
  console.log(name,triangles(raw).length/9)
}
const input=fs.readFileSync('examples/plinth.obj','utf8')
const cut=await solid({code:'part = load("input.obj",yup=false) | cut(cyl(0.5,2))',input})
assert.throws(()=>convexSdf(cut))
const {sdf,bound}=convexSdf(input)
const evalD=evaluator(sdf[1])
assert(evalD([0,0,0])<0 && evalD([0,1,0])>0)
assert(fieldCode(['object','converted',sdf,bound]).src.includes('normalize'))
const raw=triangulateSdf(['sphere',['radius','1']],1.1,24)
assert(triangles(raw).length>100)
const edges=new Map()
for(const l of raw.split('\n').filter(l=>l.startsWith('f '))){
 const ids=l.split(' ').slice(1)
 ids.forEach((a,i)=>{const k=[a,ids[(i+1)%3]].sort().join('/');edges.set(k,(edges.get(k)||0)+1)})
}
assert([...edges.values()].every(n=>n===2))
fs.writeFileSync('build/converted.alaya','(scene (version 0.3) (render (height 200)(spp 4)(depth 1)) (camera (from 3 6 5)(at 0 0 0)(up 0 0 1)(fov 55))(light "sun" (direction 0 0 -1)(color 1 1 1)(intensity 3))(material "m" (color .2 .5 .2)(metallic .1)(roughness .3))(object "converted" (material "m")(offset 0 0 .26) '+[sdf,bound].map(function flat(x){return Array.isArray(x)?'('+x.map(flat).join(' ')+')':x}).join(' ')+'))')
console.log('PASS embedded WASM, editable history, OBJ import, convex check, SDF and watertight sphere')
