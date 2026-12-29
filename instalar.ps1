# Faz o controle iniciar junto com o seu login no Windows. Rode de novo para atualizar.
# Desfazer: .\instalar.ps1 -Remover
param([switch]$Remover)
$ErrorActionPreference = 'Stop'
$nome = 'ControleUniversalHA'
if (Get-ScheduledTask $nome -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask $nome
    Unregister-ScheduledTask $nome -Confirm:$false
}
if ($Remover) { 'Removido. Os arquivos continuam nesta pasta.'; return }
foreach ($a in 'config.json', 'token.txt') { if (-not (Test-Path "$PSScriptRoot\$a")) { throw "Falta o arquivo $a (veja o README)." } }
$py = (Get-Command python).Source
$pyw = & $py -c "import sys, pathlib; print(pathlib.Path(sys.base_prefix) / 'pythonw.exe')"
if (-not (Test-Path $pyw)) { throw 'Não achei o pythonw.exe. Instale o Python 3.10 ou mais novo pelo python.org.' }
& $py -c "from controle.config import carregar; carregar('.')"
if ($LASTEXITCODE) { throw 'O config.json tem um erro (mostrado acima).' }
$acao = New-ScheduledTaskAction -Execute $pyw -Argument '-m controle' -WorkingDirectory $PSScriptRoot
$quando = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
# precisa ser na sua área de trabalho: fora dela o Windows não entrega teclado nem mouse
$quem = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
$como = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -Priority 4
Register-ScheduledTask $nome -Action $acao -Trigger $quando -Principal $quem -Settings $como | Out-Null
Start-ScheduledTask $nome
Start-Sleep 4
"Situação: $((Get-ScheduledTask $nome).State)"
Get-Content "$PSScriptRoot\controle.log" -Tail 4 -Encoding UTF8
