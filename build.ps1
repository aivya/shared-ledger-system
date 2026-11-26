$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -m tools.build
if ($LASTEXITCODE -ne 0) { throw '构建失败' }
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw '测试失败' }
python tools/source_metrics.py
if ($LASTEXITCODE -ne 0) { throw '代码规模检查失败' }
