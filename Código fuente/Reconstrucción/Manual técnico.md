# Reconstrucción del parche sin censura

Esta carpeta conserva por sí sola el instalador de restauración, su código, las tablas de preparación y la referencia de Take00C. El código C++, los lectores FPD y DAT, la configuración tipográfica, el icono y los scripts de compilación son copias locales de esta fase. No hace falta el instalador ni el código de la traducción principal. Las herramientas generales provienen de la carpeta compartida de herramientas.

El EXE publicado está en `Producto terminado/Fate-hollow-ataraxia-Restauracion.exe`. Su SHA-256 es `a3bd379ca737c8193309c9c928eee40aecb7e7a57dcff7871989c1341ed5651a`. Los insumos se encuentran junto a este documento bajo `Insumos de restauración`. Incluyen la receta española, el plan de voces, las tablas de lectura, los módulos del generador en bytecode de Python 3.10 y sus avisos de terceros. El repositorio de referencia y su archivo ZIP se conservan en `Recursos en crudo`.

Para recompilar, abre la terminal en `Parche sin censura`. Las instalaciones de los juegos son necesarias al generar los paquetes con el instalador o al validar en una copia aislada. Cuando se vuelva a comprobar una instalación, selecciona los archivos propios de 2005 y del Remastered desde el instalador. Los comandos de compilación de abajo no necesitan una copia del juego en el proyecto.

## Reconstrucción rápida del instalador de restauración

Python 3.10 x64, PyInstaller 6.22.3, dependencias compartidas de FHA y FFmpeg son herramientas de construcción. El instalador ya empaquetado incorpora su motor. Para reinstalar o preparar por primera vez, el usuario facilita el marcador `obb/pack00m.bin` del Remastered y su `data.xp3` de 2005 cuando lo solicite el instalador. Los archivos asociados de 2005 deben estar junto a `data.xp3`. La base conserva el parche de idioma inglés y la tabla del parche Android que usa el lector XP3. La opción sin mosaicos usa el recurso de la edición de 2005 que lo aporta.

```powershell
$rest = (Get-Location).Path
$zona = Join-Path $rest 'Temporales'
New-Item -ItemType Directory -Path $zona -Force | Out-Null
$python = 'D:\Entornos CLI\Chatpgt\Herramientas\Instaladas\Recompilacion\python\Scripts\python.exe'
$ffmpeg = (Get-Command ffmpeg.exe).Source
$insumos = Join-Path $rest 'Código fuente\Reconstrucción\Insumos de restauración'
$motor = Join-Path $zona 'Motor'
& (Join-Path $rest 'Código fuente\compilar_motor.ps1') -Entrega -Python $python -Preparador $insumos -Codificador $ffmpeg -Salida $motor
& (Join-Path $rest 'Código fuente\compilar_instalador.ps1') -RestauracionFinal -MotorDeRestauracion (Join-Path $motor 'FHA-Restauracion-Motor.exe') -Salida (Join-Path $zona 'Instalador restauración')
```

`generar_base_local.py` genera en un banco local la variante gráfica y el paquete de guiones. `vista_remastered.py` selecciona por archivo un respaldo válido con `.fate-es.backup` o `.fate-es.original` al preparar la base. `fabricar_restauracion.py` coordina el banco, la composición y la activación. `preparar_paquetes.py` integra los guiones y tablas, la receta de voces que tienen un equivalente confirmado, el selector y los rótulos. Las cuatro escenas exclusivas de Eclipse no tienen órdenes de voz de diálogo en los guiones de referencia cotejados. En otros guiones se recuperaron 72 intervenciones con audio de origen comprobado. Al comparar clips regenerados, Ogg puede cambiar números de serie y CRC sin cambiar los datos de audio.

`operar_restauracion.py` recibe las operaciones del instalador. `modos_preparados.py` valida las preparaciones en `obb/.fate-restauracion` mediante una firma de versión del juego y de los insumos. `instalar_paquetes.py` usa un diario y reemplazos de archivos para recuperar interrupciones. Los únicos paquetes activos que añade son `patch00m.bin` y `patch01d.bin`. Reparar vuelve a escribirlos aun si ya coinciden, y cambiar de modo instala el seleccionado. Si las preparaciones quedaron dañadas, se solicita el material de 2005 para regenerarlas. Una ruta sin instalación registrada no autoriza sustituir archivos de terceros.

En Windows, las operaciones de restauración que escriben archivos reservan `.fate-es.instalacion.lock` en la raíz del Remastered durante toda la operación. El instalador español usa ese mismo bloqueo. Si otro instalador ya lo tiene, la restauración avisa y termina antes de leer los índices. Esto evita usar posiciones del `pack00m.bin` anterior sobre la versión que acaba de sustituirlo.

