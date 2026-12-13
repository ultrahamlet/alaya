// Standalone preview: use bundled examples or files explicitly selected by the user.
function readText(source){
  const stack=[[]]
  for(const token of source.match(/"(?:\\.|[^"\\])*"|;[^\n]*|[()]|[^\s();"]+|"/g)??[]){
    if(token.startsWith(';'))continue
    if(token==='('){const a=[];stack.at(-1).push(a);stack.push(a)}
    else if(token===')'){if(stack.length===1)throw Error('余分な閉じ括弧');stack.pop()}
    else stack.at(-1).push(token.startsWith('"')?JSON.parse(token):token)
  }
  const root=stack[0][0]
  if(stack.length!==1||stack[0].length!==1||root?.[0]!=='scene'||!['0.2','0.3'].includes(root[1]?.[1]))
    throw Error('Alaya v0.2 または v0.3 のシーンを指定してください')
  return root
}
function storeZip(files){
  const parts=[],central=[],encoder=new TextEncoder()
  let offset=0,size=0
  function bytes(...values){
    const out=[]
    for(const [n,v] of values)for(let i=0;i<n;i++)out.push(v>>>(8*i)&255)
    return new Uint8Array(out)
  }
  for(const [file,text] of Object.entries(files)){
    const name=encoder.encode(file),body=encoder.encode(text)
    let crc=-1
    for(const b of body){
      crc^=b
      for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0)
    }
    const base=[[2,20],[2,2048],[2,0],[2,0],[2,33],[4,~crc],[4,body.length],[4,body.length],[2,name.length],[2,0]]
    const local=bytes([4,0x04034b50],...base)
    const dir=bytes([4,0x02014b50],[2,20],...base,[2,0],[2,0],[2,0],[4,0],[4,offset])
    parts.push(local,name,body);central.push(dir,name)
    offset+=local.length+name.length+body.length;size+=dir.length+name.length
  }
  const count=central.length/2
  return new Blob([...parts,...central,bytes([4,0x06054b50],[4,0],[2,count],[2,count],[4,size],[4,offset],[2,0])],{type:'application/zip'})
}
async function localRequest(action,source=text(),files=assets){
  const tree=readText(source),used={}
  for(const obj of tree.filter(x=>x[0]==='object')){
    const name=field(obj,'mesh')?.[1]
    if(!name)continue
    if(!/^[^/\\]+\.obj$/i.test(name))throw Error('同じ階層のOBJを指定してください')
    used[name]=files[name]??bundled.models[name]
    if(typeof used[name]!=='string')throw Error('OBJ がありません '+name)
  }
  if(action==='save')return storeZip({'Scene.alaya':source,...used})
  if(action!=='open')throw Error('CPU 描画には ./alaya modeler を使ってください')
  for(const {obj} of gpu.flatten(tree))if(!field(obj,'mesh'))gpu.fieldCode(obj)
  return {tree,assets:used}
}
