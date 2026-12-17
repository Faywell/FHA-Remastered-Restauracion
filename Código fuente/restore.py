"""Validación y recibos locales para generar paquetes sin iniciar el Remastered."""

from hashlib import md5 as nuevo_md5, sha256
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import config
from entradas_locales import origen_desde_data, remastered_desde_marcador
from fpd import FPD


BUILD_VERSION = 'es-fa-1'
CKS = ('ja', 'en')
VARIANTS = ('original', 'demosaic')
MARKER_00M = 'root/data/fha_restore.marker'
MARKER_01D = 'pack/fha_restore.marker'


def version():
    ruta = Path(config.GAME) / 'dep.dat'
    return ruta.read_text(encoding='utf-8-sig').strip()


def check_inputs(need_fan=True):
    obb = Path(config.OBB)
    remastered_desde_marcador(obb / 'pack00m.bin')
    if version() != config.SUPPORTED_GAME_VERSION:
        raise ValueError(f'Este preparador se verificó con Remastered {config.SUPPORTED_GAME_VERSION}.')
    for nombre in ('pack01d.bin', 'pack10d.bin', 'pack11d.bin', 'pack12d.bin'):
        if not (obb / nombre).is_file():
            raise ValueError(f'Falta el archivo local obb/{nombre}.')
    if need_fan:
        fan = Path(config.FAN)
        origen_desde_data(fan / 'data.xp3')
        nombres = (*config.FAN_ARCHIVES[:-1], config.FAN_FILTER)
        faltan = [nombre for nombre in nombres if not (fan / nombre).is_file()]
        if faltan:
            raise ValueError('Faltan archivos de Fate/hollow ataraxia de 2005: ' + ', '.join(faltan))


def available_variants():
    if (Path(config.FAN) / 'patch_decensor.xp3').is_file():
        return VARIANTS
    return ('original',)


def load_key(allow_download=False):
    clave = (Path(config.KEYS) / 'decryptKey.bin').read_bytes()
    if len(clave) != 65536:
        raise ValueError('El índice FPD necesita la tabla local compatible.')
    return clave


def file_sig(ruta):
    datos = Path(ruta).stat()
    return {'bytes': datos.st_size, 'modificado_ns': datos.st_mtime_ns}


def game_sig():
    obb = Path(config.OBB)
    archivos = ['pack00m.bin', 'pack01d.bin', 'pack10d.bin', 'pack11d.bin', 'pack12d.bin']
    return {'version': version(), 'archivos': {n: file_sig(obb / n) for n in archivos}}


def huella(ruta, algoritmo):
    with Path(ruta).open('rb') as archivo:
        for datos in iter(lambda: archivo.read(1024 * 1024), b''):
            algoritmo.update(datos)
    return algoritmo.hexdigest()


def md5(ruta):
    return huella(ruta, nuevo_md5())


def content_sig():
    obb = Path(config.OBB)
    datos = obb / 'pack10d.bin'
    paquete = FPD(datos, load_key())
    indice = {entrada['name']: entrada for entrada in paquete.entries}
    catalogos = ('pack/fileinfo_ex_pack.txt', 'pack/fileinfo_etc.txt')
    with datos.open('rb') as archivo:
        resumen = {n: sha256(paquete.read(archivo, indice[n])).hexdigest() for n in catalogos}
    return {'version': version(), 'guion': huella(obb / 'pack00m.bin', sha256()), 'catalogos': resumen}


def fan_sig():
    raiz = Path(config.FAN)
    nombres = (*config.FAN_ARCHIVES, config.FAN_FILTER)
    return {n: file_sig(raiz / n) for n in nombres if (raiz / n).is_file()}


def write_atomic(ruta, datos):
    ruta = Path(ruta)
    with NamedTemporaryFile(dir=ruta.parent, prefix=ruta.name + '.', suffix='.nuevo', delete=False) as salida:
        temporal = Path(salida.name)
        try:
            salida.write(datos)
            salida.flush()
            os.fsync(salida.fileno())
        except OSError:
            salida.close()
            temporal.unlink(missing_ok=True)
            raise
    try:
        temporal.replace(ruta)
    finally:
        temporal.unlink(missing_ok=True)
