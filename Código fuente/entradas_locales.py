"""Resuelve las instalaciones a partir de los dos archivos elegidos por el usuario."""

import os
from pathlib import Path


FIRMA_XP3 = bytes.fromhex('58 50 33 0d 0a 20 0a 1a 8b 67 01')


def origen_desde_data(ruta):
    archivo = Path(ruta).absolute()
    if archivo.name.casefold() != 'data.xp3' or not archivo.is_file():
        raise ValueError('Selecciona el archivo data.xp3 de la instalación de 2005.')
    with archivo.open('rb') as flujo:
        firma = flujo.read(len(FIRMA_XP3))
        puntero = flujo.read(8)
        limite = os.fstat(flujo.fileno()).st_size
    posicion = int.from_bytes(puntero, 'little')
    if firma != FIRMA_XP3 or len(puntero) != 8 or not len(FIRMA_XP3) + 8 <= posicion < limite:
        raise ValueError('El archivo data.xp3 no tiene una cabecera XP3 válida.')
    return archivo.parent


def remastered_desde_marcador(ruta):
    archivo = Path(ruta).absolute()
    if (archivo.name.casefold() != 'pack00m.bin' or archivo.parent.name.casefold() != 'obb'
            or not archivo.is_file()):
        raise ValueError('Selecciona obb\\pack00m.bin del Remastered.')
    return archivo.parent.parent
