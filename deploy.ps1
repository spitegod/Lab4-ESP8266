<#
.SYNOPSIS
    Прошивка MicroPython на ESP8266 и заливка файлов лабораторной.

.EXAMPLE
    .\deploy.ps1 -Port COM3 -Firmware .\ESP8266_GENERIC-20240602-v1.23.0.bin

.EXAMPLE
    .\deploy.ps1 -Port COM3 -SkipFlash
#>
param(
    [string]$Port = "COM3",
    [string]$Firmware = "",
    [switch]$SkipFlash,
    [switch]$SkipFiles
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

function Get-Python {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe")
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { return $c }
    }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    throw "Python 3 не найден. Установите Python и добавьте его в PATH."
}

function Test-Port {
    param([string]$Name)
    $dev = Get-CimInstance Win32_PnPEntity |
        Where-Object { $_.Name -match ("\(" + $Name + "\)") }
    if (-not $dev) {
        throw "Порт $Name не найден. Подключите плату по USB и проверьте 'Диспетчер устройств -> Порты (COM и LPT)'."
    }
    Write-Host ("Порт найден: " + $dev.Name) -ForegroundColor Green
}

$python = Get-Python
Write-Host "Python: $python"
Test-Port $Port

if (-not $SkipFlash) {
    if ([string]::IsNullOrWhiteSpace($Firmware)) {
        $bin = Get-ChildItem -Path $here -Filter *.bin -File |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $bin) {
            throw "В папке нет .bin-прошивки. Скачайте ESP8266_GENERIC-....bin (https://micropython.org/download/ESP8266_GENERIC/) или укажите -Firmware путь\к\файлу.bin"
        }
        $Firmware = $bin.FullName
        Write-Host "Прошивка найдена автоматически: $Firmware"
    }
    if (-not (Test-Path $Firmware)) {
        throw "Файл прошивки не найден: $Firmware"
    }

    Write-Host "`n[1/3] Определение чипа и флеша..." -ForegroundColor Cyan
    & $python -m esptool --port $Port flash-id
    if ($LASTEXITCODE -ne 0) { throw "Не удалось связаться с платой. Попробуйте вручную: FLASH + RESET." }

    Write-Host "`n[2/3] Стирание флеша..." -ForegroundColor Cyan
    & $python -m esptool --port $Port erase-flash
    if ($LASTEXITCODE -ne 0) { throw "Ошибка стирания флеша." }

    Write-Host "`n[3/3] Запись прошивки..." -ForegroundColor Cyan
    & $python -m esptool --port $Port --baud 460800 write-flash --flash-size detect 0 $Firmware
    if ($LASTEXITCODE -ne 0) { throw "Ошибка записи прошивки." }
}

if (-not $SkipFiles) {
    $files = @("boot.py", "main.py", "micropyserver.py", "utils.py")
    foreach ($f in $files) {
        $path = Join-Path $here $f
        if (-not (Test-Path $path)) { throw "Нет файла $f" }
        Write-Host "Заливаю $f ..." -ForegroundColor Cyan
        & $python -m mpremote connect $Port fs cp $path ":$f"
        if ($LASTEXITCODE -ne 0) { throw "Ошибка заливки $f" }
    }

    Write-Host "`nПерезагрузка платы..." -ForegroundColor Cyan
    & $python -m mpremote connect $Port reset
    if ($LASTEXITCODE -ne 0) { throw "Ошибка перезагрузки платы." }
}

Write-Host "`nГотово. Посмотреть IP и лог: " -NoNewline -ForegroundColor Green
Write-Host "& `"$python`" -m mpremote connect $Port repl"
