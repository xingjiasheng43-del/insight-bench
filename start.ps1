param(
  [int]$Port = 8000,
  [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$VenvPy = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path (Join-Path $FrontendDir "dist\index.html"))) {
  Write-Host "[1/2] 首次运行：正在编译前端静态资源..." -ForegroundColor Cyan
  Push-Location $FrontendDir
  npm install
  npm run build
  Pop-Location
}

if (-not (Test-Path $VenvPy)) {
  Write-Host "[1/2] 正在初始化 Python 3.12 虚拟环境..." -ForegroundColor Cyan
  Push-Location $BackendDir
  uv venv --python 3.12 .venv
  uv pip install --python .venv\Scripts\python.exe -r requirements.txt
  Pop-Location
}

Write-Host "[2/2] 启动「循证洞察台 · InsightBench」单端口全栈服务 -> http://127.0.0.1:$Port" -ForegroundColor Green
if (-not $NoBrowser) {
  Start-Process "http://127.0.0.1:$Port"
}
Push-Location $BackendDir
& $VenvPy -m uvicorn app.main:app --host 0.0.0.0 --port $Port
Pop-Location
