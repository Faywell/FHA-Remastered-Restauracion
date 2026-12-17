"""Prepara insumos del instalador sin copiar guiones, gráficos ni audio del juego."""

import argparse
import json
import os
from pathlib import Path
import pickle
import shutil
from tempfile import TemporaryDirectory

import epk
import fpd
import keys
from preparar_guiones_voces import preparar
from receta_textos import exportar as exportar_textos
from receta_voces import exportar as exportar_voces
from tablas_fate import Tabla


MODULOS = ('assets', 'build', 'cxdec', 'extract', 'fpdw', 'krtext', 'menus',
           'resolve_fan', 'scripts', 'tlg', 'verify', 'xp3')


def exportar(destino, *, laboratorio):
    proyecto = Path(__file__).resolve().parents[1]
    temporales = (proyecto / 'Temporales').resolve()
    if not destino.is_relative_to(temporales) or destino.exists() or not destino.parent.is_dir():
        raise ValueError('Indica una carpeta nueva dentro de Temporales.')
    banco = temporales / 'Banco de referencia'
    os.environ['FHAR_WORK'] = str(banco)
    editorial = Path(__file__).resolve().parent
    referencia = proyecto / 'Recursos en crudo/FHA-Restoration'

    with TemporaryDirectory(prefix='Insumos de prueba ', dir=destino.parent) as temporal:
        raiz = Path(temporal) / 'para empaquetar'
        motor = raiz / 'Núcleo'
        motor.mkdir(parents=True)
        for nombre in MODULOS:
            modulo = f'{nombre}.pyc'
            shutil.copyfile(temporales / 'Núcleo de referencia' / modulo, motor / modulo)
        for dato in (keys.DECRYPTKEY, keys.SOMEKEY):
            nombre = dato['file']
            (raiz / nombre).write_bytes(keys.validar((banco / 'keys' / nombre).read_bytes(), dato))
        shutil.copyfile(editorial / 'Compatibilidad del selector.json', raiz / 'Compatibilidad del selector.json')
        for aviso in ('LICENSE', 'THIRD_PARTY.md'):
            shutil.copyfile(referencia / aviso, raiz / aviso)

        cantidad = exportar_textos(banco, editorial / 'Revisión editorial.json',
                                   raiz / 'Textos españoles.json', laboratorio=laboratorio)
        guiones = pickle.loads((banco / 'Guiones y manifiesto de referencia.pkl').read_bytes())['files']
        informe = json.loads((banco / 'Cotejo reproducible de voces.json').read_text(encoding='utf-8'))
        actores = json.loads((banco / 'Códigos de voz en el Remastered.json').read_text(encoding='utf-8'))
        preparados, plan, pendientes = preparar(guiones, informe, actores, epk, Tabla)
        if pendientes:
            raise ValueError('El plan de voces tiene eventos pendientes de confirmar.')
        exportar_voces(guiones, preparados, plan, raiz / 'Voces identificadas.json')
        raiz.rename(destino)
    return cantidad, len(plan)


def principal():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('destino', type=Path)
    cli.add_argument('--entrega', action='store_true')
    args = cli.parse_args()
    try:
        tablas, voces = exportar(args.destino.resolve(), laboratorio=not args.entrega)
    except (OSError, ValueError) as error:
        cli.exit(1, f'{error}\n')
    print(f'Insumos para el instalador. Tablas completas: {tablas}. Eventos de voz: {voces}.')


if __name__ == '__main__':
    principal()
