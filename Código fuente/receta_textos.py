"""Prepara un manifiesto de traducción para reproducir los cambios desde el juego local."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import epk

from aplicar_textos import aplicar
from anotaciones_ruby import aplicar as aplicar_ruby
from tablas_fate import Tabla


def aplicar_receta(archivo, leer_tabla, *, laboratorio=False, leer_base=None):
    receta = json.loads(archivo.read_text(encoding='utf-8'))
    if receta['version'] != 1 or ((receta['solo_laboratorio'] or receta['pendientes']) and not laboratorio):
        raise ValueError('El manifiesto editorial todavía no se puede aplicar.')
    return aplicar_tablas(receta['tablas'], leer_tabla, leer_base=leer_base), receta['pendientes']


def aplicar_tablas(tablas, leer_tabla, *, leer_base=None):
    resultados = {}
    for ruta, edicion in tablas.items():
        stem = epk.stem_of(ruta)
        local = edicion.get('ruta_base_remastered')
        if local is not None:
            esperada = ruta.replace('/locale/ck/', '/locale/us/', 1)
            if leer_base is None or local != esperada or local == ruta:
                raise ValueError(f'Falta una fuente inglesa compatible para {ruta}.')
            datos = leer_base(local)
        else:
            datos = leer_tabla(ruta)
        inicial = Tabla(epk.decrypt(datos, stem))
        if inicial.huella != edicion['sha256_base']:
            raise ValueError(f'Los datos locales no corresponden a la receta de {ruta}.')
        disponibles = {(f['linea'], f['columna']): f for f in inicial.exportar()}
        cambios = []
        anotaciones = {}
        for campo in edicion['campos']:
            clave = campo['línea'], campo['columna']
            original = disponibles.pop(clave, None)
            if original is None or original['id'] != campo['id']:
                raise ValueError(f'Campo desconocido o duplicado en {ruta}: {clave}')
            cambios.append({**original, 'traduccion': campo['traduccion']})
            if 'ruby' in campo:
                anotaciones[campo['id'], campo['columna']] = campo['ruby']
        if disponibles:
            raise ValueError(f'Faltan campos en el manifiesto de {ruta}.')
        claro = aplicar_ruby(inicial.aplicar(cambios, inicial.huella), anotaciones, Tabla)
        if sha256(claro).hexdigest() != edicion['sha256_español']:
            raise ValueError(f'La edición reproducida de {ruta} difiere de la aprobada.')
        resultados[ruta] = epk.encrypt(claro, stem)
    return resultados


def leer_tablas_complementarias(editorial):
    return json.loads((editorial / 'Revisión complementaria.json').read_text(encoding='utf-8'))


def exportar(banco, revision, salida, *, laboratorio=False):
    proyecto = Path(__file__).resolve().parents[1]
    if laboratorio and not salida.resolve().is_relative_to((proyecto / 'Temporales').resolve()):
        raise ValueError('El manifiesto parcial se guarda dentro de Temporales.')
    tablas = {}
    _, pendientes = aplicar(banco / 'Candidatos editoriales de la restauración.json',
                            revision, banco, epk, Tabla, receta=tablas)
    if pendientes and not laboratorio:
        raise ValueError(f'Faltan {sum(pendientes.values())} campos. No se puede exportar el manifiesto final.')
    complementarias = leer_tablas_complementarias(revision.parent)
    if (tablas.keys() | pendientes.keys()) & complementarias.keys():
        raise ValueError('Hay tablas duplicadas entre las revisiones del guion.')
    tablas.update(complementarias)
    datos = {'version': 1, 'solo_laboratorio': laboratorio, 'tablas': tablas, 'pendientes': pendientes}
    with salida.open('x', encoding='utf-8') as destino:
        json.dump(datos, destino, ensure_ascii=False, separators=(',', ':'))
        destino.write('\n')
    return len(tablas)


def principal():
    import os
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('banco', type=Path)
    cli.add_argument('salida', type=Path)
    cli.add_argument('--laboratorio', action='store_true')
    args = cli.parse_args()
    banco = args.banco.resolve(strict=True)
    os.environ['FHAR_WORK'] = str(banco)
    revision = Path(__file__).with_name('Revisión editorial.json')
    try:
        cantidad = exportar(banco, revision, args.salida, laboratorio=args.laboratorio)
    except (OSError, ValueError) as error:
        cli.exit(1, f'{error}\n')
    print(f'Tablas en el manifiesto: {cantidad}.')


if __name__ == '__main__':
    principal()
