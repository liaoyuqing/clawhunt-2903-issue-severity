# 一键校验：数据与文档一致性 + 全量单元测试。
# 用法：powershell -ExecutionPolicy Bypass -File scripts\check.ps1
param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    Write-Host "[1/2] 校验策略数据与文档 ..." -ForegroundColor Cyan
    & $Python tools\validate.py
    if ($LASTEXITCODE -ne 0) {
        Write-Host "校验失败，退出码 $LASTEXITCODE" -ForegroundColor Red
        exit 1
    }

    Write-Host "[2/2] 运行单元测试 ..." -ForegroundColor Cyan
    & $Python -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) {
        Write-Host "测试失败，退出码 $LASTEXITCODE" -ForegroundColor Red
        exit 1
    }

    Write-Host "全部通过：校验 0 个问题，测试全部通过。" -ForegroundColor Green
}
finally {
    Pop-Location
}
