$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
  & .\.venv\Scripts\python.exe -m pytest api/tests -q
  if ($LASTEXITCODE) { throw '后端测试失败' }
  Push-Location web
  try {
    npm run typecheck
    if ($LASTEXITCODE) { throw '类型检查失败' }
    npm run test
    if ($LASTEXITCODE) { throw '前端测试失败' }
    npm run build
    if ($LASTEXITCODE) { throw '前端构建失败' }
  } finally { Pop-Location }
} finally { Pop-Location }
