"""Reproduce las inserciones de voz sobre guiones generados localmente."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from preparar_guiones_voces import ETIQUETA, intercalar


def aplicar_receta(ruta_receta, leer_guion):
    receta = json.loads(ruta_receta.read_text(encoding='utf-8'))
    if receta['version'] != 1:
        raise ValueError('Versión desconocida del manifiesto de voz.')
    guiones = {}
    plan = {}
    for nombre, ficha in receta['guiones'].items():
        original = leer_guion(nombre)
        if sha256(original).hexdigest() != ficha['sha256_original']:
            raise ValueError(f'Cambió el guion en que se verificaron las voces: {nombre}')
        codigo = 'utf-8-sig' if original.startswith(b'\xef\xbb\xbf') else 'utf-8'
        lineas = original.decode(codigo).splitlines(keepends=True)
        ubicaciones = defaultdict(list)
        for i, linea in enumerate(lineas):
            etiqueta = ETIQUETA.fullmatch(linea)
            if etiqueta:
                ubicaciones[etiqueta.group(1)].append(i)

        operaciones = {}
        for evento in ficha['eventos']:
            etiqueta = evento['etiqueta']
            indices = ubicaciones[etiqueta]
            if len(indices) != 1 or indices[0] in operaciones:
                raise ValueError(f'No se puede identificar el evento de voz {etiqueta}.')
            if not re.fullmatch(r'fha_[0-9a-f]{18}', evento['storage']) or not re.fullmatch(r'[\w/・ー]+', evento['personaje']):
                raise ValueError(f'El manifiesto de voz contiene un identificador inválido: {etiqueta}')
            operaciones[indices[0]] = evento['storage'], evento['personaje']
            plan[nombre, etiqueta] = evento
        ensamblado = intercalar(lineas, operaciones, codigo)
        if sha256(ensamblado).hexdigest() != ficha['sha256_con_voces']:
            raise ValueError(f'Cambió la preparación de voces que estaba verificada: {nombre}')
        guiones[nombre] = ensamblado
    return guiones, plan


def exportar(guiones, guiones_con_voz, plan, destino):
    por_guion = defaultdict(list)
    for evento in plan.values():
        nombre = evento['guion']
        por_guion[nombre].append({k: v for k, v in evento.items() if k != 'guion'})
    if set(por_guion) != set(guiones_con_voz):
        raise ValueError('El plan de audio no coincide con los guiones verificados.')
    receta = {'version': 1, 'guiones': {
        nombre: {'sha256_original': sha256(guiones[nombre]).hexdigest(),
                 'sha256_con_voces': sha256(guiones_con_voz[nombre]).hexdigest(),
                 'eventos': eventos}
        for nombre, eventos in por_guion.items()
    }}
    with Path(destino).open('x', encoding='utf-8') as archivo:
        json.dump(receta, archivo, ensure_ascii=False, separators=(',', ':'))
        archivo.write('\n')
