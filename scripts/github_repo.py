"""Use the existing Git Credential Manager sign-in without printing tokens."""
import json
import os
import subprocess
import urllib.error
import urllib.request

env={**os.environ,"GIT_TERMINAL_PROMPT":"0","GCM_INTERACTIVE":"never"}
result=subprocess.run([r"C:\Program Files\Git\cmd\git.exe","credential","fill"],input="protocol=https\nhost=github.com\n\n",text=True,capture_output=True,env=env,timeout=25)
credential=dict(line.split("=",1) for line in result.stdout.splitlines() if "=" in line)
if not credential.get("password"):
    raise SystemExit("No existing GitHub credential is available; browser sign-in is needed.")
headers={"Authorization":"Bearer "+credential["password"],"Accept":"application/vnd.github+json","User-Agent":"Nutritional-Insights-Phase2"}
def request(path,data=None):
    payload=None if data is None else json.dumps(data).encode()
    req=urllib.request.Request("https://api.github.com"+path,data=payload,headers=headers)
    with urllib.request.urlopen(req,timeout=30) as response:return json.load(response)
user=request("/user")
if user["login"]!="mbama-chidera":raise SystemExit("Existing Git credential belongs to another account; no changes made.")
try:
    repo=request("/repos/mbama-chidera/nutritional-insights-phase2")
except urllib.error.HTTPError as exc:
    if exc.code!=404:raise
    repo=request("/user/repos",{"name":"nutritional-insights-phase2","private":True,"description":"Azure Functions and Blob Storage nutritional dashboard for Cloud Computing Phase 2"})
print(json.dumps({"repository":repo["html_url"],"private":repo["private"]}))
