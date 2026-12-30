# Cria o mic_bluetooth.exe com o compilador que já vem no Windows. Só para usar a voz pelo Bluetooth.
$ErrorActionPreference = 'Stop'
$net = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
$win = "$env:WINDIR\System32\WinMetadata"
$usa = @('Windows.Foundation', 'Windows.Devices', 'Windows.Storage' | ForEach-Object { "/r:$win\$_.winmd" }) +
       @('System.Runtime', 'System.Runtime.InteropServices.WindowsRuntime', 'System.Threading.Tasks' | ForEach-Object { "/r:$net\$_.dll" })
$saida = Join-Path (Split-Path $PSScriptRoot) 'mic_bluetooth.exe'
& "$net\csc.exe" /nologo "/out:$saida" $usa "$PSScriptRoot\mic_bluetooth.cs"
if ($LASTEXITCODE) { throw 'Não compilou.' }
"Pronto: $saida"
