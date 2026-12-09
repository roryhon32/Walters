param([switch]$Atualizar, [switch]$Monitorar, [switch]$SemAbrir,
      [ValidateRange(1,1440)][int]$IntervaloMin = 180)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $py = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path $py)) { throw 'Execute instalar.ps1 primeiro.' }
    if ($Atualizar -and -not $Monitorar) {
        & $py -m pesquisa --config config/championship.json ciclo
    } elseif (Test-Path 'estado/pesquisa.sqlite') {
        if ((Test-Path 'relatorios/mercados_futebol/modelos.json') -and -not (Test-Path 'estado/mercados.sqlite')) {
            & $py -m pesquisa mercados
        } else {
            & $py -m pesquisa painel
        }
    } else {
        & $py -m pesquisa --config config/championship.json ciclo --offline
    }
    if ($LASTEXITCODE) { throw 'Falha ao atualizar. Consulte o painel Sistema.' }
    if (-not $SemAbrir) { Start-Process -FilePath (Resolve-Path 'estado/painel.html') }
    if ($Monitorar) {
        & $py -m pesquisa --config config/championship.json ciclo --intervalo-min $IntervaloMin
        if ($LASTEXITCODE) { throw 'Monitoramento encerrado com erro.' }
    }
} finally { Pop-Location }
