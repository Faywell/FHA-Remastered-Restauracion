param(
    [Parameter(Mandatory)] [string] $Salida,
    [string] $Python = (Get-Command python).Source,
    [string] $Preparador,
    [string] $Codificador,
    [switch] $Entrega
)

$ErrorActionPreference = 'Stop'
if ($Entrega -and -not $Preparador) { throw 'La entrega necesita un preparador integrado.' }
$proyecto = Split-Path -Parent $PSScriptRoot
$zona = (Resolve-Path -LiteralPath (Join-Path $proyecto 'Temporales')).Path
$destino = [IO.Path]::GetFullPath($Salida)
if (-not $destino.StartsWith($zona + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'La compilación del motor debe quedar dentro de Temporales de la restauración.'
}
[void][IO.Directory]::CreateDirectory($destino)
if ((Get-Item -LiteralPath $destino).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'La carpeta de compilación debe ser física.'
}

$env:TEMP = $destino
$env:TMP = $destino
$env:PYINSTALLER_CONFIG_DIR = $destino
$env:PYTHONPATH = 'D:\Entornos CLI\Chatpgt\Herramientas\Instaladas\PyInstaller\6.22.3'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$nombre = 'FHA-Restauracion-Motor'
$opciones = @('--onefile', '--console', '--noupx', '--name', $nombre,
    '--specpath', $destino, '--workpath', (Join-Path $destino 'Compilación'), '--distpath', $destino,
    '--paths', $PSScriptRoot)
if ($Preparador) {
    if (-not $Codificador) { throw 'Indica la ruta del codificador para construir el preparador portátil.' }
    $carga = (Resolve-Path -LiteralPath $Preparador).Path
    $insumosFinales = Join-Path $PSScriptRoot 'Reconstrucción\Insumos de restauración'
    $cargaEnTemporales = $carga.StartsWith($zona + '\', [StringComparison]::OrdinalIgnoreCase)
    if (-not $cargaEnTemporales -and (-not $Entrega -or $carga -ne $insumosFinales)) {
        throw 'Usa los insumos finales del código fuente o una carpeta de preparación dentro de Temporales.'
    }
    if ($Entrega) {
        $datos = Get-Content -LiteralPath (Join-Path $carga 'Textos españoles.json') -Raw | ConvertFrom-Json
        if ($datos.solo_laboratorio -or @($datos.pendientes.PSObject.Properties).Count -ne 0) {
            throw 'La traducción debe estar completa para compilar la entrega.'
        }
    }
    $ffmpeg = (Resolve-Path -LiteralPath $Codificador).Path
    $env:PYTHONPATH += ';D:\Entornos CLI\Chatpgt\Herramientas\Instaladas\FHA Python 3.10'
    $opciones += @('--add-data', ($carga + ':preparador'), '--add-binary', ($ffmpeg + ':preparador'),
        '--hidden-import', 'numpy', '--hidden-import', 'PIL.Image', '--hidden-import', 'PIL.ImageFilter',
        '--hidden-import', 'soundfile', '--collect-all', '_soundfile_data', '--hidden-import', 'concurrent.futures',
        '--hidden-import', 'urllib.request', '--hidden-import', 'difflib')
}
$opciones += Join-Path $PSScriptRoot 'operar_restauracion.py'
& $Python -B -m PyInstaller @opciones
if ($LASTEXITCODE) { throw 'Falló el empaquetado del motor de restauración.' }
$artefacto = Get-Item -LiteralPath (Join-Path $destino ($nombre + '.exe'))
$recibo = [ordered]@{
    entrega = $Entrega.IsPresent
    preparador_integrado = [bool]$Preparador
    sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $artefacto.FullName).Hash
}
[IO.File]::WriteAllText((Join-Path $destino 'Recibo del motor.json'), ($recibo | ConvertTo-Json),
    [Text.UTF8Encoding]::new($false))
$artefacto
