import fs from 'node:fs'
import assert from 'node:assert/strict'
const html=fs.readFileSync('build/AlayaModeler.html','utf8')
const src=html.split('<script type="module">')[1].split('</script>')[0]
const prefix=fs.readFileSync('modeler/test.mjs','utf8').split('class El')[1].split('let js=')[0]
const env='class El'+prefix
const assertions=`
await sample()
if(tree[1][1]!=='0.3')throw Error('scene')
$('sphere').click()
$('undo').click()
const archive=await request('save')
globalThis.saved=await archive.arrayBuffer()
$('sample').value='Studio'
await sample()
if(tree[1][1]!=='0.2')throw Error('switch')
$('sample').value='Radio'
await sample()
if(!unpack(assets['radio-strap.obj']).code.includes('sweep('))throw Error('recipe lost')
globalThis.radio=await (await request('save')).arrayBuffer()
clearTimeout(timer)
`
await import('data:text/javascript;base64,'+Buffer.from(env+src+assertions).toString('base64'))
assert(globalThis.saved)
fs.writeFileSync('build/Radio.zip',Buffer.from(globalThis.radio))
fs.writeFileSync('build/webgl-test.zip',Buffer.from(globalThis.saved))
console.log('PASS offline module initialization, load, edit, undo, switch and ZIP')
