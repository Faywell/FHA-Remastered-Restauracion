"""Instala o retira únicamente los dos paquetes de restauración en Windows."""

from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import shutil
import stat
from uuid import UUID, uuid4
from entradas_locales import remastered_desde_marcador
from progreso_instalacion import sin_avance


PAQUETES = ('patch00m.bin', 'patch01d.bin')
MODOS = ('original', 'sin_mosaicos')


def huella(ruta):
    try:
        datos = ruta.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(datos.st_mode) or datos.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f'Ruta incompatible: {ruta.name}')
    sha = hashlib.sha256()
    with ruta.open('rb') as entrada:
        for bloque in iter(lambda: entrada.read(1024 * 1024), b''):
            sha.update(bloque)
    return sha.hexdigest()


def comprobar_estado(datos):
    if datos is None:
        return datos
    archivos = datos['archivos']
    if (datos['modo'] not in MODOS or set(archivos) != set(PAQUETES)
            or any(not isinstance(sha, str) or len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha)
                   for sha in archivos.values())):
        raise ValueError('El estado de la restauración no es válido.')
    return datos


def estado(ruta):
    if huella(ruta) is None:
        return None
    return comprobar_estado(json.loads(ruta.read_text(encoding='utf-8')))


def guardar(ruta, datos):
    borrador = ruta.with_suffix(f'.{uuid4().hex}.nuevo')
    with borrador.open('x', encoding='utf-8') as archivo:
        json.dump(datos, archivo)
        archivo.flush()
        os.fsync(archivo.fileno())
    borrador.replace(ruta)


def directorio_local(obb):
    zona = obb / '.fate-restauracion'
    zona.mkdir(exist_ok=True)
    if zona.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('La carpeta de trabajo de la restauración está enlazada a otra ubicación.')
    return zona


