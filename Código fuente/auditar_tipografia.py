"""Coteja la tipografía de la restauración con las fuentes del juego local."""

import argparse
from collections import Counter
import json
import os
import pickle
from pathlib import Path
import re

import epk
import fpd
from aplicar_textos import aplicar
from fuentes_es import configurar_gui
from selector_restauracion import construir, FUENTE_ES, TEXTO_KAG
from tablas_fate import COMANDO, Tabla


LECTURA = re.compile(r'\[ruby text=(?:"([^"]+)"|([^\s\]]+))')
CJK = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]')


def auditar_ventanas(scripts, layout, guiones, tablas, pendientes):
    informe = {'ventanas_evaluadas': 0, 'ventanas_con_texto_pendiente': 0,
               'ventanas_con_riesgo_de_desborde': []}
    for ruta, guion in guiones.items():
        if not ruta.endswith('.ks'):
            continue
        nombre = epk.epk_name(Path(ruta).stem)
        tabla = f'root/data/locale/ck/epk/{nombre}.epk'
        if tabla not in tablas:
            continue
        datos = Tabla(epk.decrypt(tablas[tabla], nombre.encode()))
        situada = datos.columnas.index('label')
        texto = datos.columnas.index('text')
        filas = {campos[situada].strip('$'): (campos[0], campos[texto])
                 for campos, _ in datos.filas.values()}
        for pagina, modo, elementos in scripts.text_windows(guion.decode('utf-8-sig').splitlines()):
            controles = layout.modes.get(modo)
            if not controles or any(etiqueta not in filas for etiqueta in elementos if etiqueta is not None):
                continue
            if any((filas[etiqueta][0], 'text') in pendientes[tabla] for etiqueta in elementos if etiqueta):
                informe['ventanas_con_texto_pendiente'] += 1
                continue
            informe['ventanas_evaluadas'] += 1
            def texto_visible(etiqueta):
                # El comando de vaciado inline tiene el mismo efecto que una página nueva.
                return filas.get(etiqueta, ('', ''))[1].replace('[cm]', '[p]')

            if not scripts.window_fits(elementos, texto_visible, controles):
                informe['ventanas_con_riesgo_de_desborde'].append({
                    'tabla': tabla, 'pagina': pagina, 'modo': modo,
                    'ids': [filas[etiqueta][0] for etiqueta in elementos if etiqueta],
                })
    return informe


def auditar(juego, banco, motor, salida):
    import sys
    sys.path.insert(1, str(motor))
    import scripts
    fuente = Path(__file__).resolve().parent
    os.environ['FHAR_WORK'] = str(banco)
    clave = (banco / 'keys/decryptKey.bin').read_bytes()
    marcador = juego / 'obb/pack00m.bin'
    paquete = fpd.FPD(str(marcador), clave)
    entradas = {e['name']: e for e in paquete.entries}
    with marcador.open('rb') as archivo:
        def extraer(nombre):
            return paquete.read(archivo, entradas[nombre])

        configuracion_original = json.loads(extraer(TEXTO_KAG))
        receta = json.loads((fuente / 'Compatibilidad del selector.json').read_text(encoding='utf-8-sig'))
        recursos = construir(extraer, epk, Tabla, receta)
        control = json.loads(recursos[TEXTO_KAG])
        assert recursos[FUENTE_ES] == configurar_gui(extraer(FUENTE_ES.replace('_ck', '_us')))
        for idioma, config in configuracion_original.items():
            if idioma != 'ck':
                assert control[idioma] == config, idioma
        tipografia = 'root/data/fuzz/release/root/resident/gui/font/'
        layout = scripts.CkLayout(lambda nombre: recursos[nombre] if nombre in recursos else extraer(nombre))
        latina = scripts.font_chars(extraer(tipografia + control['ck']['main_font']['file']))
        anterior = scripts.font_chars(extraer(tipografia + configuracion_original['ck']['main_font']['file']))
    alfabeto = 'áéíóúüñÁÉÍÓÚÜÑ¿¡«»…ŋŊ—'
    assert all(ord(letra) in latina for letra in alfabeto)
    candidatos = banco / 'Candidatos editoriales de la restauración.json'
    revision = fuente / 'Revisión editorial.json'
    tablas, pendientes = aplicar(candidatos, revision, banco, epk, Tabla)
    editadas = json.loads(revision.read_text(encoding='utf-8-sig'))
    sin_cotejar = {}
    for nombre, filas in json.loads(candidatos.read_text(encoding='utf-8')).items():
        aprobadas = {(f['id'], f['columna']) for f in editadas.get(nombre, [])}
        sin_cotejar[nombre] = {(f['id'], f['columna']) for f in filas
                               if not f['traduccion'] and (f['id'], f['columna']) not in aprobadas}

    faltan = Counter()
    posibles_ruby = []
    for nombre, datos in tablas.items():
        for campo in Tabla(epk.decrypt(datos, epk.stem_of(nombre))).exportar():
            clave = campo['id'], campo['columna']
            if clave in sin_cotejar[nombre]:
                continue
            cadena = campo['original']
            visible = COMANDO.sub('', cadena)
            for caracter in set(visible):
                if ord(caracter) not in latina and not caracter.isspace():
                    faltan[caracter] += 1
            for grupo in LECTURA.finditer(cadena):
                lectura = grupo.group(1) or grupo.group(2)
                if CJK.search(lectura):
                    posibles_ruby.append({'tabla': nombre, 'id': campo['id'], 'lectura': lectura})

    guiones = pickle.loads((banco / 'Guiones y manifiesto de referencia.pkl').read_bytes())['files']
    ventanas = auditar_ventanas(scripts, layout, guiones, tablas, sin_cotejar)
    informe = {'tablas': len(tablas), 'campos_pendientes': sum(pendientes.values()), 'ventanas': ventanas,
               'caracteres_espanoles_ausentes_en_fuente_anterior': [l for l in alfabeto if ord(l) not in anterior],
               'fuente_narrativa': control['ck']['main_font']['file'],
               'caracteres_de_revision_especial': dict(faltan), 'lecturas_ruby_pendientes': posibles_ruby}
    salida.write_text(json.dumps(informe, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return informe


def principal():
    cli = argparse.ArgumentParser(description=__doc__)
    for dest in ('juego', 'banco', 'motor', 'salida'):
        cli.add_argument(dest, type=Path)
    args = cli.parse_args()
    informe = auditar(args.juego.resolve(strict=True), args.banco.resolve(strict=True),
                      args.motor.resolve(strict=True), args.salida)
    print('Tablas:', informe['tablas'], 'Lecturas por revisar:', len(informe['lecturas_ruby_pendientes']),
          'Glifos de revisión especial:', len(informe['caracteres_de_revision_especial']),
          'Ventanas evaluadas:', informe['ventanas']['ventanas_evaluadas'],
          'Riesgos de desborde:', len(informe['ventanas']['ventanas_con_riesgo_de_desborde']))


if __name__ == '__main__':
    principal()
