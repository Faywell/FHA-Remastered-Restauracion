"""Genera la base de trabajo local con el motor de referencia del laboratorio."""

import argparse
import json
import os
from pathlib import Path
import sys

# Cargar la configuración y los códecs propios antes de los módulos de referencia.
import config
import epk
import fpd
import keys
import restore

from entradas_locales import origen_desde_data, remastered_desde_marcador
from progreso_instalacion import Fase, sin_avance
from vista_remastered import vista


def limitar_escrituras(banco, solo_lectura=None):
    def dentro(ruta):
        return Path(ruta).resolve().is_relative_to(banco)

    def auditar(evento, args):
        if evento in {'socket.connect', 'subprocess.Popen', 'os.system', 'os.startfile'}:
            raise PermissionError(f'El generador local no permite {evento}.')
        if evento == 'open':
            ruta, _modo, flags = args
            escritura = flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            # fdopen vuelve a abrir un descriptor que tempfile ya creó en el banco.
            if escritura and not isinstance(ruta, int):
                if not dentro(ruta) or (solo_lectura and Path(ruta).resolve().is_relative_to(solo_lectura)):
                    raise PermissionError(f'Escritura fuera de la zona de preparación: {ruta}')
        if evento in {'os.remove', 'os.rmdir', 'os.mkdir', 'os.rename'}:
            rutas = args[:2] if evento == 'os.rename' else args[:1]
            if not all(dentro(ruta) for ruta in rutas):
                raise PermissionError(f'Cambio fuera del banco: {rutas}')

    sys.addaudithook(auditar)


def generar(origen, remastered, banco, motor, clave, variantes, *, semilla_epk=None, zona_temporal=None,
            informar=sin_avance):
    proyecto = Path(__file__).resolve().parents[1]
    zona = (zona_temporal or proyecto / 'Temporales').resolve(strict=True)
    if not banco.is_relative_to(zona) or banco == zona:
        raise ValueError('El banco de trabajo debe estar dentro de los temporales del proyecto.')
    if banco.exists():
        raise ValueError('Indica un banco nuevo para conservar los resultados comprobados.')
    if (not motor.is_dir() or not clave.is_file()
            or not (origen / 'Android/xp3filter.tjs').is_file()):
        raise ValueError('Falta el motor de laboratorio, la clave FPD o el filtro XP3 de la instalación de 2005.')
    if 'demosaic' in variantes and not (origen / 'patch_decensor.xp3').is_file():
        raise ValueError('No se encuentra patch_decensor.xp3 para el modo sin mosaicos.')
    if semilla_epk is None and not (remastered / 'hollow-win64vc14-release.exe').is_file():
        raise ValueError('Sin ejecutable, la generación necesita la tabla EPK compatible preparada localmente.')
    banco.mkdir()
    with vista(remastered, banco) as (lectura, respaldos, solo_lectura):
        os.environ.update(FHAR_GAME=str(lectura), FHAR_FAN=str(origen), FHAR_WORK=str(banco), FHAR_JOBS='1')
        # El lector FPD propio debe preceder a los módulos de referencia.
        sys.path.insert(1, str(motor))
        limitar_escrituras(banco, solo_lectura)
        import assets
        import build

        destino_clave = Path(config.KEYS) / keys.DECRYPTKEY['file']
        destino_clave.parent.mkdir()
        destino_clave.write_bytes(clave.read_bytes())
        if semilla_epk is not None:
            datos = keys.validar(semilla_epk.read_bytes(), keys.SOMEKEY)
            (destino_clave.parent / keys.SOMEKEY['file']).write_bytes(datos)
        keys.ensure_keys(allow_download=False)
        # Los productores de imágenes trabajan dentro del mismo proceso protegido.
        assets._jobs = lambda: 1
        cache = banco / 'cache'
        cache.mkdir()
        ejecutar_conversion = assets._run
        convertir = assets.make

        def convertir_con_avance(fan, planes, variante):
            terminadas, total = 0, len(planes)

            def convertir_imagen(*argumentos, **opciones):
                nonlocal terminadas
                imagen = convertir(*argumentos, **opciones)
                terminadas += 1
                informar(12 + 38 * terminadas / total, Fase.GRAFICOS)
                return imagen

            informar(12, Fase.GRAFICOS)
            assets.make = convertir_imagen
            try:
                resultado = ejecutar_conversion(fan, planes, variante)
            finally:
                assets.make = convertir
            informar(51, Fase.BASE)
            return resultado

        if informar is not sin_avance:
            assets._run = convertir_con_avance
        try:
            build.build(variantes, ['en'], str(cache))
        finally:
            assets._run = ejecutar_conversion
    esperado = {'patch00m.en.bin', *(f'patch01d.{v}.bin' for v in variantes), 'stamp.json'}
    existente = {archivo.name for archivo in cache.iterdir() if archivo.is_file()}
    if not esperado.issubset(existente):
        raise ValueError(f'El banco construido está incompleto: {sorted(esperado - existente)}.')
    informe = {'solo_laboratorio': True, 'variantes': variantes, 'archivos': sorted(esperado),
               'respaldos_de_traduccion_leidos': respaldos}
    (banco / 'Generación local comprobada.json').write_text(
        json.dumps(informe, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def principal(argumentos=None):
    cli = argparse.ArgumentParser(description=__doc__)
    for nombre in ('data_xp3', 'pack00m', 'banco', 'motor', 'clave_fpd'):
        cli.add_argument(nombre, type=Path)
    cli.add_argument('--modo', choices=('original', 'demosaic'), action='append', required=True)
    cli.add_argument('--clave-epk', type=Path, help='Tabla EPK local previamente extraída de esta versión compatible.')
    cli.add_argument('--zona-temporal', type=Path)
    cli.add_argument('--informar-avance', action='store_true')
    args = cli.parse_args(argumentos)
    try:
        generar(origen_desde_data(args.data_xp3), remastered_desde_marcador(args.pack00m),
                args.banco.resolve(), args.motor.resolve(strict=True), args.clave_fpd.resolve(strict=True),
                list(dict.fromkeys(args.modo)), semilla_epk=args.clave_epk, zona_temporal=args.zona_temporal,
                informar=publicar_avance if args.informar_avance else sin_avance)
    except (OSError, ValueError) as error:
        cli.exit(1, f'{error}\n')


def publicar_avance(porcentaje, fase):
    print(f'FHA_AVANCE {int(porcentaje)} {int(fase)}', flush=True)


if __name__ == '__main__':
    principal()