@contextmanager
def exclusividad(zona):
    archivo = zona / 'operacion.lock'
    huella(archivo)
    with archivo.open('a+b') as bloqueo:
        bloqueo.seek(0)
        try:
            msvcrt.locking(bloqueo.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError('Ya hay una operación de restauración activa en esta instalación.') from error
        try:
            yield
        finally:
            bloqueo.seek(0)
            msvcrt.locking(bloqueo.fileno(), msvcrt.LK_UNLCK, 1)


def verificar_paquetes(obb, actual):
    archivo_esperado = actual['archivos'] if actual else {}
    for nombre in PAQUETES:
        if huella(obb / nombre) != archivo_esperado.get(nombre):
            raise ValueError(f'{nombre} existe con contenido ajeno, falta o cambió desde la última instalación.')


def resolver(obb, zona):
    diario = zona / 'pendiente.json'
    if huella(diario) is None:
        return
    datos = json.loads(diario.read_text(encoding='utf-8'))
    fase = zona / str(UUID(datos['operacion']))
    if fase.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('La ruta temporal de la operación no es válida.')
    anterior, siguiente = comprobar_estado(datos['anterior']), comprobar_estado(datos['siguiente'])
    viejo = anterior['archivos'] if anterior else {}
    nuevo = siguiente['archivos'] if siguiente else {}
    reemplazados = datos.get("reemplazados")
    acciones = []
    for nombre in PAQUETES:
        activo, retiro, preparado = obb / nombre, fase / (nombre + '.antes'), fase / (nombre + '.listo')
        instalado = huella(activo)
        if reemplazados is not None:
            listo = huella(preparado)
            if listo is None and instalado == nuevo[nombre]:
                continue
            if listo != nuevo[nombre] or instalado != reemplazados[nombre]:
                raise ValueError(f'{nombre} cambió durante la reinstalación.')
            acciones.append((preparado, activo))
            continue
        if instalado == nuevo.get(nombre):
            continue
        if instalado == viejo.get(nombre) and instalado is not None:
            if huella(retiro) is not None:
                raise ValueError(f'Hay dos versiones anteriores de {nombre}.')
            acciones.append((activo, retiro))
        elif instalado is not None or huella(retiro) != viejo.get(nombre):
            raise ValueError(f'No se puede recuperar un cambio ajeno en {nombre}.')
        if siguiente:
            if huella(preparado) != nuevo[nombre]:
                raise ValueError(f'La copia preparada de {nombre} cambió durante la operación.')
            acciones.append((preparado, activo))
    for origen, destino in acciones:
        if reemplazados is None:
            origen.rename(destino)
        else:
            origen.replace(destino)
    verificar_paquetes(obb, siguiente)
    archivo_estado = zona / 'instalado.json'
    if siguiente:
        if estado(archivo_estado) != siguiente:
            guardar(archivo_estado, siguiente)
    else:
        archivo_estado.unlink(missing_ok=True)
    for nombre in PAQUETES:
        for sufijo, esperado in (('.antes', viejo.get(nombre)), ('.listo', nuevo.get(nombre))):
            temporal = fase / (nombre + sufijo)
            if esperado and huella(temporal) == esperado:
                temporal.unlink()
    diario.unlink()
    fase.rmdir()


def consultar(archivo_remastered):
    """Devuelve el modo instalado y verifica sus archivos sin crear respaldos."""
    obb = remastered_desde_marcador(archivo_remastered) / Path(archivo_remastered).parent.name
    zona = obb / '.fate-restauracion'
    if zona.exists() and zona.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('La carpeta de estado de la restauración está enlazada a otra ubicación.')
    if huella(zona / 'pendiente.json') is not None:
        return 'recuperación pendiente'
    actual = estado(zona / 'instalado.json')
    if actual:
        dañado = any(huella(obb / nombre) != actual['archivos'][nombre] for nombre in PAQUETES)
        return actual['modo'] + ('-reparar' if dañado else '')
    verificar_paquetes(obb, None)
    return 'desactivada'


def copiar_preparado(origen, destino, esperado, *, enlazar=False):
    if enlazar:
        try:
            os.link(origen, destino)
        except OSError:
            pass
    if not destino.exists():
        with origen.open('rb') as fuente, destino.open('xb') as salida:
            shutil.copyfileobj(fuente, salida)
            salida.flush()
            os.fsync(salida.fileno())
    if huella(destino) != esperado:
        raise ValueError(f'La copia preparada no coincide: {destino.name}.')


def ejecutar(archivo_remastered, preparados=None, modo=None, *, huellas_esperadas=None,
             reinstalar=False, avance=sin_avance):
    """Recibe el marcador obb/pack00m.bin y un par preparado, o lo retira con modo=None."""
    obb = remastered_desde_marcador(archivo_remastered) / Path(archivo_remastered).parent.name
    zona = directorio_local(obb)
    with exclusividad(zona):
        resolver(obb, zona)
        avance(.10)
        anterior = estado(zona / 'instalado.json')
        reemplazados = None
        if reinstalar:
            if anterior is None or modo not in MODOS:
                raise ValueError('La reinstalación requiere una restauración registrada y un modo válido.')
            reemplazados = {nombre: huella(obb / nombre) for nombre in PAQUETES}
        else:
            verificar_paquetes(obb, anterior)
        avance(.30)
        operacion = str(uuid4())
        fase = zona / operacion
        if modo is None:
            if anterior is None:
                return
            siguiente = None
        else:
            if modo not in MODOS or preparados is None:
                raise ValueError('Selecciona un modo de restauración válido.')
            preparados = Path(preparados)
            huellas = {nombre: huella(preparados / nombre) for nombre in PAQUETES}
            if any(not sha for sha in huellas.values()):
                raise ValueError('Falta uno de los dos paquetes preparados.')
            if huellas_esperadas is not None and huellas != huellas_esperadas:
                raise ValueError('La preparación cambió desde su comprobación.')
            siguiente = {'modo': modo, 'archivos': huellas}
            if anterior == siguiente and not reinstalar:
                return
        avance(.50)
        fase.mkdir()
        try:
            if siguiente:
                for indice, nombre in enumerate(PAQUETES, 1):
                    listo = fase / (nombre + '.listo')
                    copiar_preparado(preparados / nombre, listo, huellas[nombre])
                    avance(.50 + .15 * indice)
            avance(.82)
            diario = {'operacion': operacion, 'anterior': anterior, 'siguiente': siguiente}
            if reemplazados is not None:
                diario['reemplazados'] = reemplazados
            guardar(zona / 'pendiente.json', diario)
        except (OSError, ValueError):
            for nombre in PAQUETES:
                (fase / (nombre + '.listo')).unlink(missing_ok=True)
            fase.rmdir()
            raise
        resolver(obb, zona)
        avance(1)