## Tablas y controles

- `pack00m.bin` sirve de marcador de la instalación. El parche produce `patch00m.bin` para guiones, tablas y rótulos, y `patch01d.bin` para el resto de los recursos restaurados. `scene_key` vincula un guion con su clave, `scene_data` define la entrada y `scenemenu_data` añade el acceso por galería. Los rótulos de las cuatro entradas restauradas se componen en el atlas `scene13`.
- Las cuatro entradas de Eclipse son `13place_0day_01`, `03`, `05` y `06`. Se reprodujeron en español vía galería en Lance 1.0.4.729. Las tablas correspondientes tienen 552, 944, 333 y 810 campos. El menú principal contiene el botón de Eclipse en sus recursos y las capas del mapa enlazan las variantes de Emiya y Fuyuki. La condición de aparición del botón sigue sin comprobarse con un guardado normal.
- Para probar la instalación, usa una copia aislada. Coteja instalación inicial, reparación con un archivo faltante y otro dañado, cambio de modo, retirada y conservación de las huellas de los archivos originales. Compara archivos preparados y los instalados. Cuando haya una prueba con la traducción principal presente, verifica también las huellas de sus paquetes y sus respaldos. La convivencia es un control adicional de integración.
- El instalador de restauración genera su propio español para las escenas recuperadas en la ranura `ck`. La restauración puede usar los respaldos válidos de una instalación traducida si existen. En una instalación limpia trabaja directamente con los recursos de base.
- Al comparar declaraciones entre proyectos para una revisión editorial nueva, el cotejo opcional vive en la traducción y recibe sus tres entradas explícitas: banco de referencia, códec EPK y carpeta de compilación. La receta final aquí conservada evita ese paso para repetir la entrega.

### Las 27 tablas españolas de restauración

Todas las filas pertenecen a `root/data/locale/ck/epk/`. La receta contiene también las huellas de origen y destino para reproducir cada tabla.

| Tabla | Campos en la receta |
| --- | ---: |
| `0924llrcqtgrvhasqou44o59lh.epk` | 552 |
| `0jsdsjm6qiolfe6jducsqqobn5.epk` | 137 |
| `12utn9o21mlllo66gjam3nhihf.epk` | 207 |
| `1eeemv776jgpnji75srj2ugmhe.epk` | 944 |
| `1fkd4j297gu7419qb8kaf41f85.epk` | 484 |
| `28cmm1n0a8rsu6j7hj0o4dsf8r.epk` | 810 |
| `2djuabifmg5jtda4ueqgstuhkk.epk` | 371 |
| `2egg38ra1ve2edn91peqtbnf2t.epk` | 148 |
| `2jsue4q2c68lulb3d73rnk4gd9.epk` | 144 |
| `2odc44feoacai15hliuoo4rogr.epk` | 7 |
| `2taf5u7puaf6ebp7mmmkhem2l4.epk` | 223 |
| `3edrn9f2pi5nqudbv9r02kp7i6.epk` | 200 |
| `3nti3r3srrg1ufsmtps4lc01ag.epk` | 368 |
| `3q4ftrsmhp1v5nb7iqm16at1sc.epk` | 991 |
| `47u0i5evkjb60lhc11kjhemtjp.epk` | 242 |
| `49fhg6f2v9vr72m0l1gb2h6nno.epk` | 18 |
| `4b97lf7cn4pegi7guhebho7fhh.epk` | 188 |
| `4gfbfbn4i4p83oabiqqa3jnlo1.epk` | 201 |
| `4h3qkekrle62nckfhkn4eu02mc.epk` | 188 |
| `4nhcjicj1imu5v85f74t8uj3fs.epk` | 401 |
| `4uj0jd3no6u5l8rj8k08r73nol.epk` | 117 |
| `51a9m3pfa4a8k1ipfk0t61fbm3.epk` | 333 |
| `53162fvbon0ffb02noqp8d80mg.epk` | 765 |
| `5o4tci0s1o1pmih8j941acjgsq.epk` | 560 |
| `6c1an84l3tltgi77ksboi76ld2.epk` | 450 |
| `7jc530n36eitj8hdpp2kcalgjj.epk` | 97 |
| `statictext.epk` | 481 |


## Verificación de la separación

- Se recompiló en su propia carpeta, sin archivos de la otra compilación y sin instalar una copia del juego. El EXE publicado conservó su huella SHA-256. La prueba del motor de restauración comprobó aplicación, reparación y retirada con archivos de prueba y respaldos intactos. Se retiraron los temporales de esta verificación.
