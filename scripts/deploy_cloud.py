"""Resumable Azure provisioning. Keys remain in memory, never in frontend files."""
import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'.tools/azurecli'
sys.path.insert(0,str(ROOT/'.deps'))
from azure.storage.blob import BlobServiceClient, ContentSettings
from azure.core.exceptions import ResourceExistsError

ENV={**os.environ,'PYTHONPATH':os.pathsep.join(str(TOOLS/p) for p in ['.','win32','win32/lib','pywin32_system32'])}
def az(*args):
    result=subprocess.run([sys.executable,'-m','azure.cli',*args,'--only-show-errors','--output','json'],env=ENV,capture_output=True,text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout) if result.stdout.strip() else None

def exists(kind,name,group):
    try:return az(kind,'show','--name',name,'--resource-group',group)
    except RuntimeError as exc:
        if any(term in str(exc) for term in ['ResourceNotFound','could not be found','not found']):return None
        raise

def main():
    account=az('account','show')
    suffix=account['id'].split('-')[0]
    group='diet-analysis-phase2-rg';location='canadacentral'
    storage_name='dietp2'+suffix
    function_name='diet-insights-phase2-'+suffix
    static_name='diet-dashboard-phase2-'+suffix
    state={'subscription_id':account['id'],'resource_group':group,'location':location,'storage_account':storage_name,'function_app':function_name,'static_web_app':static_name,'repository':'https://github.com/mbama-chidera/nutritional-insights-phase2'}
    def save(): (ROOT/'docs/deployment.json').write_text(json.dumps(state,indent=2))
    save()
    print('Creating project resource group',flush=True)
    az('group','create','--name',group,'--location',location,'--tags','project=nutritional-insights','phase=2')
    print('Creating private dataset storage',flush=True)
    store=None
    try:store=az('storage','account','show','--name',storage_name,'--resource-group',group)
    except RuntimeError as exc:
        if 'ResourceNotFound' not in str(exc):raise
    if store is None:
        store=az('storage','account','create','--name',storage_name,'--resource-group',group,'--location',location,'--sku','Standard_LRS','--kind','StorageV2','--allow-blob-public-access','false','--https-only','true','--min-tls-version','TLS1_2')
    keys=az('storage','account','keys','list','--account-name',storage_name,'--resource-group',group)
    client=BlobServiceClient(f'https://{storage_name}.blob.core.windows.net',credential=keys[0]['value'])
    container=client.get_container_client('datasets')
    try:container.create_container()
    except ResourceExistsError:pass
    raw=(ROOT/'phase1/All_Diets.csv').read_bytes()
    container.upload_blob('All_Diets.csv',raw,overwrite=True,content_settings=ContentSettings(content_type='text/csv'))
    state['dataset_sha256']=hashlib.sha256(raw).hexdigest();state['dataset_bytes']=len(raw);save()
    print('Dataset uploaded; creating consumption Function App',flush=True)
    app=exists('functionapp',function_name,group)
    if app is None:
        app=az('functionapp','create','--resource-group',group,'--name',function_name,'--storage-account',storage_name,'--flexconsumption-location',location,'--runtime','python','--runtime-version','3.12','--instance-memory','512','--maximum-instance-count','40','--assign-identity','[system]','--disable-app-insights','true')
    identity=az('functionapp','identity','show','--name',function_name,'--resource-group',group)
    scope=store['id']+'/blobServices/default/containers/datasets'
    assignments=az('role','assignment','list','--scope',scope,'--fill-principal-name','false','--fill-role-definition-name','false')
    if not any(a['principalId']==identity['principalId'] and a['roleDefinitionId'].endswith('2a2b9908-6ea1-4ae2-8e65-a410df84e7d1') for a in assignments):
        az('role','assignment','create','--assignee-object-id',identity['principalId'],'--assignee-principal-type','ServicePrincipal','--role','Storage Blob Data Reader','--scope',scope)
    az('functionapp','config','appsettings','set','--name',function_name,'--resource-group',group,'--settings',f'DATA_STORAGE_ACCOUNT_URL=https://{storage_name}.blob.core.windows.net','DATA_CONTAINER=datasets','DATA_BLOB=All_Diets.csv')
    app=az('functionapp','show','--name',function_name,'--resource-group',group)
    host=app.get('defaultHostName') or app.get('properties',{}).get('defaultHostName')
    if not host:raise RuntimeError('Function hostname is not available yet; rerun provisioning when ready')
    state['function_url']='https://'+host;save()
    print('Deploying Python function with remote Linux build',flush=True)
    package=ROOT/'deploy.zip'
    with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED) as archive:
        for name in ['function_app.py','analysis.py','host.json','requirements.txt']:
            archive.write(ROOT/'backend'/name,name)
    az('functionapp','deployment','source','config-zip','--name',function_name,'--resource-group',group,'--src',str(package),'--build-remote','true')
    print('Creating Free-tier Static Web App',flush=True)
    static=exists('staticwebapp',static_name,group)
    if static is None:
        static=az('staticwebapp','create','--name',static_name,'--resource-group',group,'--location','centralus','--sku','Free')
    host=static.get('defaultHostname') or static.get('properties',{}).get('defaultHostname')
    if not host:raise RuntimeError('Static Web App hostname is not available yet')
    state['dashboard_url']='https://'+host;save()
    az('functionapp','cors','add','--name',function_name,'--resource-group',group,'--allowed-origins',state['dashboard_url'])
    (ROOT/'frontend/config.js').write_text('// Public endpoint only; storage credentials stay in Azure.\nwindow.APP_CONFIG = '+json.dumps({'apiBaseUrl':state['function_url']})+';\n')
    print(json.dumps(state,indent=2),flush=True)

if __name__=='__main__':main()
