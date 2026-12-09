$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path '.venv/Scripts/python.exe')) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'Falha ao criar ambiente Python.' }
    }
    python -m pip --python .venv install -r requirements.txt pytest
    if ($LASTEXITCODE) { throw 'Falha na instalação das dependências.' }
    & ./.venv/Scripts/python.exe -m pytest tests -q
    if ($LASTEXITCODE) { throw 'Falha nos testes.' }
} finally { Pop-Location }
