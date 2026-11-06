# Project-local Azure CLI installation; no credentials belong in this script.
$phaseRoot = Split-Path -Parent $PSScriptRoot
$azureToolRoot = Join-Path $phaseRoot '.tools\azurecli'
$env:PYTHONPATH = "$azureToolRoot;$azureToolRoot\win32;$azureToolRoot\win32\lib;$azureToolRoot\pywin32_system32"
$runtimePython = 'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1026-487-0_26.1026.487.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe'
& $runtimePython -m azure.cli @args
exit $LASTEXITCODE
