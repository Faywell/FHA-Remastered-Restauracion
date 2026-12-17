"""Ensambla y comprueba voces locales sobre un par de paquetes de laboratorio."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from codificar_voces import VELOCIDADES, ampliar_catalogo, codificar
from componer_paquete import componer
from entradas_locales import origen_desde_data, remastered_desde_marcador
from paquetes_fate import extraer_entrada, leer_indice
from preparar_guiones_voces import preparar
from progreso_instalacion import sin_avance


def catalogos(juego, clave):
    with ExitStack() as abiertos:
        contenedores = {}
        for velocidad in VELOCIDADES:
            sufijo = '' if velocidad == 100 else str(velocidad)
            numero = 10 if velocidad == 100 else 12
            if numero not in contenedores:
                ruta = juego / 'obb' / f'pack{numero:02d}d.bin'
                archivo = abiertos.enter_context(ruta.open('rb'))
                _, _, indice = leer_indice(archivo, ruta.stat().st_size, clave)
                contenedores[numero] = archivo, indice
            archivo, indice = contenedores[numero]
            ruta = f'pack/fileinfo_voice{sufijo}.txt'
            yield velocidad, ruta, extraer_entrada(archivo, indice[ruta], clave)


def planificar_audio(origen_2005, remastered, banco, ffmpeg, clave, *, leer_guion=None, receta=None,
                     avance=sin_avance):
    from hashlib import sha256
    import pickle
    
    proyecto = Path(__file__).resolve().parents[1]
    os.environ['FHAR_WORK'] = str(banco)
    import epk
    import extract
    import xp3
    from tablas_fate import Tabla

    archivo = 'patch_voice.xp3'
    fan = extract.Fan(str(origen_2005))
    fan.index[archivo] = {e['name'].replace('\\', '/').lower(): e
                          for e in xp3.entries(str(origen_2005 / archivo))}
    if receta is not None:
        from receta_voces import aplicar_receta
        guiones_con_voz, plan = aplicar_receta(receta, leer_guion)
        pendientes = {}
    else:
        informe = json.loads((banco / 'Cotejo reproducible de voces.json').read_text(encoding='utf-8'))
        actores = json.loads((banco / 'Códigos de voz en el Remastered.json').read_text(encoding='utf-8'))
        guiones = pickle.loads((banco / 'Guiones y manifiesto de referencia.pkl').read_bytes())['files']
        guiones_con_voz, plan, pendientes = preparar(guiones, informe, actores, epk, Tabla)
        if pendientes:
            raise ValueError('Hay eventos de voz con personaje sin verificar.')
        if leer_guion is not None:
            for ruta in guiones_con_voz:
                if leer_guion(ruta) != guiones[ruta]:
                    raise ValueError(f'El guion de origen cambió desde la revisión de voces: {ruta}')
    clips = {}
    for evento in plan.values():
        storage = evento['storage']
        if storage in clips:
            continue
        datos = fan.read(archivo, evento['audio_2005'])
        if sha256(datos).hexdigest() != evento['sha256_audio_2005']:
            raise ValueError(f'Cambió el audio de origen: {evento["audio_2005"]}')
        clips[storage] = datos

    cambios = {}
    completados = 0
    total = len(clips) * len(VELOCIDADES)

    def codificar_clips(velocidad):
        nonlocal completados
        for storage, datos in clips.items():
            fcd, _ = codificar(datos, velocidad, ffmpeg)
            completados += 1
            avance(completados / total)
            yield storage, fcd

    for velocidad, ruta, catalogo in catalogos(remastered, clave):
        binario, datos, ampliado = ampliar_catalogo(catalogo, codificar_clips(velocidad), velocidad)
        cambios[ruta], cambios[binario] = ampliado, datos

    return guiones_con_voz, cambios, {
        'eventos_de_voz': len(plan),
        'eventos_sin_personaje_verificado': len(pendientes),
        'audios_distintos': len(clips),
        'velocidades': VELOCIDADES,
    }


def construir(origen_2005, remastered, banco, preparados, destino, ffmpeg):
    proyecto = Path(__file__).resolve().parents[1]
    laboratorio = (proyecto / 'Temporales').resolve()
    if not destino.resolve().is_relative_to(laboratorio) or destino.exists():
        raise ValueError('La salida de esta prueba debe ser una carpeta nueva dentro de Temporales.')
    clave = (banco / 'keys/decryptKey.bin').read_bytes()
    guiones_con_voz, cambios, comprobacion = planificar_audio(origen_2005, remastered, banco, ffmpeg, clave)

    with TemporaryDirectory(prefix='fha-audio-', dir=destino.parent) as temporal:
        salida = Path(temporal) / 'paquetes'
        salida.mkdir()
        recursos_main = componer(preparados / 'patch00m.bin', salida / 'patch00m.bin',
                                clave, guiones_con_voz)
        recursos_datos = componer(preparados / 'patch01d.bin', salida / 'patch01d.bin',
                                 clave, cambios, prefijo='pack/')
        comprobacion.update(solo_laboratorio=True, recursos_patch00m=recursos_main,
                             recursos_patch01d=recursos_datos)
        (salida / 'Comprobación de voces.json').write_text(
            json.dumps(comprobacion, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        salida.rename(destino)
    return comprobacion


def principal():
    cli = argparse.ArgumentParser(description=__doc__)
    for nombre in ('data_xp3', 'pack00m', 'banco', 'preparados', 'destino'):
        cli.add_argument(nombre, type=Path)
    cli.add_argument('--ffmpeg', type=Path, default=shutil.which('ffmpeg'))
    args = cli.parse_args()
    if args.ffmpeg is None:
        cli.error('No se encontró FFmpeg para elaborar el audio en esta copia de laboratorio.')
    try:
        resultado = construir(
            origen_desde_data(args.data_xp3), remastered_desde_marcador(args.pack00m),
            args.banco.resolve(strict=True), args.preparados.resolve(strict=True),
            args.destino.absolute(), args.ffmpeg.absolute())
    except (OSError, ValueError) as error:
        cli.exit(1, f'{error}\n')
    print(json.dumps(resultado, ensure_ascii=False))


if __name__ == '__main__':
    principal()
