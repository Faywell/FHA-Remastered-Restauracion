"""Da al generador una vista de solo lectura de los archivos base del Remastered."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory


BASES = {
    'pack00m.bin': '1d16d934b663968c67ec311079f2ba892d0ad6644ba6220bc41a913aa20e7ef2',
    'pack10d.bin': '8df6d63a8f598a1ce4c434a27600223162c800e915cc84a23c019ed3a4d8f596',
    'pack11d.bin': '4ffe4b59290e01d9d9b9506c0ca8f53d1f33adf7914baf9a1f2f6eede8a155d5',
}
MOTOR_ORIGINAL = 'hollow-win64vc14-release.exe'


def vincular(origen, destino):
    try:
        destino.hardlink_to(origen)
    except OSError:
        shutil.copyfile(origen, destino)


def es_respaldo_conocido(ruta, esperada):
    try:
        with ruta.open('rb') as entrada:
            resumen = sha256()
            for datos in iter(lambda: entrada.read(1024 * 1024), b''):
                resumen.update(datos)
    except FileNotFoundError:
        return False
    return resumen.hexdigest() == esperada


@contextmanager
def vista(remastered, banco):
    origen = remastered / 'obb'
    respaldos = {}
    for nombre, huella in BASES.items():
        for sufijo in ('.fate-es.backup', '.fate-es.original'):
            ruta = origen / f'{nombre}{sufijo}'
            if es_respaldo_conocido(ruta, huella):
                respaldos[nombre] = ruta
                break
    if not respaldos:
        yield remastered, (), None
        return

    # Las rutas del motor siguen siendo las habituales. Solo la vista temporal usa el respaldo.
    with TemporaryDirectory(prefix='vista-base-', dir=banco) as directorio:
        juego = Path(directorio).resolve()
        obb = juego / 'obb'
        obb.mkdir()
        for nombre in (*BASES, 'pack01d.bin', 'pack12d.bin'):
            vincular(respaldos.get(nombre, origen / nombre), obb / nombre)
        for nombre in ('dep.dat', MOTOR_ORIGINAL):
            archivo = remastered / nombre
            if archivo.is_file():
                vincular(archivo, juego / nombre)
        yield juego, tuple(respaldos), juego
