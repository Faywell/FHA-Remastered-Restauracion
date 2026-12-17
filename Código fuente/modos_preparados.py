"""Conserva los modos ya preparados para activarlos sin recomponer el parche."""
from hashlib import sha256
import re
import stat
from uuid import uuid4

from instalar_paquetes import (
    MODOS, PAQUETES, copiar_preparado, directorio_local, ejecutar, estado, exclusividad, guardar, huella,
)
from progreso_instalacion import sin_avance


NOMBRE = re.compile(r'preparado-(original|sin_mosaicos)-[a-f0-9]{20}')


def firma_de_preparacion(juego, insumos):
    """La instalación y el motor deben corresponder a la preparación guardada."""
    suma = sha256(b'fha-restauracion-v2')
    archivos = (juego / 'dep.dat', juego / 'ver.dat', insumos / 'Textos españoles.json',
                insumos / 'Voces identificadas.json', insumos / 'Compatibilidad del selector.json',
                insumos / 'decryptKey.bin', insumos / 'SomeKey.bin')
    for archivo in archivos:
        huella_archivo = huella(archivo)
        if huella_archivo is None and archivo.name != 'ver.dat':
            return None
        suma.update((huella_archivo or '-').encode('ascii'))
    return suma.hexdigest()[:20]


def carpeta(obb, modo, firma):
    if modo not in MODOS or not firma:
        raise ValueError('No se puede identificar una preparación compatible.')
    return obb / '.fate-restauracion' / f'preparado-{modo}-{firma}'


def ficha(ruta):
    try:
        info = ruta.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('La carpeta de preparación guardada no es una ruta física.')
    return estado(ruta / 'preparado.json')


def buscar(obb, modo, firma):
    if not firma:
        return None
    ruta = carpeta(obb, modo, firma)
    if ruta.parent.exists() and ruta.parent.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('La carpeta de estado de la restauración está enlazada a otra ubicación.')
    datos = ficha(ruta)
    if datos is None:
        return None
    if datos['modo'] != modo:
        raise ValueError('El modo guardado no coincide con la preparación.')
    return ruta, datos['archivos']


def disponibilidades(obb, firma):
    return sum(1 << i for i, modo in enumerate(MODOS) if buscar(obb, modo, firma))


def conservar(marcador, modo, firma, preparados, huellas):
    zona = directorio_local(marcador.parent)
    destino = carpeta(marcador.parent, modo, firma)
    with exclusividad(zona):
        anterior = ficha(destino)
        if anterior and all(huella(destino / nombre) == anterior['archivos'][nombre] for nombre in PAQUETES):
            return
        temporal = zona / f'preparando-{uuid4().hex}'
        temporal.mkdir()
        try:
            for nombre in PAQUETES:
                copiar_preparado(preparados / nombre, temporal / nombre, huellas[nombre], enlazar=True)
            guardar(temporal / 'preparado.json', {'modo': modo, 'archivos': huellas})
            if anterior:
                for nombre in (*PAQUETES, 'preparado.json'):
                    (temporal / nombre).replace(destino / nombre)
            else:
                temporal.rename(destino)
        finally:
            if temporal.exists():
                for nombre in (*PAQUETES, 'preparado.json'):
                    (temporal / nombre).unlink(missing_ok=True)
                temporal.rmdir()


def activar(marcador, modo, firma, *, reinstalar=False, avance=sin_avance):
    preparados = buscar(marcador.parent, modo, firma)
    if preparados is None:
        return None
    ruta, huellas = preparados
    if reinstalar and any(huella(ruta / nombre) != huellas[nombre] for nombre in PAQUETES):
        return None
    ejecutar(marcador, ruta, modo, huellas_esperadas=huellas, reinstalar=reinstalar, avance=avance)
    return huellas


def retirar_preparaciones(obb, *, avance=sin_avance):
    zona = obb / '.fate-restauracion'
    if not zona.is_dir():
        return
    zona = directorio_local(obb)
    with exclusividad(zona):
        candidatas = [ruta for ruta in zona.iterdir() if NOMBRE.fullmatch(ruta.name)]
        for indice, ruta in enumerate(candidatas):
            avance(indice / len(candidatas))
            coincidencia = NOMBRE.fullmatch(ruta.name)
            datos = ficha(ruta)
            if datos is None or datos['modo'] != coincidencia.group(1):
                continue
            esperados = {'preparado.json', *PAQUETES}
            if {p.name for p in ruta.iterdir()} != esperados:
                continue
            if any(huella(ruta / nombre) != datos['archivos'][nombre] for nombre in PAQUETES):
                continue
            for nombre in PAQUETES:
                (ruta / nombre).unlink()
            (ruta / 'preparado.json').unlink()
            ruta.rmdir()
        avance(1)
