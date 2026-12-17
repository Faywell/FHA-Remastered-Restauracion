"""Empaqueta las tablas españolas revisadas para el ensamblador de restauración."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import pickle
from anotaciones_ruby import aplicar as aplicar_ruby


def aplicar(candidatos, correcciones, banco, epk, tabla_cls, *, leer_tabla=None, receta=None):
    guiones = pickle.loads((banco / 'Guiones y manifiesto de referencia.pkl').read_bytes())
    menus = pickle.loads((banco / 'Menús de referencia.pkl').read_bytes())
    recursos = {**guiones['ck_en'], **menus['ck_en']}
    candidatos = json.loads(candidatos.read_text(encoding='utf-8'))
    correcciones = json.loads(correcciones.read_text(encoding='utf-8-sig'))
    if set(recursos) != set(candidatos) or set(correcciones) - set(candidatos):
        raise ValueError('Los recursos y el inventario editorial no corresponden al mismo lote.')

    salida = {}
    pendientes = {}
    for ruta, filas in candidatos.items():
        stem = epk.stem_of(ruta)
        esperado = epk.decrypt(recursos[ruta], stem)
        if leer_tabla is not None and epk.decrypt(leer_tabla(ruta), stem) != esperado:
            raise ValueError(f'La tabla de origen difiere del inventario editorial: {ruta}')
        tabla = tabla_cls(esperado)
        aportes = {}
        for aporte in correcciones.get(ruta, []):
            clave = aporte['id'], aporte['columna']
            if clave in aportes:
                raise ValueError(f'Edición duplicada: {ruta}, {clave}')
            aportes[clave] = aporte
        cambios = []
        anotaciones = {}
        pendientes_tabla = 0
        for fila in filas:
            campo = fila['id'], fila['columna']
            aporte = aportes.pop(campo, None)
            if aporte:
                if aporte['fuente_inglesa'] != fila['fuente_inglesa']:
                    raise ValueError(f'La fuente inglesa cambió: {ruta}, {campo}')
                fila = {**fila, 'traduccion': aporte['traduccion']}
                if 'ruby' in aporte:
                    anotaciones[campo] = aporte['ruby']
            if not fila['traduccion']:
                pendientes_tabla += 1
            cambios.append(fila)
        if aportes:
            raise ValueError(f'Las correcciones incluyen campos ausentes: {ruta}')
        if pendientes_tabla:
            pendientes[ruta] = pendientes_tabla
        claro = tabla.aplicar(cambios, tabla.huella)
        claro = aplicar_ruby(claro, anotaciones, tabla_cls)
        cifrado = epk.encrypt(claro, stem)
        if epk.decrypt(cifrado, stem) != claro:
            raise ValueError(f'La comprobación de ida y vuelta de EPK falló: {ruta}')
        salida[ruta] = cifrado
        if receta is not None and not pendientes_tabla:
            receta[ruta] = {
                'sha256_base': tabla.huella,
                'sha256_español': sha256(claro).hexdigest(),
                'campos': [
                    {'línea': fila['linea'], 'id': fila['id'], 'columna': fila['columna'],
                     'traduccion': fila['traduccion'],
                     **({'ruby': anotaciones[(fila['id'], fila['columna'])]}
                        if (fila['id'], fila['columna']) in anotaciones else {})}
                    for fila in cambios
                ],
            }
    return salida, pendientes


def principal():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('correcciones', type=Path)
    cli.add_argument('salida', type=Path)
    args = cli.parse_args()
    proyecto = Path(__file__).resolve().parents[1]
    banco = proyecto / 'Temporales/Banco de referencia'
    import epk
    from tablas_fate import Tabla

    tablas, pendientes = aplicar(banco / 'Candidatos editoriales de la restauración.json',
                                 args.correcciones, banco, epk, Tabla)
    if pendientes:
        raise SystemExit(f'Faltan {sum(pendientes.values())} campos en {len(pendientes)} tablas. No se produjo un paquete.')
    with args.salida.open('xb') as archivo:
        pickle.dump(tablas, archivo)


if __name__ == '__main__':
    principal()
