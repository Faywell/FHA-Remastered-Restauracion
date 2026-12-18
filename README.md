# 🔮 Fate/hollow ataraxia REMASTERED · Restauración de 2005

> 📜 Restauración de 2005 · 🎮 PC · 🔞 +18

[Instalación](#-instalación) · [Modos y reparación](#-reparar-cambiar-de-modo-o-quitar-la-restauración) · [Descargar](#-descargar) · [Compilar](#-cómo-compilar)

---

**Parche opcional · +18.** Recupera escenas y recursos de la edición de 2005 e incluye su propia traducción al español para esas escenas. Funciona de forma independiente.

## 🗝️ Instalación

Necesitas el Remastered para PC y una instalación compatible de **Fate/hollow ataraxia (2005)**. Busca `data.xp3` en la carpeta principal de la edición de 2005, junto a los demás archivos `.xp3`. Conserva esos archivos en la misma carpeta para que el instalador pueda leerlos.

Puedes buscar la edición compatible en `sukebei.nyaa.si` con el nombre exacto **«Fate/Hollow Ataraxia [English Patched, Voice Patch Final v1.0.0]»**.

1. Cierra el Remastered y abre `Fate-hollow-ataraxia-Restauracion.exe`.
2. En el primer selector, elige el `data.xp3` de la edición de 2005. En el segundo, elige `obb\pack00m.bin` del Remastered. En Steam puedes abrir la carpeta desde **Biblioteca → clic derecho sobre el juego → Administrar → Ver archivos locales**.
3. Selecciona **Gráficos originales de 2005** o **Gráficos sin mosaicos**, según los archivos de tu edición.
4. Pulsa **Instalar restauración**. La primera preparación puede tardar varios minutos.
5. Para leer las escenas restauradas en español, usa la opción de **chino simplificado** en el selector de idioma del juego.

Haz clic en una captura para verla ampliada.

<a href="capturas/instalador.png"><img src="capturas/instalador.png" alt="Ventana del instalador de restauración y sus dos selectores" width="345"></a>
<a href="capturas/seleccion-en-steam.png"><img src="capturas/seleccion-en-steam.png" alt="Selección de pack00m.bin para la restauración en Steam" width="490"></a>

## 🛡️ Reparar, cambiar de modo o quitar la restauración

Cierra el juego y selecciona `obb\pack00m.bin` en el instalador.

| Acción | Qué hacer |
| --- | --- |
| Reparar los archivos | Selecciona el modo instalado y pulsa **Reparar restauración**. |
| Cambiar de modo | Selecciona el modo que quieres usar y pulsa **Cambiar modo**. |
| Retirar el parche | Pulsa **Quitar restauración** para volver a los archivos respaldados. |

## ⬇️ Descargar

**Archivo** `Fate-hollow-ataraxia-Restauracion.exe` · [GitHub v1.0.1](https://github.com/Faywell/FHA-Remastered-Restauracion/releases/tag/v1.0.1) · [MediaFire v1.0.1](https://www.mediafire.com/file/0jhf2jh8iayc8ot/Fate-hollow-ataraxia-Restauracion.exe/file)

## ✨ Créditos

**By FaYwell** · Integración, traducción de las escenas restauradas e instalador con asistencia de IA.

Basado en el trabajo de [Take00C](https://github.com/Take00C/FHA-Restoration). Consulta la [licencia MIT del código de referencia](Código%20fuente/Reconstrucción/Insumos%20de%20restauración/LICENSE) y los [avisos de terceros](Código%20fuente/Reconstrucción/Insumos%20de%20restauración/THIRD_PARTY.md).

## 🛠️ Cómo compilar

Necesitas **Windows**, **PowerShell**, **MSVC x64**, el **SDK de Windows**, **Python 3.10 x64** para el motor, **PyInstaller 6.22.3**, **NumPy**, **Pillow**, **SoundFile** y un `ffmpeg.exe` compatible en el PATH. El núcleo de referencia se conserva como bytecode de Python 3.10. Los insumos para compilar están en `Código fuente/Reconstrucción/Insumos de restauración`. La compilación del instalador puede hacerse antes de suministrar las dos instalaciones del juego.

1. En `Código fuente/compilar_motor.ps1`, ajusta las rutas de `PYTHONPATH` al entorno que contiene las dependencias. Si ya están instaladas en el intérprete indicado con `-Python`, puedes retirar esas asignaciones locales.
2. En `Código fuente/compilar_instalador.ps1`, ajusta `$python` (el intérprete para generar el icono) y `$baseD` a tu entorno. Mantén la salida en la carpeta `Temporales` del clon.
3. Desde la raíz del clon, compila primero el motor y luego intégralo en el instalador.

```powershell
$python = (Get-Command python.exe).Source # Debe ser Python 3.10 x64.
$ffmpeg = (Get-Command ffmpeg.exe).Source
$zona = Join-Path (Get-Location).Path 'Temporales'
New-Item -ItemType Directory -Path $zona -Force | Out-Null
$insumos = '.\Código fuente\Reconstrucción\Insumos de restauración'
$motor = Join-Path $zona 'Motor'

& '.\Código fuente\compilar_motor.ps1' `
  -Entrega -Python $python -Preparador $insumos -Codificador $ffmpeg -Salida $motor

& '.\Código fuente\compilar_instalador.ps1' `
  -RestauracionFinal -MotorDeRestauracion (Join-Path $motor 'FHA-Restauracion-Motor.exe') `
  -Salida (Join-Path $zona 'Instalador restauración')
```

El resultado queda en `Temporales/Instalador restauración/Fate-hollow-ataraxia-Restauracion.exe`. Para preparar los paquetes y probar el instalador, selecciona tu `data.xp3` y el `obb\pack00m.bin` del Remastered. Consulta el [manual técnico de la restauración](Código%20fuente/Reconstrucción/Manual%20técnico.md) para los detalles del motor y las comprobaciones.
