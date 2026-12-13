// Isolate each transaction in a new Sculta session. The module stays warm.
const engineReady=loadSculta(Uint8Array.from(atob(binary),x=>x.charCodeAt(0)))
export async function solid({code,input}){
  const engine=await engineReady
  const session=engine.createSession()
  try{
    if(input)session.insertAsset('input.obj',new TextEncoder().encode(input))
    const report=session.eval(code,{strict:true})
    if(report.boolean_approximate!==false)throw Error('近似ブーリアンが必要です。寸法を変更してください。')
    const raw=new TextDecoder().decode(session.exportSceneBytes('obj'))
    if(!/^f /m.test(raw))throw Error('面のない形状です')
    return raw
  }finally{session.free()}
}
if(typeof self!=='undefined')self.onmessage=async e=>{
  try{self.postMessage({raw:await solid(e.data)})}
  catch(err){self.postMessage({error:err.message})}
}
