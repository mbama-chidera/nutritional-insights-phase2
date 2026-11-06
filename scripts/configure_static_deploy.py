"""Encrypt the SWA deployment token into GitHub Actions. Do not print secrets."""
import base64
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'.tools/azurecli'
sys.path.insert(0,str(TOOLS))
from nacl import public
from deploy_cloud import az

state=json.loads((ROOT/'docs/deployment.json').read_text())
secret=az('staticwebapp','secrets','list','--name',state['static_web_app'],'--resource-group',state['resource_group'])['properties']['apiKey']
env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GCM_INTERACTIVE':'never'}
result=subprocess.run([r'C:\Program Files\Git\cmd\git.exe','credential','fill'],input='protocol=https\nhost=github.com\n\n',text=True,capture_output=True,env=env,timeout=25)
credential=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
if not credential.get('password'):raise SystemExit('GitHub credential is unavailable')
headers={'Authorization':'Bearer '+credential['password'],'Accept':'application/vnd.github+json','User-Agent':'Nutritional-Insights-Phase2'}
base='https://api.github.com/repos/mbama-chidera/nutritional-insights-phase2/actions/secrets/'
with urllib.request.urlopen(urllib.request.Request(base+'public-key',headers=headers),timeout=30) as response:key=json.load(response)
encrypted=public.SealedBox(public.PublicKey(base64.b64decode(key['key']))).encrypt(secret.encode())
body=json.dumps({'encrypted_value':base64.b64encode(encrypted).decode(),'key_id':key['key_id']}).encode()
request=urllib.request.Request(base+'AZURE_STATIC_WEB_APPS_API_TOKEN',data=body,headers=headers,method='PUT')
with urllib.request.urlopen(request,timeout=30) as response:
    if response.status not in (201,204):raise RuntimeError('GitHub secret update failed')
print('SWA deployment token stored as an encrypted GitHub Actions secret; no token written to the repository.')
