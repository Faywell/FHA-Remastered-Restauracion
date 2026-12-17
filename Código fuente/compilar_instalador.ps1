param(
    [Parameter(Mandatory)] [string] $Salida,
    [switch] $VistaRestauracion,
    [switch] $RestauracionFinal,
    [string] $MotorDeRestauracion,
    [switch] $PreparadorIntegrado
)

$ErrorActionPreference = 'Stop'
$fuentes = $PSScriptRoot
if ($VistaRestauracion -eq $RestauracionFinal) { throw 'Elige una sola compilación de restauración.' }
$motor = $null
if ($PreparadorIntegrado -and -not $MotorDeRestauracion) {
    throw 'Indica el motor empaquetado que contiene el preparador.'
}
if ($MotorDeRestauracion) {
    $motor = (Resolve-Path -LiteralPath $MotorDeRestauracion).Path
}
if ($RestauracionFinal) {
    if (-not $motor) { throw 'La entrega necesita el motor integrado.' }
    $recibo = Get-Content -LiteralPath (Join-Path (Split-Path -Parent $motor) 'Recibo del motor.json') -Raw | ConvertFrom-Json
    if (-not $recibo.entrega -or -not $recibo.preparador_integrado -or
        $recibo.sha256 -ne (Get-FileHash -LiteralPath $motor -Algorithm SHA256).Hash) {
        throw 'El motor no coincide con una compilación de entrega verificada.'
    }
    $PreparadorIntegrado = $true
}
$destino = [IO.Path]::GetFullPath($Salida)
$baseD = 'D:\Entornos CLI\Chatpgt\'
if (-not $destino.StartsWith($baseD, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'La compilación debe quedar dentro de la base de proyectos en D:.'
}
[void][IO.Directory]::CreateDirectory($destino)
$local = (Resolve-Path -LiteralPath $destino).Path
if (-not $local.StartsWith($baseD, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'La carpeta de salida queda fuera de la base de proyectos.'
}
$atributos = (Get-Item -LiteralPath $local).Attributes
if ($atributos -band [IO.FileAttributes]::ReparsePoint) { throw 'La salida debe ser una carpeta física.' }

$python = 'D:\Entornos CLI\Chatpgt\Herramientas\Instaladas\Python\3.13.15\python.exe'
$vswhere = Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$visualStudio = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $visualStudio) { throw 'No se encontró un compilador C++ de Visual Studio.' }

$icono = Join-Path $local 'fate-es.ico'
$env:TEMP = $local
$env:TMP = $local
& $python -B (Join-Path $fuentes 'icono_instalador.py') $icono
if ($LASTEXITCODE) { throw 'No se pudo crear el icono.' }

$recursos = [Collections.Generic.List[string]]::new()
$recursos.Add('100 ICON "fate-es.ico"')
if ($motor) {
    $recursos.Add(('110 RCDATA "{0}"' -f $motor.Replace('\', '/')))
}
[IO.File]::WriteAllLines((Join-Path $local 'recursos.rc'), $recursos, [Text.UTF8Encoding]::new($false))


$env:FATE_FUENTES = $fuentes
$env:FATE_VS = Join-Path $visualStudio 'VC\Auxiliary\Build\vcvars64.bat'

$env:FATE_DEFINICIONES = if ($RestauracionFinal) { '/DFATE_RESTAURACION_FINAL' } else { '/DFATE_VISTA_RESTAURACION' }
$env:FATE_FUENTE_EXTRA = ''
$env:FATE_EXE = 'Fate-hollow-ataraxia-Restauracion-vista-previa.exe'
if ($motor) {
    $env:FATE_DEFINICIONES += ' /DFATE_MOTOR_RESTAURACION'
    if ($PreparadorIntegrado) { $env:FATE_DEFINICIONES += ' /DFATE_PREPARADOR_RESTAURACION' }
    $env:FATE_FUENTE_EXTRA = '"' + (Join-Path $fuentes 'motor_restauracion.cpp') + '"'
    $env:FATE_EXE = if ($RestauracionFinal) { 'Fate-hollow-ataraxia-Restauracion.exe' } else {
        'Fate-hollow-ataraxia-Restauracion-laboratorio.exe'
    }
}
$compilar = @'
@echo off
call "%FATE_VS%" >nul
if errorlevel 1 exit /b 1
rc.exe /nologo /c65001 /fo instalador.res recursos.rc
if errorlevel 1 exit /b 1
cl.exe /nologo /std:c++20 /W4 /WX /EHsc /utf-8 /O2 /MT %FATE_DEFINICIONES% "%FATE_FUENTES%\motor_instalador.cpp" "%FATE_FUENTES%\ventana_instalador.cpp" %FATE_FUENTE_EXTRA% instalador.res /Fe:%FATE_EXE% /link /SUBSYSTEM:WINDOWS bcrypt.lib user32.lib gdi32.lib ole32.lib shell32.lib comctl32.lib
if errorlevel 1 exit /b 1
dumpbin.exe /dependents %FATE_EXE% > dependencias.txt
'@
$cmd = Join-Path $local 'compilar.cmd'
Set-Content -LiteralPath $cmd -Value $compilar -Encoding ascii
Push-Location -LiteralPath $local
try {
    cmd.exe /d /c compilar.cmd
    if ($LASTEXITCODE) { throw 'Falló la compilación del instalador.' }
} finally {
    Pop-Location
}
Get-Item -LiteralPath (Join-Path $local $env:FATE_EXE)
