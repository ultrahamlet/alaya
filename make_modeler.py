"""Package the WebGL editor as a self-contained, offline HTML file."""
import json
from modeler.sculta import worker
from pathlib import Path
root=Path(__file__).resolve().parent
def read(file):
    return (root/'modeler'/file).read_text()
html=read('index.html').replace('<link rel="stylesheet" href="/style.css">','<style>'+read('style.css')+'</style>')
html=html.replace('<button id="preview">','<button hidden id="preview">').replace('class="accent" id="render"','hidden id="render"').replace('<b>Modeler</b>','<b>Modeler · WebGL</b>')
html=html.replace('<select id="backend"','<select hidden id="backend"')
data={k:(root/'examples'/(k+'.alaya')).read_text() for k in ['Fusion','Studio','Radio']}
data['models']={p.name:p.read_text() for p in (root/'examples').glob('*.obj')}
app=read('app.js').replace("import {serializePretty} from '/sexpr.js'",'const serializePretty=null')
app=app.replace("await import('/live.js')",'gpu').replace("await (await fetch('/'+name)).text()","bundled[$('sample').value]")
app=app[:app.index('async function request(')]+'const request=localRequest\n'+app[app.index('let live=null'):]
app=app.replace('timer=setTimeout(()=>paint(false),370)',"say('WebGL2 を有効にしてください',true)").replace('timer=setTimeout(()=>paint(false),500)','')
app=app.replace('sample().catch(fail)\n','')+'\nsample().catch(fail)\n'
script='const embeddedWorker='+json.dumps(worker())+';\nconst bundled='+json.dumps(data)+';\nconst gpu=(()=>{\n'+read('live.js').replace('export ','')+'\nreturn {viewport,flatten,fieldCode}})();\n'+read('offline.js')+'\n'+app+'\n'+read('solid.js')+'\n'+read('convert.js')
html=html.replace('<script type="module" src="/app.js"></script>','<script type="module">\n'+script.replace('</script','<\\/script')+'</script>')
target=root/'build/AlayaModeler.html'
target.parent.mkdir(exist_ok=True)
target.write_text(html)
print(target)
