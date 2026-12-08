param([int]$Port = 8080)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw '请先创建 .venv 并安装 requirements.lock.txt。详见 README。' }
if (-not (Test-Path (Join-Path $root 'web\dist\index.html'))) { throw '前端尚未构建。请在 web 目录执行 npm ci 和 npm run build。' }
Push-Location $root
try { & $python -m uvicorn api.app.main:app --host 127.0.0.1 --port $Port } finally { Pop-Location }
