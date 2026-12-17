"""Asocia voces japonesas cotejadas a sus etiquetas del guion de restauración."""

from collections import defaultdict
from hashlib import sha256
import re
from pathlib import PurePosixPath


ALMACEN = re.compile(r'\b(?:storage)=(?:"([^"]+)"|([^\s\[\]]+))')
PERSONAJE = re.compile(r'\b(?:name)=(?:"([^"]+)"|([^\s\[\]]+))')
COMANDO_VOZ = re.compile(r'@say[^\r\n]+|\[say\s+[^\]]+\]')
ETIQUETA = re.compile(r'\s*\$\$\$(.+?)\$\$\$\s*(?:;;.*)?\s*$')
CODIGO = re.compile(r'(?:^|_)([a-z]{2,5})_[0-9][0-9a-z]*$')


def codigo_voz(nombre):
    coincidencia = CODIGO.search(PurePosixPath(nombre.casefold()).stem)
    return coincidencia.group(1) if coincidencia else None


def valor(m):
    return next(g for g in m.groups() if g) if m else None


def actores_del_guion(lineas):
    actores = defaultdict(set)
    for linea in lineas:
        for comando in COMANDO_VOZ.finditer(linea):
            storage = valor(ALMACEN.search(comando.group()))
            actor = valor(PERSONAJE.search(comando.group()))
            if storage and actor:
                actores[codigo_voz(storage)].add(actor)
    return actores


def intercalar(lineas, operaciones, codificacion):
    salida = []
    for indice, linea in enumerate(lineas):
        if indice in operaciones:
            storage, actor = operaciones[indice]
            salto = '\r\n' if linea.endswith('\r\n') else '\n'
            salida.append(f'@say storage={storage} name={actor}{salto}')
        salida.append(linea)
    return ''.join(salida).encode(codificacion)


def preparar(guiones, informe, actores, epk, tabla_cls):
    salidas = {}
    incorporadas = {}
    pendientes = {}
    for tabla, origenes in informe['cotejo_estricto_en_origen'].items():
        ubicacion = informe['ubicaciones_en_guiones'].get(tabla)
        if not ubicacion:
            continue
        ruta = ubicacion['guion']
        datos = guiones[ruta]
        codificacion = 'utf-8-sig' if datos.startswith(b'\xef\xbb\xbf') else 'utf-8'
        lineas = datos.decode(codificacion).splitlines(keepends=True)
        voces_locales = actores_del_guion(lineas)
        tabla_local = tabla_cls(epk.decrypt(guiones[tabla], epk.stem_of(tabla)))
        columna = tabla_local.columnas.index('label')
        etiquetas = {campos[0]: ETIQUETA.fullmatch(campos[columna]).group(1)
                     for campos, _ in tabla_local.filas.values() if ETIQUETA.fullmatch(campos[columna])}
        operaciones = {}
        for identificador, origen in origenes.items():
            registro = ubicacion['registros'].get(identificador, {})
            if not origen['evento_unico_confirmado'] or registro.get('estado') != 'sin voz previa':
                continue
            archivo = informe['candidatas'][tabla][identificador]
            codigo = codigo_voz(archivo)
            opciones = set(actores.get(codigo, {}))
            if not opciones:
                opciones = set(voces_locales[codigo])
            elif len(opciones) != 1:
                opciones &= voces_locales[codigo]
            if len(opciones) != 1:
                pendientes[f'{tabla}:{identificador}'] = 'nombre del interlocutor ambiguo'
                continue
            actor = next(iter(opciones))
            if not re.fullmatch(r'[\w/・ー]+', actor):
                raise ValueError(f'Nombre de interlocutor incompatible: {ruta} {identificador}')
            indice = registro['línea_en_guion'] - 1
            etiqueta = ETIQUETA.fullmatch(lineas[indice])
            if not etiqueta or etiqueta.group(1) != etiquetas.get(identificador) or indice in operaciones:
                raise ValueError(f'Cambiaron las etiquetas del guion: {ruta} {identificador}')
            huella = informe['archivos_leídos'][archivo]['sha256']
            storage = 'fha_' + sha256(archivo.lower().encode('utf-8')).hexdigest()[:18]
            operaciones[indice] = storage, actor
            incorporadas[f'{tabla}:{identificador}'] = {
                'guion': ruta, 'etiqueta': etiqueta.group(1), 'personaje': actor,
                'storage': storage, 'audio_2005': archivo, 'sha256_audio_2005': huella,
            }
        if operaciones:
            salidas[ruta] = intercalar(lineas, operaciones, codificacion)
    return salidas, incorporadas, pendientes
