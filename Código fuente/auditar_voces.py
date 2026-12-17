"""Busca referencias de voz comprobables en líneas restauradas del guion."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import pickle
import re
from unicodedata import normalize


# Aquí coinciden las frases japonesa anterior y posterior, además de la propia réplica.
REPLICAS_BREVES = {
    ('4b97lf7cn4pegi7guhebho7fhh', '46273'): 'ngh0208_kar_00858',
    ('4b97lf7cn4pegi7guhebho7fhh', '46274'): 'ngh0208_kar_0085c',
    ('6c1an84l3tltgi77ksboi76ld2', '46320'): 'emimp20_rad_04102',
}


def nombre_voz(texto):
    return PurePosixPath(texto.replace('\\', '/')).stem.casefold()


def texto_visible(texto, scripts):
    return ' '.join(normalize('NFC', scripts.TAG_RE.sub('', texto)).split())


def ubicacion_en_guion(tabla, guion, coincidencias, scripts):
    etiquetas = defaultdict(list)
    lineas = guion.decode('utf-8-sig').splitlines()
    for indice, linea in enumerate(lineas):
        etiqueta = scripts.LABEL_RE.match(linea)
        if etiqueta:
            etiquetas[etiqueta.group(1)].append(indice)
    mapa = {}
    columna = tabla.columnas.index('label')
    columna_texto = tabla.columnas.index('text')
    for campos, _ in tabla.filas.values():
        identificador = campos[0]
        if identificador not in coincidencias:
            continue
        etiqueta = scripts.LABEL_RE.fullmatch(campos[columna])
        indices = etiquetas[etiqueta.group(1)] if etiqueta else []
        if len(indices) != 1:
            mapa[identificador] = {'estado': 'etiqueta sin ubicación unívoca'}
            continue
        indice = indices[0]
        voz_interna = re.search(r'\[say(?:\s|\])', campos[columna_texto], re.IGNORECASE)
        estado = 'voz existente' if voz_interna or scripts._has_voice_before(lineas, indice) else 'sin voz previa'
        mapa[identificador] = {'estado': estado, 'línea_en_guion': indice + 1}
    return mapa


def localizar(banco, origen, juego):
    os.environ.update(FHAR_GAME=str(juego), FHAR_FAN=str(origen), FHAR_WORK=str(banco))
    from tablas_fate import Tabla
    import epk
    import extract
    import scripts
    import xp3

    archivo_voces = 'patch_voice.xp3'
    indice_voces = list(xp3.entries(str(origen / archivo_voces)))
    voces = {nombre_voz(entrada['name']): entrada['name'] for entrada in indice_voces}
    fan = extract.Fan(str(origen))
    fan.index[archivo_voces] = {entrada['name'].replace('\\', '/').lower(): entrada
                              for entrada in indice_voces}
    rm = extract.Remaster(str(juego / 'obb'), (banco / 'keys/decryptKey.bin').read_bytes())
    cargador = scripts.RmData(rm)
    convertir = scripts.Converter(cargador)
    guiones = pickle.loads((banco / 'Guiones y manifiesto de referencia.pkl').read_bytes())['files']
    candidatas = {}
    ubicaciones = {}
    cotejo_origen = {}
    audios_breves = frozenset(REPLICAS_BREVES.values())
    rutas_guion = defaultdict(list)
    for ruta in guiones:
        if ruta.endswith('.ks'):
            rutas_guion[epk.epk_name(PurePosixPath(ruta).stem)].append(ruta)
    escenas, restauradas = 0, 0

    for escena in sorted(set(scripts.ECLIPSE) | set(scripts.MERGED)):
        stem = epk.epk_name(escena)
        ruta = rm.table_path(stem, 'ja')
        jp_2005 = fan.text(escena + '.ks', 'ja')
        if not jp_2005 or ruta not in guiones:
            continue
        escenas += 1
        original = Tabla(epk.decrypt(rm.read(ruta), stem.encode()))
        ampliada = Tabla(epk.decrypt(guiones[ruta], stem.encode()))
        originales = {f['id']: scripts.text_key(f['original']) for f in original.exportar()}
        por_texto = defaultdict(list)
        pendiente = None
        for numero, bruto in enumerate(scripts.RF.resolve(jp_2005, scripts.RF.UNCENSORED), 1):
            linea = bruto.strip()
            if linea.startswith(('@say ', '@talk ')):
                pendiente = nombre_voz(scripts.fan_say(linea)), scripts.option(linea, 'name')
            elif linea.startswith('*'):
                pendiente = None
            elif pendiente and scripts.is_text(linea):
                voz, personaje = pendiente
                convertida = convertir.text(linea)
                forma = scripts.text_key(convertida)
                if forma and voz in voces and (len(forma) >= 6 or voz in audios_breves):
                    por_texto[forma].append((voz, numero, texto_visible(convertida, scripts), personaje))
                pendiente = None
        for campo in ampliada.exportar():
            texto = scripts.text_key(campo['original'])
            if not texto or texto == originales.get(campo['id']):
                continue
            restauradas += 1
            opciones = por_texto.get(texto, ())
            archivos = {opcion[0] for opcion in opciones}
            if len(texto) < 6 and archivos != {REPLICAS_BREVES.get((stem, campo['id']))}:
                continue
            if len(archivos) == 1:
                ruta_audio = voces[next(iter(archivos))]
                candidatas.setdefault(ruta, {})[campo['id']] = ruta_audio
                literal = texto_visible(campo['original'], scripts)
                exactas = [opcion for opcion in opciones if opcion[2] == literal]
                cotejo_origen.setdefault(ruta, {})[campo['id']] = {
                    'eventos_posibles': len(opciones),
                    'eventos_con_texto_visible_identico': [opcion[1] for opcion in exactas],
                    'evento_unico_confirmado': len(opciones) == 1 and len(exactas) == 1,
                    'personaje_del_evento': exactas[0][3] if len(exactas) == 1 else None,
                }
        con_coincidencia = candidatas.get(ruta)
        if con_coincidencia and len(rutas_guion[stem]) == 1:
            ruta_guion = rutas_guion[stem][0]
            ubicaciones[ruta] = {
                'guion': ruta_guion,
                'registros': ubicacion_en_guion(ampliada, guiones[ruta_guion], con_coincidencia, scripts),
            }
    comprobados = {}
    for ruta_audio in sorted({nombre for filas in candidatas.values() for nombre in filas.values()}):
        archivo = fan.read(archivo_voces, ruta_audio)
        if archivo.startswith(b'OggS') and b'OpusHead' in archivo[:128]:
            formato = 'Ogg Opus'
        elif archivo.startswith(b'RIFF') and archivo[8:12] == b'WAVE':
            formato = 'RIFF WAVE'
        else:
            formato = 'requiere identificación'
        comprobados[ruta_audio] = {'bytes': len(archivo), 'sha256': sha256(archivo).hexdigest(), 'formato': formato}
    return {
        'escenas_cotejadas': escenas,
        'líneas_restauradas_o_alteradas': restauradas,
        'coincidencias_con_un_solo_archivo': sum(map(len, candidatas.values())),
        'candidatas': candidatas,
        'ubicaciones_en_guiones': ubicaciones,
        'cotejo_estricto_en_origen': cotejo_origen,
        'archivos_leídos': comprobados,
        'estado': 'Pendiente confirmar diálogo, canal y codificación antes de incorporar voces.',
    }


def principal():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('banco', type=Path)
    cli.add_argument('origen_2005', type=Path)
    cli.add_argument('remastered', type=Path)
    args = cli.parse_args()
    informe = localizar(args.banco.resolve(), args.origen_2005.resolve(), args.remastered.resolve())
    ruta = args.banco / 'Cotejo reproducible de voces.json'
    ruta.write_text(json.dumps(informe, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"{informe['coincidencias_con_un_solo_archivo']} coincidencias sobre "
          f"{informe['líneas_restauradas_o_alteradas']} líneas revisadas.")


if __name__ == '__main__':
    principal()
