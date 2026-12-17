"""Compone el selector del Remastered sobre los recursos de la instalación local."""

from pathlib import Path
from compatibilidad_selector import aplicar
from fuentes_es import FUENTE_US as FUENTE_EN, FUENTE_ES, TEXTO_KAG, configurar_gui, configurar_tipografia


INTERFACES = (
    'root/data/epk/uistring.epk',
    'root/data/locale/us/epk/uistring.epk',
    'root/data/locale/ck/epk/uistring.epk',
)
OPCIONES = {'10016': '日本語', '10017': 'English', '10018': 'Español'}


def construir(leer, epk, tabla_cls, receta_interfaz=None):
    """El lector recibe rutas del Remastered. La receta protege la interfaz principal."""
    recursos = {FUENTE_ES: configurar_gui(leer(FUENTE_EN)), TEXTO_KAG: configurar_tipografia(leer(TEXTO_KAG))}
    for ruta in INTERFACES:
        nombre = Path(ruta).stem.encode()
        claro = epk.decrypt(leer(ruta), nombre)
        if ruta == INTERFACES[-1] and receta_interfaz is not None:
            claro = aplicar(claro, receta_interfaz, tabla_cls)
        tabla = tabla_cls(claro)
        opciones = {f['id']: f for f in tabla.exportar()
                    if f['columna'] == 'string' and f['id'] in OPCIONES}
        if set(opciones) != set(OPCIONES):
            raise ValueError(f'El selector de idioma está incompleto: {ruta}')
        campo = opciones['10018']
        anterior = campo['original']
        inicio = anterior[:len(anterior) - len(anterior.lstrip(' '))]
        fin = anterior[len(anterior.rstrip(' ')):]
        claro = tabla.aplicar([{**campo, 'traduccion': inicio + 'Español' + fin}], tabla.huella)
        resultado = tabla_cls(claro)
        valores = {f['id']: f['original'].strip() for f in resultado.exportar()
                   if f['columna'] == 'string' and f['id'] in OPCIONES}
        if valores != OPCIONES:
            raise ValueError(f'Cambió una opción de idioma original: {ruta}')
        recursos[ruta] = epk.encrypt(claro, nombre)
    return recursos
