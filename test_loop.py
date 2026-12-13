"""Scripted model replies, real stdio MCP, CPU rendering and ZIP export."""
from agent import run_agent
import json
from pathlib import Path

actions=iter(['scene_create','scene_read','scene_edit','scene_render','scene_export'])
def scripted(path,body):
    name=next(actions)
    latest=body['messages'][-1]['content']
    if name=='scene_create':args=dict(template='Radio')
    else:
        if name=='scene_export':
            assert latest[1]['image_url']['url'].startswith('data:image/png;base64,')
            latest=latest[0]['text']
            assert json.loads(latest)['backend']=='cpu'
        args=dict(id=json.loads(latest)['id'])
    if name=='scene_edit':args['changes']=[dict(target='enamel',field='color',values=[.8,.1,.2])]
    if name=='scene_render':args.update(height=128,spp=1,backend='cuda')
    raw=json.dumps(dict(name='alaya_'+name,arguments=args))
    return dict(choices=[dict(message=dict(content=raw))])

assert Path(run_agent('red radio','scripted',scripted,True)['zip']).is_file()
