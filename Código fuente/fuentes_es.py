"""Configura fuentes proporcionales para la ranura española de Remastered."""
import json
from io import BytesIO


GUI = 'root/data/fuzz/release/root/resident/gui/font/'
FUENTE_US = GUI + 'Font_us.cfg'
FUENTE_ES = GUI + 'Font_ck.cfg'
TEXTO_KAG = 'root/data/fuzz/release/root/resident/KAGTextConfig.json'
FUENTES_CJK = {
    'TT-arshanghaisongg30_db.ttf': 'FOT-TsukuMinPr6N-R.otf',
    'TT-arudjingxiheigbbd.ttf': 'FOT-UDKakugo_LargePr6-R.otf',
}
FUENTE_NARRATIVA_ES = 'FOT-UDKakugo_LargePr6-R.otf'
FUENTES_MINIJUEGOS = tuple(GUI + nombre for nombre in FUENTES_CJK)


def ajustar_vocales_minijuegos(datos):
    from fontTools.ttLib import TTFont

    fuente = TTFont(BytesIO(datos))
    mapa = fuente.getBestCmap()
    formas, medidas = fuente['glyf'], fuente['hmtx']
    for acento, letra in zip('áéíóúü', 'aeiouu'):
        if ord(acento) not in mapa:
            continue
        glifo, base = mapa[ord(acento)], mapa[ord(letra)]
        if medidas[glifo][0] != fuente['head'].unitsPerEm:
            continue
        forma, referencia = formas[glifo], formas[base]
        if forma.isComposite():
            raise ValueError(f'No se esperaba una vocal compuesta en {glifo}.')
        ancho = max(medidas[base][0], forma.xMax - forma.xMin + 24)
        margen = max(12, (referencia.xMin + referencia.xMax - forma.xMax + forma.xMin) // 2)
        forma.coordinates.translate((margen - forma.xMin, 0))
        forma.recalcBounds(formas)
        medidas[glifo] = ancho, forma.xMin
    resultado = BytesIO()
    fuente.save(resultado)
    return resultado.getvalue()


def configurar_gui(datos):
    for anterior, nueva in FUENTES_CJK.items():
        datos = datos.replace(anterior.encode('ascii'), nueva.encode('ascii'))
    return datos


def configurar_tipografia(datos):
    configuracion = json.loads(datos.decode('utf-8-sig'))
    castellano = configuracion['ck']
    ingles = configuracion['us']
    for etiqueta, fuente in castellano.items():
        if etiqueta.endswith('_font') and fuente.get('file') in FUENTES_CJK:
            equivalente = ingles.get(etiqueta, {})
            if equivalente.get('file') != 'HelveticaNeueWorld-55Roman.otf':
                raise ValueError(f'Falta una fuente proporcional de referencia para {etiqueta}.')
            fuente['file'] = FUENTE_NARRATIVA_ES
            fuente['tracking_em'] = equivalente['tracking_em']
    for etiqueta in ('scenario_window', 'jinja', 'window_window', 'night_window', 'interlude_window'):
        ventana = castellano[etiqueta]
        origen = ingles[etiqueta]
        for metrica in ('leftMargin_px', 'lineWidth_px'):
            ventana[metrica] = origen[metrica]
        ventana.pop('lineWidth_charCount', None)
    nuevo = json.dumps(configuracion, ensure_ascii=False, indent=2) + '\n'
    codificacion = 'utf-8-sig' if datos.startswith(b'\xef\xbb\xbf') else 'utf-8'
    return nuevo.encode(codificacion)
