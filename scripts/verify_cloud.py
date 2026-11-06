"""Verify actual Azure responses; never substitutes local data for failed cloud calls."""
import json
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
state=json.loads((ROOT/'docs/deployment.json').read_text())
def get(path):
    request=urllib.request.Request(state['function_url']+path,headers={'Origin':state['dashboard_url']})
    with urllib.request.urlopen(request,timeout=90) as response:
        assert response.status==200
        assert response.headers.get('Access-Control-Allow-Origin')==state['dashboard_url'],'Dashboard origin is not allowed by CORS'
        return json.load(response)

all_data=get('/api/insights')
assert all_data['summary']['total_recipes']==7806
assert all_data['summary']['diet_count']==5
assert len(all_data['charts']['averages'])==5
assert len(all_data['charts']['top_protein'])==25
assert sum(d['count'] for d in all_data['charts']['distribution'])==7806
assert all_data['metadata']['source']=='Azure Blob Storage'
assert all_data['metadata']['download_bytes']==703100
keto=get('/api/insights?diet=keto&page=2')
assert keto['summary']['matching_recipes']==1512
assert keto['pagination']['page']==2
assert all(r['diet']=='keto' for r in keto['recipes'])
assert abs(keto['charts']['averages'][0]['protein']-101.266508)<.00001
no_results=get('/api/insights?search=__nonexistent__')
assert no_results['summary']['matching_recipes']==0
assert no_results['recipes']==[]
output=ROOT/'docs/cloud-verification.json'
output.write_text(json.dumps({'status':'passed','function_url':state['function_url'],'dashboard_url':state['dashboard_url'],'metadata':all_data['metadata'],'total_recipes':7806,'keto_recipes':1512,'checks':['private Blob download','all diets and four chart datasets','diet filter','pagination','empty results','CORS origin']},indent=2))
print(output.read_text())
