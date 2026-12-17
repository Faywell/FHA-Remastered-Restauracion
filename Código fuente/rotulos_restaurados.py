"""Completa los rótulos de las cuatro escenas restauradas en el atlas del juego."""
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont


GUI = 'root/data/fuzz/release/root/resident/gui/'
ESCENAS = 'root/data/epk/scene_data.epk'
PRIMERA_FILA = 12
TITULOS = {
    276: '$$$flowtext_0025_0001_0000$$$',
    277: '$$$flowtext_0025_0003_0000$$$',
    278: '$$$flowtext_0025_0004_0000$$$',
    279: '$$$flowtext_0025_0005_0000$$$',
}
TITULOS_CK_COMPARTIDOS = (
    'El verano de las hermanas (limón)', 'Juegos entre hermanos',
    'Cuarteto', 'El rey de la costa', 'Deseo', 'Medicina',
    'El verano de la hermana (manzana)', 'Caren I (Aŋra Mainiiu)',
    'Caren II (Aŋra Mainiiu)', 'Caren III (Aŋra Mainiiu)',
    'Caren IV (Aŋra Mainiiu)', 'Caren V (Aŋra Mainiiu)',
)
CK_DE_FABRICA = {
    'scene13_ck.webp': '4eccf7547abe2dcea149f00bf90a797714f70b607d426a2ae4296aa5b55be02c',
    'scene13_ck@2x.webp': '23d598e665b2ffb10be6494ac0f263cad001bca736119fdf1b2d73327e474acc',
    'scene13sel_ck.webp': '211b870ce481d3076be6ee2d721436579c983123a44d0529a2151db58cbdc805',
    'scene13sel_ck@2x.webp': 'be2174d6e99a65cb65557dff63ae65364f1ab92eede17e859da21450417e4168',
}


def filas_epk(datos, nombre, epk):
    return [fila.split('::') for fila in epk.decrypt(datos, nombre).decode('utf-8-sig').splitlines()[2:]]


def dibujar_atlas(datos, titulos, fuente, escala, seleccionado, reemplazar_compartidos):
    base = Image.open(BytesIO(datos)).convert('RGBA')
    ancho, paso = round(636 * escala), round(40 * escala)
    if base.size != (ancho, 22 * paso):
        raise ValueError('El atlas de la galería tiene dimensiones distintas de las esperadas.')
    inicio, textos = (0, (*TITULOS_CK_COMPARTIDOS, *titulos)) if reemplazar_compartidos else (PRIMERA_FILA, titulos)
    tipografia = ImageFont.truetype(BytesIO(fuente), round(23 * escala))
    lienzo = base.copy()
    tinta = (174, 242, 255, 255) if seleccionado else (247, 249, 255, 255)
    marca = (89, 192, 224, 255)
    for numero, titulo in enumerate(textos, inicio):
        superior = numero * paso
        region = (0, superior, ancho, superior + paso)
        if numero >= PRIMERA_FILA and base.getchannel('A').crop(region).getbbox():
            raise ValueError(f'La fila {numero} de la galería ya contiene un título ajeno.')
        fila = Image.new('RGBA', (ancho, paso))
        dibujo = ImageDraw.Draw(fila)
        x0, y0, x1, y1 = dibujo.textbbox((0, 0), titulo, font=tipografia)
        margen = round(12 * escala)
        if x1 - x0 > ancho - 2 * margen or y1 - y0 >= paso:
            raise ValueError(f'El título restaurado no cabe en la galería: {titulo}')
        dibujo.text((margen - x0, (paso - (y1 - y0)) // 2 - y0), titulo,
                    font=tipografia, fill=tinta)
        if seleccionado:
            dibujo.rectangle((round(2 * escala), round(paso * .21),
                              round(4 * escala), round(paso * .79)), fill=marca)
        lienzo.paste(fila, region[:2])
    archivo = BytesIO()
    lienzo.save(archivo, format='WEBP', lossless=True, exact=True)
    return archivo.getvalue()


def construir(leer_referencia, leer_remastered, epk):
    filas = filas_epk(leer_referencia(ESCENAS), b'scene_data', epk)
    referencias = {int(f[0]): f[6] for f in filas if f[0].isdigit() and int(f[0]) in TITULOS}
    if referencias != TITULOS:
        raise ValueError('Las escenas restauradas no coinciden con sus posiciones en la galería.')
    atlas = {}
    font_latina = leer_remastered(GUI + 'font/HelveticaNeueWorld-55Roman.otf')
    font_japonesa = leer_remastered(GUI + 'font/FOT-UDKakugo_LargePr6-R.otf')
    for idioma in ('', 'us', 'ck'):
        base = f'root/data/locale/{idioma}/epk/' if idioma else 'root/data/epk/'
        filas = filas_epk(leer_referencia(base + 'statictext.epk'), b'statictext', epk)
        valores = {f[1]: f[2] for f in filas if len(f) >= 3}
        titulos = [valores[k] for k in TITULOS.values()]
        if any(not titulo or titulo.startswith('LC_') for titulo in titulos):
            raise ValueError('Faltan títulos localizados de la galería restaurada.')
        for seleccionado in (False, True):
            for escalado in ('', '@2x'):
                nombre = 'scene13' + ('sel' if seleccionado else '')
                nombre += ('_' + idioma if idioma else '') + escalado + '.webp'
                ruta = GUI + 'textures/imgtext/' + nombre
                datos = leer_remastered(ruta)
                atlas[ruta] = dibujar_atlas(
                    datos, titulos, font_latina if idioma else font_japonesa,
                    1.5 if escalado else 1, seleccionado,
                    CK_DE_FABRICA.get(nombre) == sha256(datos).hexdigest())
    return atlas
