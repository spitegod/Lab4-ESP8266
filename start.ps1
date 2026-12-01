# Запуск: powershell -ExecutionPolicy Bypass -File .\start.ps1
$ErrorActionPreference = 'Stop'
$ports = @(Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' } | Sort-Object Name)
Write-Host 'Доступные последовательные порты:'
if ($ports.Count -eq 0) { Write-Host 'Порты не найдены. Проверьте USB-кабель и драйвер.'; Read-Host 'Enter для выхода'; exit 1 }
for ($i = 0; $i -lt $ports.Count; $i++) { Write-Host (('{0}: {1}' -f ($i+1), $ports[$i].Name)) }
$selection = Read-Host 'Номер порта из списка'
$num = 0
if (-not [int]::TryParse($selection, [ref]$num) -or $num -lt 1 -or $num -gt $ports.Count) { Write-Host 'Неверный номер.'; exit 1 }
$port = [regex]::Match($ports[$num-1].Name, 'COM\d+').Value
Write-Host '1: Загрузить файлы (MicroPython уже установлен)'
Write-Host '2: Стереть флеш, прошить MicroPython и загрузить файлы'
$action = Read-Host 'Выберите 1 или 2'
try {
    if ($action -eq '1') { & (Join-Path $PSScriptRoot 'deploy.ps1') -Port $port -SkipFlash }
    elseif ($action -eq '2') { & (Join-Path $PSScriptRoot 'deploy.ps1') -Port $port }
    else { throw 'Неверный выбор.' }
} catch { Write-Host ('Ошибка: ' + $_.Exception.Message) -ForegroundColor Red; Read-Host 'Enter для выхода'; exit 1 }
Read-Host 'Готово. Enter для выхода'
