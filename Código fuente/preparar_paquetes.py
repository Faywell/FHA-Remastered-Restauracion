"""Compone el par de restauración a partir de artefactos generados localmente."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from aplicar_textos import aplicar
from componer_audio import planificar_audio
from componer_paquete import componer
from entradas_locales import origen_desde_data, remastered_desde_marcador
from selector_restauracion import construir as construir_selector
from paquetes_fate import extraer_entrada, leer_indice
from progreso_instalacion import Fase, sin_avance
from receta_textos import aplicar_receta, aplicar_tablas, leer_tablas_complementarias
from rotulos_restaurados import construir as construir_rotulos_restaurados


VARIANTES = {'original': 'original', 'sin_mosaicos': 'demosaic'}
GUION_0260 = 'root/data/kag/裏マップ-01.ks'


def ajustar_ventana_0260(guion):
    """Separa el diálogo previo a la transición del pasaje posterior."""
    lineas = guion.splitlines(keepends=True)
    ancla = b'$$$message_0260_0041_0004$$$'
    indices = [i for i, linea in enumerate(lineas) if linea.startswith(ancla)]
    if len(indices) != 1:
        raise ValueError('No se encontró la ventana esperada del episodio 0260.')
    indice = indices[0] + 1
    salto = lineas[indice - 1]
    final = b'\r\n' if salto.endswith(b'\r\n') else b'\n'
    lineas.insert(indice, b'@p' + final)
    return b''.join(lineas)


def huella(ruta):
    with ruta.open('rb') as archivo:
        resumen = sha256()
        for datos in iter(lambda: archivo.read(1024 * 1024), b''):
            resumen.update(datos)
    return resumen.hexdigest()


def preparar(juego, banco, editorial, destino, modo, laboratorio=False, *,
             base_generada=None, origen_2005=None, ffmpeg=None,
             receta_editorial=None, receta_sonora=None, zona_laboratorio=None, informar=sin_avance):
    if (origen_2005 is None) != (ffmpeg is None):
        raise ValueError('Indica data.xp3 y el codificador si vas a recuperar las voces.')
    base_generada = base_generada or banco
    proyecto = Path(__file__).resolve().parents[1]
    raiz_pruebas = (zona_laboratorio or proyecto / 'Temporales').resolve()
    if laboratorio and not destino.resolve().is_relative_to(raiz_pruebas):
        raise ValueError('Los paquetes incompletos solo pueden quedar en el laboratorio del proyecto.')
    if destino.exists() or not destino.parent.is_dir():
        raise ValueError('Indica una carpeta de salida nueva cuyo directorio superior exista.')
    os.environ['FHAR_WORK'] = str(base_generada)
    import epk
    from tablas_fate import Tabla

    revision = editorial / 'Revisión editorial.json'
    receta = json.loads((editorial / 'Compatibilidad del selector.json').read_text(encoding='utf-8-sig'))
    referencia = base_generada / 'cache/patch00m.en.bin'
    datos = base_generada / f'cache/patch01d.{VARIANTES[modo]}.bin'
    clave = (base_generada / 'keys/decryptKey.bin').read_bytes()
    sonido, voces = {}, None
    marcador = juego / 'obb/pack00m.bin'
    with referencia.open('rb') as base, marcador.open('rb') as remastered:
        _, _, indice_base = leer_indice(base, referencia.stat().st_size, clave)
        _, _, indice = leer_indice(remastered, marcador.stat().st_size, clave)

        def leer_recurso(ruta):
            if ruta not in indice_base:
                raise ValueError(f'Falta un recurso de referencia: {ruta}')
            return extraer_entrada(base, indice_base[ruta], clave)

        def leer_remastered(ruta):
            if ruta not in indice:
                raise ValueError(f'Falta un recurso del Remastered: {ruta}')
            return extraer_entrada(remastered, indice[ruta], clave)

        if receta_editorial is None:
            traducciones, pendientes = aplicar(banco / 'Candidatos editoriales de la restauración.json',
                                              revision, banco, epk, Tabla, leer_tabla=leer_recurso)
            traducciones.update(aplicar_tablas(leer_tablas_complementarias(editorial),
                                               leer_recurso, leer_base=leer_remastered))
        else:
            traducciones, pendientes = aplicar_receta(receta_editorial, leer_recurso,
                                                      laboratorio=laboratorio, leer_base=leer_remastered)
        if pendientes and not laboratorio:
            raise ValueError(f'Faltan {sum(pendientes.values())} campos en {len(pendientes)} tablas. Se conserva la instalación actual.')
        completas = {ruta: contenido for ruta, contenido in traducciones.items() if ruta not in pendientes}
        total_tablas = len(completas)
        if origen_2005 is not None:
            informar(58, Fase.VOCES)
            guiones, sonido, voces = planificar_audio(
                origen_2005, juego, banco, ffmpeg, clave, leer_guion=leer_recurso, receta=receta_sonora,
                avance=lambda fraccion: informar(58 + 27 * fraccion, Fase.VOCES))
            completas.update(guiones)
        guion_0260 = completas.get(GUION_0260)
        if guion_0260 is None:
            guion_0260 = leer_recurso(GUION_0260)
        completas[GUION_0260] = ajustar_ventana_0260(guion_0260)
        selector = construir_selector(leer_remastered, epk, Tabla, receta)

        def leer_editado(ruta):
            return completas[ruta] if ruta in completas else leer_recurso(ruta)

        completas.update(construir_rotulos_restaurados(leer_editado, leer_remastered, epk))
    completas.update(selector)
    informar(86, Fase.PAQUETES)

    with TemporaryDirectory(prefix='fha-componer-', dir=destino.parent) as temporal:
        preparado = Path(temporal) / 'paquetes'
        preparado.mkdir()
        cantidad = componer(referencia, preparado / 'patch00m.bin', clave, completas)
        copia = preparado / 'patch01d.bin'
        if sonido:
            voces['recursos_patch01d'] = componer(datos, copia, clave, sonido, prefijo='pack/')
            sha = huella(copia)
        else:
            shutil.copyfile(datos, copia)
            sha = huella(copia)
            if sha != huella(datos):
                raise ValueError('El paquete gráfico copiado difiere del archivo generado localmente.')
        informe = {
            'modo': modo,
            'solo_laboratorio': laboratorio,
            'recursos_verificados': cantidad,
            'tablas_espanolas': total_tablas,
            'voces': voces,
            'campos_pendientes': sum(pendientes.values()),
            'sha256': {'patch00m.bin': huella(preparado / 'patch00m.bin'), 'patch01d.bin': sha},
        }
        (preparado / 'Comprobación de paquetes.json').write_text(
            json.dumps(informe, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        preparado.rename(destino)
    return informe


def principal():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pack00m', type=Path)
    cli.add_argument('banco', type=Path)
    cli.add_argument('destino', type=Path)
    cli.add_argument('--modo', choices=VARIANTES, required=True)
    cli.add_argument('--laboratorio', action='store_true')
    cli.add_argument('--base-generada', type=Path)
    cli.add_argument('--data-xp3', type=Path)
    cli.add_argument('--ffmpeg', type=Path)
    cli.add_argument('--receta-editorial', type=Path)
    cli.add_argument('--receta-voces', type=Path)
    args = cli.parse_args()
    editorial = Path(__file__).resolve().parent
    try:
        informe = preparar(remastered_desde_marcador(args.pack00m), args.banco.resolve(strict=True),
                           editorial, args.destino.absolute(), args.modo, args.laboratorio,
                           base_generada=args.base_generada,
                           origen_2005=origen_desde_data(args.data_xp3) if args.data_xp3 else None,
                           ffmpeg=args.ffmpeg, receta_editorial=args.receta_editorial,
                           receta_sonora=args.receta_voces)
    except (OSError, ValueError) as error:
        cli.exit(1, f'{error}\n')
    print(json.dumps(informe, ensure_ascii=False))


if __name__ == '__main__':
    principal()
